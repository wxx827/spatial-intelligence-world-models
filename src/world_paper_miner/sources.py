from __future__ import annotations

import hashlib
import json
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any, Iterable
from urllib.parse import urlencode

import requests

from .config import Settings
from .db import Catalog
from .models import Paper, normalize_arxiv_id


class SourceError(RuntimeError):
    pass


@dataclass
class CachedHttp:
    settings: Settings
    catalog: Catalog

    def __post_init__(self) -> None:
        self.session = requests.Session()
        self.session.headers["User-Agent"] = self.settings.data["network"]["user_agent"]
        self._last_request: dict[str, float] = {}

    def get(
        self,
        source: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        delay: float | None = None,
        use_cache: bool = True,
    ) -> str:
        encoded = urlencode(sorted((params or {}).items()), doseq=True)
        cache_key = hashlib.sha256(f"GET|{url}|{encoded}".encode()).hexdigest()
        if use_cache and (cached := self.catalog.cache_get(cache_key)) is not None:
            return cached
        wait = float(
            delay
            if delay is not None
            else self.settings.data["network"]["default_delay_seconds"]
        )
        elapsed = time.monotonic() - self._last_request.get(source, 0)
        if elapsed < wait:
            time.sleep(wait - elapsed)
        retries = int(self.settings.data["network"]["retries"])
        timeout = int(self.settings.data["network"]["timeout_seconds"])
        for attempt in range(retries + 1):
            try:
                response = self.session.get(
                    url, params=params, headers=headers, timeout=timeout
                )
                self._last_request[source] = time.monotonic()
                if response.status_code in {429, 500, 502, 503, 504}:
                    raise requests.HTTPError(
                        f"{response.status_code} from {source}", response=response
                    )
                response.raise_for_status()
                self.catalog.cache_put(cache_key, source, response.text)
                return response.text
            except requests.RequestException as exc:
                if attempt >= retries:
                    raise SourceError(f"{source} request failed: {exc}") from exc
                retry_after = 0
                if getattr(exc, "response", None) is not None:
                    retry_after = int(exc.response.headers.get("Retry-After", "0") or 0)
                time.sleep(max(retry_after, 2**attempt))
        raise AssertionError("unreachable")


class ArxivSource:
    NS = {"a": "http://www.w3.org/2005/Atom"}

    def __init__(self, http: CachedHttp):
        self.http = http

    def search(self, query: str, limit: int = 100) -> list[Paper]:
        text = self.http.get(
            "arxiv",
            "https://export.arxiv.org/api/query",
            params={
                "search_query": f'all:"{query}"',
                "start": 0,
                "max_results": min(limit, 200),
                "sortBy": "relevance",
                "sortOrder": "descending",
            },
            delay=float(self.http.settings.data["network"]["arxiv_delay_seconds"]),
        )
        root = ET.fromstring(text)
        papers: list[Paper] = []
        for entry in root.findall("a:entry", self.NS):
            authors = [
                node.findtext("a:name", default="", namespaces=self.NS)
                for node in entry.findall("a:author", self.NS)
            ]
            links = {
                node.attrib.get("type", ""): node.attrib.get("href", "")
                for node in entry.findall("a:link", self.NS)
            }
            arxiv_id = normalize_arxiv_id(
                entry.findtext("a:id", default="", namespaces=self.NS)
            )
            doi = entry.findtext(
                "{http://arxiv.org/schemas/atom}doi", default=""
            )
            published = entry.findtext("a:published", default="", namespaces=self.NS)
            categories = [
                node.attrib.get("term", "")
                for node in entry.findall("a:category", self.NS)
            ]
            papers.append(
                Paper(
                    title=entry.findtext("a:title", default="", namespaces=self.NS),
                    source="arxiv",
                    authors=authors,
                    abstract=entry.findtext(
                        "a:summary", default="", namespaces=self.NS
                    ).strip(),
                    year=int(published[:4]) if published[:4].isdigit() else None,
                    doi=doi or None,
                    arxiv_id=arxiv_id,
                    publication_type="preprint",
                    url=f"https://arxiv.org/abs/{arxiv_id}",
                    pdf_url=links.get("application/pdf")
                    or (f"https://arxiv.org/pdf/{arxiv_id}.pdf" if arxiv_id else None),
                    oa_status="green",
                    oa_license="arxiv",
                    oa_version="submittedVersion",
                    extra={"arxiv_categories": categories},
                )
            )
        return papers


def _inverted_abstract(data: dict[str, list[int]] | None) -> str:
    if not data:
        return ""
    words = [(position, word) for word, positions in data.items() for position in positions]
    return " ".join(word for _, word in sorted(words))


class OpenAlexSource:
    def __init__(self, http: CachedHttp):
        self.http = http

    def search(self, query: str, limit: int = 100) -> list[Paper]:
        key = self.http.settings.environment["openalex_key"]
        params: dict[str, Any] = {
            "search": query,
            "per_page": min(limit, 100),
            "filter": f"from_publication_date:{self.http.settings.data['min_year']}-01-01",
            "select": (
                "id,doi,title,display_name,publication_year,authorships,"
                "primary_location,best_oa_location,open_access,cited_by_count,"
                "type,abstract_inverted_index,ids"
            ),
        }
        if key:
            params["api_key"] = key
        payload = json.loads(
            self.http.get("openalex", "https://api.openalex.org/works", params=params)
        )
        papers: list[Paper] = []
        for item in payload.get("results", []):
            location = item.get("best_oa_location") or item.get("primary_location") or {}
            source = location.get("source") or {}
            oa = item.get("open_access") or {}
            ids = item.get("ids") or {}
            papers.append(
                Paper(
                    title=item.get("display_name") or item.get("title") or "",
                    source="openalex",
                    authors=[
                        a.get("author", {}).get("display_name", "")
                        for a in item.get("authorships", [])
                    ],
                    abstract=_inverted_abstract(item.get("abstract_inverted_index")),
                    year=item.get("publication_year"),
                    venue=source.get("display_name") or "",
                    doi=item.get("doi"),
                    arxiv_id=ids.get("arxiv"),
                    openalex_id=item.get("id"),
                    citation_count=item.get("cited_by_count") or 0,
                    publication_type=item.get("type") or "",
                    url=location.get("landing_page_url") or item.get("id") or "",
                    pdf_url=location.get("pdf_url"),
                    oa_status=oa.get("oa_status") or "",
                    oa_license=location.get("license") or "",
                    oa_version=location.get("version") or "",
                    extra={"is_oa": bool(oa.get("is_oa"))},
                )
            )
        return papers


class SemanticScholarSource:
    FIELDS = (
        "paperId,title,abstract,authors,year,venue,citationCount,"
        "influentialCitationCount,externalIds,openAccessPdf,publicationTypes,url"
    )

    def __init__(self, http: CachedHttp):
        self.http = http

    def _headers(self) -> dict[str, str]:
        key = self.http.settings.environment["s2_key"]
        return {"x-api-key": key} if key else {}

    def search(self, query: str, limit: int = 100) -> list[Paper]:
        payload = json.loads(
            self.http.get(
                "semantic_scholar",
                "https://api.semanticscholar.org/graph/v1/paper/search",
                params={"query": query, "limit": min(limit, 100), "fields": self.FIELDS},
                headers=self._headers(),
            )
        )
        return [self._paper(item) for item in payload.get("data", []) if item.get("title")]

    def recommendations(self, paper_id: str, limit: int = 50) -> list[Paper]:
        payload = json.loads(
            self.http.get(
                "semantic_scholar",
                f"https://api.semanticscholar.org/recommendations/v1/papers/forpaper/{paper_id}",
                params={"limit": min(limit, 500), "fields": self.FIELDS},
                headers=self._headers(),
            )
        )
        return [self._paper(item, depth=1) for item in payload.get("recommendedPapers", [])]

    def related(self, paper_id: str, limit: int = 100) -> list[tuple[str, Paper]]:
        related: list[tuple[str, Paper]] = []
        endpoints = (
            ("reference", "references", "citedPaper"),
            ("citation", "citations", "citingPaper"),
        )
        per_endpoint = max(1, min(500, limit // 2))
        for relation, endpoint, field in endpoints:
            payload = json.loads(
                self.http.get(
                    "semantic_scholar",
                    f"https://api.semanticscholar.org/graph/v1/paper/{paper_id}/{endpoint}",
                    params={"limit": per_endpoint, "fields": self.FIELDS},
                    headers=self._headers(),
                )
            )
            for item in payload.get("data", []):
                data = item.get(field) or {}
                if data.get("title"):
                    related.append((relation, self._paper(data, depth=1)))
        return related[:limit]

    @staticmethod
    def _paper(item: dict[str, Any], depth: int = 0) -> Paper:
        ids = item.get("externalIds") or {}
        oa_pdf = item.get("openAccessPdf") or {}
        return Paper(
            title=item.get("title") or "",
            source="semantic_scholar",
            authors=[a.get("name", "") for a in item.get("authors", [])],
            abstract=item.get("abstract") or "",
            year=item.get("year"),
            venue=item.get("venue") or "",
            doi=ids.get("DOI"),
            arxiv_id=ids.get("ArXiv"),
            s2_id=item.get("paperId"),
            citation_count=item.get("citationCount") or 0,
            influential_citation_count=item.get("influentialCitationCount") or 0,
            publication_type=",".join(item.get("publicationTypes") or []),
            url=item.get("url") or "",
            pdf_url=oa_pdf.get("url"),
            oa_status="open" if oa_pdf.get("url") else "",
            oa_license=oa_pdf.get("status") or "",
            graph_depth=depth,
        )


class CrossrefSource:
    def __init__(self, http: CachedHttp):
        self.http = http

    def search(self, query: str, limit: int = 100) -> list[Paper]:
        email = self.http.settings.environment["unpaywall_email"]
        params: dict[str, Any] = {
            "query.bibliographic": query,
            "rows": min(limit, 100),
            "filter": f"from-pub-date:{self.http.settings.data['min_year']}-01-01",
            "select": "DOI,title,author,abstract,published,container-title,is-referenced-by-count,type,URL",
        }
        if email:
            params["mailto"] = email
        payload = json.loads(
            self.http.get("crossref", "https://api.crossref.org/works", params=params)
        )
        papers: list[Paper] = []
        for item in payload.get("message", {}).get("items", []):
            dates = (item.get("published") or {}).get("date-parts") or [[]]
            year = dates[0][0] if dates and dates[0] else None
            papers.append(
                Paper(
                    title=(item.get("title") or [""])[0],
                    source="crossref",
                    authors=[
                        " ".join(filter(None, [a.get("given"), a.get("family")]))
                        for a in item.get("author", [])
                    ],
                    abstract=item.get("abstract") or "",
                    year=year,
                    venue=(item.get("container-title") or [""])[0],
                    doi=item.get("DOI"),
                    citation_count=item.get("is-referenced-by-count") or 0,
                    publication_type=item.get("type") or "",
                    url=item.get("URL") or "",
                )
            )
        return papers


class UnpaywallSource:
    def __init__(self, http: CachedHttp):
        self.http = http

    def enrich(self, paper: Paper) -> Paper:
        email = self.http.settings.environment["unpaywall_email"]
        if not paper.doi or not email:
            return paper
        try:
            payload = json.loads(
                self.http.get(
                    "unpaywall",
                    f"https://api.unpaywall.org/v2/{paper.doi}",
                    params={"email": email},
                )
            )
        except SourceError as exc:
            paper.extra["unpaywall_error"] = str(exc)
            return paper
        best = payload.get("best_oa_location") or {}
        if payload.get("is_oa") and best:
            paper.pdf_url = paper.pdf_url or best.get("url_for_pdf")
            paper.url = paper.url or best.get("url") or ""
            paper.oa_status = payload.get("oa_status") or paper.oa_status
            paper.oa_license = best.get("license") or paper.oa_license
            paper.oa_version = best.get("version") or paper.oa_version
            paper.extra["oa_host_type"] = best.get("host_type")
        return paper


class CuratedSource:
    def __init__(self, settings: Settings):
        self.settings = settings

    def papers(self) -> list[Paper]:
        result: list[Paper] = []
        for item in self.settings.data.get("curated_papers", []):
            arxiv_id = normalize_arxiv_id(item.get("arxiv_id"))
            result.append(
                Paper(
                    title=item["title"],
                    source="curated",
                    arxiv_id=arxiv_id,
                    publication_type="seed",
                    url=f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else item.get("url", ""),
                    pdf_url=f"https://arxiv.org/pdf/{arxiv_id}.pdf" if arxiv_id else None,
                    oa_status="green" if arxiv_id else "",
                    oa_license="arxiv" if arxiv_id else "",
                    category=item.get("category", ""),
                    graph_depth=0,
                    extra={"curated": True},
                )
            )
        return result


def iter_queries(settings: Settings) -> Iterable[tuple[str, str]]:
    for category, queries in settings.data["topics"].items():
        for query in queries:
            yield category, query
