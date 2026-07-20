from __future__ import annotations

from collections import Counter
from pathlib import Path

from .config import Settings
from .db import Catalog
from .downloader import Downloader, validate_pdf
from .exports import export_catalog, write_report
from .models import Resource, normalize_title
from .ranking import apply_quotas, score_paper
from .review_report import write_review_outline
from .site import build_site
from .summarizer import summarize_catalog
from .sources import (
    ArxivSource,
    CachedHttp,
    CrossrefSource,
    CuratedSource,
    OpenAlexSource,
    SemanticScholarSource,
    SourceError,
    UnpaywallSource,
    iter_queries,
)


class Pipeline:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.catalog = Catalog(settings.path("database"))
        self.http = CachedHttp(settings, self.catalog)
        self.arxiv = ArxivSource(self.http)
        self.openalex = OpenAlexSource(self.http)
        self.s2 = SemanticScholarSource(self.http)
        self.crossref = CrossrefSource(self.http)
        self.unpaywall = UnpaywallSource(self.http)
        self.curated = CuratedSource(settings)

    def discover(self, limit_per_query: int = 40, expand: bool = True) -> dict[str, int]:
        enabled = self.settings.data["sources"]
        adapters = []
        if enabled.get("arxiv"):
            adapters.append(("arxiv", self.arxiv))
        if enabled.get("openalex"):
            adapters.append(("openalex", self.openalex))
        if enabled.get("semantic_scholar"):
            adapters.append(("semantic_scholar", self.s2))
        if enabled.get("crossref"):
            adapters.append(("crossref", self.crossref))
        counts: Counter[str] = Counter()
        errors: list[str] = []
        for paper in self.curated.papers():
            self.catalog.upsert(paper)
            counts["curated"] += 1
        for item in self.settings.data.get("curated_resources", []):
            self.catalog.upsert_resource(Resource(**item))
        for category, query in iter_queries(self.settings):
            for source_name, adapter in adapters:
                try:
                    papers = adapter.search(query, limit=limit_per_query)
                except (SourceError, ValueError) as exc:
                    errors.append(f"{source_name}:{query}: {exc}")
                    continue
                for paper in papers:
                    paper.category = category
                    self.catalog.upsert(paper)
                    counts[source_name] += 1
        if expand and enabled.get("semantic_scholar"):
            self._expand_seed_recommendations(counts, errors)
        error_path = self.settings.path("raw") / "discovery_errors.txt"
        error_path.parent.mkdir(parents=True, exist_ok=True)
        error_path.write_text("\n".join(errors), encoding="utf-8")
        return dict(counts)

    def _expand_seed_recommendations(
        self, counts: Counter[str], errors: list[str]
    ) -> None:
        seeds = {normalize_title(title) for title in self.settings.data["seed_titles"]}
        candidates = self.catalog.papers()
        selected = [
            paper for paper in candidates
            if paper.s2_id and normalize_title(paper.title) in seeds
        ][:10]
        for seed in selected:
            try:
                recommendations = self.s2.recommendations(seed.s2_id or "", limit=50)
            except (SourceError, ValueError) as exc:
                errors.append(f"semantic_scholar:recommendations:{seed.s2_id}: {exc}")
                continue
            for paper in recommendations:
                paper.extra["seed_parent"] = seed.stable_id
                related_id = self.catalog.upsert(paper)
                self.catalog.add_edge(seed.stable_id, related_id, "recommendation")
                counts["semantic_scholar_recommendations"] += 1
            try:
                related = self.s2.related(seed.s2_id or "", limit=100)
            except (SourceError, ValueError) as exc:
                errors.append(f"semantic_scholar:graph:{seed.s2_id}: {exc}")
                continue
            for relation, paper in related:
                related_id = self.catalog.upsert(paper)
                if relation == "reference":
                    self.catalog.add_edge(seed.stable_id, related_id, relation)
                else:
                    self.catalog.add_edge(related_id, seed.stable_id, relation)
                counts[f"semantic_scholar_{relation}s"] += 1

    def enrich(self, limit: int | None = None) -> int:
        papers = self.catalog.papers("doi IS NOT NULL AND pdf_url IS NULL")
        if limit is not None:
            papers = papers[:limit]
        count = 0
        for paper in papers:
            before = paper.pdf_url
            enriched = self.unpaywall.enrich(paper)
            self.catalog.upsert(enriched)
            count += int(not before and bool(enriched.pdf_url))
        return count

    def rank(self) -> dict[str, int]:
        papers = self.catalog.papers()
        for paper in papers:
            score_paper(paper, self.settings)
        ranked = apply_quotas(papers, self.settings)
        for paper in ranked:
            self.catalog.upsert(paper)
        return dict(Counter(p.status for p in ranked))

    def download(
        self, limit: int | None = None, *, backfill: bool = False
    ) -> dict[str, int]:
        if backfill:
            existing = len(
                self.catalog.papers("status='accepted' AND pdf_path IS NOT NULL")
            )
            needed = max(0, self.settings.target_count - existing)
            papers = self.catalog.papers(
                "status='review' AND pdf_path IS NULL AND pdf_url IS NOT NULL"
            )
        else:
            needed = None
            papers = self.catalog.papers(
                "status='accepted' AND (pdf_path IS NULL OR download_error IS NOT NULL)"
            )
        if limit is not None:
            papers = papers[:limit]
        downloader = Downloader(self.settings)
        counts: Counter[str] = Counter()
        for index, paper in enumerate(papers, 1):
            paper = downloader.download(paper)
            self.catalog.upsert(paper)
            counts["downloaded" if paper.pdf_path else "metadata_only_or_failed"] += 1
            if needed is not None and counts["downloaded"] >= needed:
                break
            if index % 25 == 0 or index == len(papers):
                print(
                    f"download progress: {index}/{len(papers)} "
                    f"(verified={counts['downloaded']}, "
                    f"metadata-only/failed={counts['metadata_only_or_failed']})",
                    flush=True,
                )
        return dict(counts)

    def verify(self) -> dict[str, int]:
        counts: Counter[str] = Counter()
        seen_hashes: dict[str, str] = {}
        for paper in self.catalog.papers("pdf_path IS NOT NULL"):
            path = self.settings.root / (paper.pdf_path or "")
            try:
                digest, pages = validate_pdf(path)
                if digest in seen_hashes:
                    paper.download_error = (
                        f"duplicate content of {seen_hashes[digest]}"
                    )
                    paper.pdf_path = None
                    paper.pdf_sha256 = digest
                    counts["duplicate"] += 1
                    self.catalog.upsert(paper)
                    continue
                seen_hashes[digest] = paper.stable_id
                paper.pdf_sha256 = digest
                paper.extra["pdf_pages"] = pages
                paper.download_error = None
                counts["valid"] += 1
            except (OSError, ValueError) as exc:
                paper.download_error = f"verification failed: {exc}"
                paper.pdf_path = None
                paper.pdf_sha256 = None
                counts["invalid"] += 1
            self.catalog.upsert(paper)
        return dict(counts)

    def report(self) -> Path:
        papers = self.catalog.papers()
        export_catalog(papers, self.settings, self.catalog.review_map())
        return write_report(papers, self.settings)

    def summarize(
        self, limit: int | None = None, *, use_llm: bool = False, force: bool = False
    ) -> dict[str, int]:
        return summarize_catalog(
            self.catalog,
            self.settings,
            limit=limit,
            use_llm=use_llm,
            force=force,
        )

    def build_site(self) -> Path:
        return build_site(self.catalog, self.settings)

    def review_report(self) -> Path:
        return write_review_outline(self.catalog, self.settings)

    def run_review_update(
        self, *, limit_per_query: int = 100, use_llm: bool = False
    ) -> dict:
        result = {
            "discover": self.discover(limit_per_query=limit_per_query),
            "enriched_pdf_urls": self.enrich(),
            "rank": self.rank(),
            "download": self.download(),
            "backfill": self.download(backfill=True),
            "verify": self.verify(),
        }
        result["rank_final"] = self.rank()
        result["summaries"] = self.summarize(use_llm=use_llm)
        result["catalog_report"] = str(self.report())
        result["review_report"] = str(self.review_report())
        result["site"] = str(self.build_site())
        return result

    def run_all(
        self, *, limit_per_query: int = 40, download_limit: int | None = None
    ) -> dict:
        result = {
            "discover": self.discover(limit_per_query=limit_per_query),
            "enriched_pdf_urls": self.enrich(),
            "rank": self.rank(),
            "download": self.download(limit=download_limit),
            "verify": self.verify(),
        }
        result["report"] = str(self.report())
        return result
