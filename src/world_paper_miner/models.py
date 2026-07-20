from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Any


def normalize_doi(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip().lower()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value)
    value = re.sub(r"^doi:\s*", "", value)
    return value or None


def normalize_arxiv_id(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip().lower()
    value = re.sub(r"^https?://arxiv\.org/(?:abs|pdf)/", "", value)
    value = value.removesuffix(".pdf")
    return re.sub(r"v\d+$", "", value) or None


def normalize_title(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


@dataclass
class Paper:
    title: str
    source: str
    catalog_id: str | None = None
    authors: list[str] = field(default_factory=list)
    abstract: str = ""
    year: int | None = None
    venue: str = ""
    doi: str | None = None
    arxiv_id: str | None = None
    openalex_id: str | None = None
    s2_id: str | None = None
    citation_count: int = 0
    influential_citation_count: int = 0
    publication_type: str = ""
    url: str = ""
    pdf_url: str | None = None
    oa_status: str = ""
    oa_license: str = ""
    oa_version: str = ""
    category: str = ""
    status: str = "candidate"
    score: float = 0.0
    score_details: dict[str, float] = field(default_factory=dict)
    graph_depth: int = 0
    pdf_path: str | None = None
    pdf_sha256: str | None = None
    download_error: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.title = " ".join(self.title.split())
        self.doi = normalize_doi(self.doi)
        self.arxiv_id = normalize_arxiv_id(self.arxiv_id)
        self.authors = [a.strip() for a in self.authors if a and a.strip()]

    @property
    def stable_id(self) -> str:
        if self.catalog_id:
            return self.catalog_id
        if self.doi:
            return f"doi:{self.doi}"
        if self.arxiv_id:
            return f"arxiv:{self.arxiv_id}"
        if self.openalex_id:
            return f"openalex:{self.openalex_id.rsplit('/', 1)[-1].lower()}"
        digest = hashlib.sha1(
            f"{normalize_title(self.title)}|{self.year or 0}".encode("utf-8")
        ).hexdigest()[:16]
        return f"title:{digest}"

    @property
    def dedupe_keys(self) -> set[str]:
        keys = {self.stable_id}
        if self.doi:
            keys.add(f"doi:{self.doi}")
        if self.arxiv_id:
            keys.add(f"arxiv:{self.arxiv_id}")
        if self.openalex_id:
            keys.add(f"openalex:{self.openalex_id.rsplit('/', 1)[-1].lower()}")
        if self.s2_id:
            keys.add(f"s2:{self.s2_id.lower()}")
        title = normalize_title(self.title)
        if title:
            keys.add(f"title:{title}|{self.year or 0}")
        return keys

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PaperReview:
    stable_id: str
    topic: str
    paper_kind: str
    chinese_intro: str
    research_problem: str
    method: str
    contributions: str
    datasets_metrics: str
    limitations: str
    evidence_excerpt: str
    evidence_level: str = "abstract"
    summary_source: str = "extractive-v1"
    project_url: str = ""
    code_url: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Resource:
    title: str
    kind: str
    organization: str
    year: int
    url: str
    description: str = ""

    @property
    def resource_id(self) -> str:
        digest = hashlib.sha1(self.url.encode("utf-8")).hexdigest()[:16]
        return f"resource:{digest}"
