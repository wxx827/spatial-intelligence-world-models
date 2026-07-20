from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from .config import Settings
from .models import Paper, PaperReview


EXPORT_FIELDS = [
    "stable_id", "title", "authors", "year", "venue", "doi", "arxiv_id",
    "openalex_id", "s2_id", "citation_count", "publication_type", "category",
    "status", "score", "pdf_url", "pdf_path", "pdf_sha256", "oa_status",
    "oa_license", "source", "url", "abstract", "download_error",
    "review_topic", "paper_kind", "chinese_intro", "research_problem",
    "method", "contributions", "datasets_metrics", "limitations",
    "evidence_level", "summary_source",
]


def record(paper: Paper, review: PaperReview | None = None) -> dict:
    data = paper.as_dict()
    data["stable_id"] = paper.stable_id
    data["authors"] = "; ".join(paper.authors)
    if review:
        review_data = review.as_dict()
        review_data["review_topic"] = review_data.pop("topic")
        data.update(review_data)
    return data


def select_supplemental_links(
    papers: list[Paper], settings: Settings
) -> list[Paper]:
    limit = int(settings.data.get("supplemental_link_count", 200))
    min_year = int(settings.data.get("supplemental_min_year", 2022))
    categories = set(settings.data["topics"])
    review_threshold = float(settings.data["review_threshold"])
    quality_venue_terms = (
        "ieee", "acm", "cvpr", "iccv", "eccv", "aaai", "icra", "iros",
        "neurips", "nips", "icml", "iclr", "siggraph", "transactions",
        "journal", "conference", "proceedings", "robotics", "computer vision",
        "pattern analysis", "machine learning", "artificial intelligence",
    )
    candidates = [
        paper
        for paper in papers
        if (paper.year or 0) >= min_year
        and paper.category in categories
        and paper.score >= review_threshold
        and not paper.pdf_path
        and not paper.pdf_url
        and bool(paper.doi)
        and bool(paper.venue)
        and not paper.arxiv_id
        and not (paper.doi or "").startswith("10.48550/arxiv")
        and "arxiv" not in paper.venue.casefold()
        and "preprint" not in paper.publication_type.casefold()
        and (
            any(term in paper.venue.casefold() for term in quality_venue_terms)
            or paper.citation_count >= 10
        )
    ]
    candidates.sort(
        key=lambda p: (p.score, p.citation_count, p.year or 0), reverse=True
    )
    grouped: dict[str, list[Paper]] = defaultdict(list)
    for paper in candidates:
        grouped[paper.category].append(paper)
    chosen: list[Paper] = []
    seen: set[str] = set()
    base_quota = max(1, limit // max(1, len(categories)))
    for category in settings.data["topics"]:
        for paper in grouped[category][:base_quota]:
            chosen.append(paper)
            seen.add(paper.stable_id)
    for paper in candidates:
        if len(chosen) >= limit:
            break
        if paper.stable_id not in seen:
            chosen.append(paper)
            seen.add(paper.stable_id)
    chosen.sort(key=lambda p: ((p.year or 0), p.score, p.citation_count), reverse=True)
    return chosen[:limit]


def export_catalog(
    papers: list[Paper],
    settings: Settings,
    reviews: dict[str, PaperReview] | None = None,
) -> None:
    reviews = reviews or {}
    directory = settings.path("exports")
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "papers.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=EXPORT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(record(paper, reviews.get(paper.stable_id)) for paper in papers)
    with (directory / "papers.jsonl").open("w", encoding="utf-8") as handle:
        for paper in papers:
            handle.write(
                json.dumps(
                    record(paper, reviews.get(paper.stable_id)),
                    ensure_ascii=False,
                )
                + "\n"
            )
    with (directory / "references.bib").open("w", encoding="utf-8") as handle:
        for index, paper in enumerate(papers, 1):
            handle.write(to_bibtex(paper, index))
    for status in ("accepted", "review", "rejected"):
        with (directory / f"{status}.jsonl").open("w", encoding="utf-8") as handle:
            for paper in papers:
                if paper.status == status:
                    handle.write(json.dumps(paper.as_dict(), ensure_ascii=False) + "\n")
    supplemental = select_supplemental_links(papers, settings)
    with (directory / "recent_non_oa_links.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        fields = [
            "title", "authors", "year", "venue", "category", "citation_count",
            "score", "doi", "url", "source",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(record(paper) for paper in supplemental)
    with (directory / "recent_non_oa_links.jsonl").open(
        "w", encoding="utf-8"
    ) as handle:
        for paper in supplemental:
            handle.write(json.dumps(record(paper), ensure_ascii=False) + "\n")


def _bib_escape(value: str) -> str:
    return value.replace("\\", "\\textbackslash{}").replace("{", "\\{").replace("}", "\\}")


def to_bibtex(paper: Paper, index: int) -> str:
    surname = "paper"
    if paper.authors:
        surname = paper.authors[0].split()[-1].casefold()
    key = "".join(ch for ch in f"{surname}{paper.year or 'nd'}wm{index}" if ch.isalnum())
    fields = {
        "title": paper.title,
        "author": " and ".join(paper.authors),
        "year": str(paper.year or ""),
        "journal": paper.venue,
        "doi": paper.doi or "",
        "eprint": paper.arxiv_id or "",
        "url": paper.url,
    }
    body = ",\n".join(
        f"  {name} = {{{_bib_escape(value)}}}"
        for name, value in fields.items()
        if value
    )
    return f"@article{{{key},\n{body}\n}}\n\n"


def write_report(papers: list[Paper], settings: Settings) -> Path:
    report = settings.path("report")
    report.parent.mkdir(parents=True, exist_ok=True)
    categories = Counter(p.category or "uncategorized" for p in papers)
    statuses = Counter(p.status for p in papers)
    years = Counter(str(p.year or "unknown") for p in papers)
    sources = Counter(p.source for p in papers)
    downloaded = [p for p in papers if p.pdf_path]
    supplemental = select_supplemental_links(papers, settings)
    accepted_downloaded = [
        p for p in papers if p.status == "accepted" and p.pdf_path
    ]
    failures = Counter(p.download_error or "none" for p in papers if p.download_error)

    def bullets(counter: Counter, limit: int | None = None) -> str:
        items = counter.most_common(limit)
        return "\n".join(f"- {key}: {value}" for key, value in items) or "- none"

    content = f"""# World-model paper collection report

## Summary
- Catalog records: {len(papers)}
- Accepted: {statuses.get("accepted", 0)}
- PDFs verified: {len(downloaded)}
- Accepted PDFs verified: {len(accepted_downloaded)}
- Metadata-only accepted papers: {sum(1 for p in papers if p.status == "accepted" and not p.pdf_path)}
- Unique PDF hashes: {len({p.pdf_sha256 for p in downloaded if p.pdf_sha256})}
- Recent important papers with metadata-only links: {len(supplemental)}

## Categories
{bullets(categories)}

## Status
{bullets(statuses)}

## Sources
{bullets(sources)}

## Publication years
{bullets(years, 20)}

## Download failures
{bullets(failures, 20)}

## Review notes
- Inspect `data/exports/review.jsonl` before promoting borderline papers.
- Metadata-only records were not downloaded because no verified open-access PDF was available.
- The collector never attempts to bypass authentication, paywalls, or access controls.
"""
    report.write_text(content, encoding="utf-8")
    return report
