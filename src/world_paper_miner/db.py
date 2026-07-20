from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator

from .models import Paper, PaperReview, Resource


SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
  stable_id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  normalized_title TEXT NOT NULL,
  authors_json TEXT NOT NULL,
  abstract TEXT NOT NULL DEFAULT '',
  year INTEGER,
  venue TEXT NOT NULL DEFAULT '',
  doi TEXT, arxiv_id TEXT, openalex_id TEXT, s2_id TEXT,
  citation_count INTEGER NOT NULL DEFAULT 0,
  influential_citation_count INTEGER NOT NULL DEFAULT 0,
  publication_type TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL,
  url TEXT NOT NULL DEFAULT '',
  pdf_url TEXT,
  oa_status TEXT NOT NULL DEFAULT '',
  oa_license TEXT NOT NULL DEFAULT '',
  oa_version TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'candidate',
  score REAL NOT NULL DEFAULT 0,
  score_details_json TEXT NOT NULL DEFAULT '{}',
  graph_depth INTEGER NOT NULL DEFAULT 0,
  pdf_path TEXT, pdf_sha256 TEXT, download_error TEXT,
  extra_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_papers_doi ON papers(doi);
CREATE INDEX IF NOT EXISTS idx_papers_arxiv ON papers(arxiv_id);
CREATE INDEX IF NOT EXISTS idx_papers_title ON papers(normalized_title, year);
CREATE INDEX IF NOT EXISTS idx_papers_status ON papers(status, score DESC);
CREATE TABLE IF NOT EXISTS aliases (
  alias_key TEXT PRIMARY KEY,
  stable_id TEXT NOT NULL REFERENCES papers(stable_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS api_cache (
  cache_key TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  payload TEXT NOT NULL,
  fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  command TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL,
  details_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS paper_reviews (
  stable_id TEXT PRIMARY KEY REFERENCES papers(stable_id) ON DELETE CASCADE,
  topic TEXT NOT NULL,
  paper_kind TEXT NOT NULL,
  chinese_intro TEXT NOT NULL,
  research_problem TEXT NOT NULL,
  method TEXT NOT NULL,
  contributions TEXT NOT NULL,
  datasets_metrics TEXT NOT NULL,
  limitations TEXT NOT NULL,
  evidence_excerpt TEXT NOT NULL,
  evidence_level TEXT NOT NULL,
  summary_source TEXT NOT NULL,
  project_url TEXT NOT NULL DEFAULT '',
  code_url TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS paper_edges (
  source_id TEXT NOT NULL,
  target_id TEXT NOT NULL,
  relation TEXT NOT NULL,
  PRIMARY KEY(source_id, target_id, relation)
);
CREATE TABLE IF NOT EXISTS resources (
  resource_id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  kind TEXT NOT NULL,
  organization TEXT NOT NULL,
  year INTEGER NOT NULL,
  url TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT ''
);
"""


class Catalog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA journal_mode=WAL")
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def resolve(self, paper: Paper) -> str | None:
        keys = sorted(paper.dedupe_keys)
        if not keys:
            return None
        marks = ",".join("?" for _ in keys)
        with self.connect() as con:
            row = con.execute(
                f"SELECT stable_id FROM aliases WHERE alias_key IN ({marks}) LIMIT 1",
                keys,
            ).fetchone()
        return row["stable_id"] if row else None

    def upsert(self, paper: Paper) -> str:
        from .models import normalize_title

        # Records read from this catalog already have an authoritative primary
        # key. Do not let a shared secondary identifier redirect their update
        # to another legacy duplicate row.
        existing = paper.catalog_id or self.resolve(paper)
        stable_id = existing or paper.stable_id
        paper.catalog_id = stable_id
        now = datetime.now(timezone.utc).isoformat()
        values = (
            stable_id, paper.title, normalize_title(paper.title),
            json.dumps(paper.authors, ensure_ascii=False), paper.abstract,
            paper.year, paper.venue, paper.doi, paper.arxiv_id,
            paper.openalex_id, paper.s2_id, paper.citation_count,
            paper.influential_citation_count, paper.publication_type,
            paper.source, paper.url, paper.pdf_url, paper.oa_status,
            paper.oa_license, paper.oa_version, paper.category, paper.status,
            paper.score, json.dumps(paper.score_details), paper.graph_depth,
            paper.pdf_path, paper.pdf_sha256, paper.download_error,
            json.dumps(paper.extra, ensure_ascii=False), now, now,
        )
        with self.connect() as con:
            con.execute(
                """INSERT INTO papers VALUES (
                ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                ) ON CONFLICT(stable_id) DO UPDATE SET
                title=excluded.title,
                authors_json=CASE WHEN length(excluded.authors_json)>length(papers.authors_json)
                                  THEN excluded.authors_json ELSE papers.authors_json END,
                abstract=CASE WHEN length(excluded.abstract)>length(papers.abstract)
                              THEN excluded.abstract ELSE papers.abstract END,
                year=COALESCE(papers.year,excluded.year),
                venue=CASE WHEN excluded.venue!='' THEN excluded.venue ELSE papers.venue END,
                doi=COALESCE(papers.doi,excluded.doi),
                arxiv_id=COALESCE(papers.arxiv_id,excluded.arxiv_id),
                openalex_id=COALESCE(papers.openalex_id,excluded.openalex_id),
                s2_id=COALESCE(papers.s2_id,excluded.s2_id),
                citation_count=max(papers.citation_count,excluded.citation_count),
                pdf_url=COALESCE(papers.pdf_url,excluded.pdf_url),
                oa_status=CASE WHEN excluded.oa_status!='' THEN excluded.oa_status ELSE papers.oa_status END,
                oa_license=CASE WHEN excluded.oa_license!='' THEN excluded.oa_license ELSE papers.oa_license END,
                category=CASE WHEN excluded.category!='' THEN excluded.category ELSE papers.category END,
                status=excluded.status,score=excluded.score,
                score_details_json=excluded.score_details_json,
                pdf_path=CASE
                  WHEN excluded.download_error LIKE 'duplicate content%'
                    OR excluded.download_error LIKE 'verification failed:%'
                  THEN excluded.pdf_path
                  ELSE COALESCE(excluded.pdf_path,papers.pdf_path)
                END,
                pdf_sha256=CASE
                  WHEN excluded.download_error LIKE 'verification failed:%'
                  THEN excluded.pdf_sha256
                  ELSE COALESCE(excluded.pdf_sha256,papers.pdf_sha256)
                END,
                download_error=excluded.download_error,updated_at=excluded.updated_at
                """,
                values,
            )
            for key in paper.dedupe_keys | {stable_id}:
                con.execute(
                    "INSERT OR REPLACE INTO aliases(alias_key,stable_id) VALUES (?,?)",
                    (key, stable_id),
                )
        return stable_id

    def save_many(self, papers: Iterable[Paper]) -> int:
        return sum(1 for paper in papers if self.upsert(paper))

    def papers(self, where: str = "1=1", params: tuple = ()) -> list[Paper]:
        with self.connect() as con:
            rows = con.execute(
                f"SELECT * FROM papers WHERE {where} ORDER BY score DESC, citation_count DESC",
                params,
            ).fetchall()
        return [self._from_row(row) for row in rows]

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Paper:
        return Paper(
            title=row["title"], source=row["source"], catalog_id=row["stable_id"],
            authors=json.loads(row["authors_json"]), abstract=row["abstract"],
            year=row["year"], venue=row["venue"], doi=row["doi"],
            arxiv_id=row["arxiv_id"], openalex_id=row["openalex_id"],
            s2_id=row["s2_id"], citation_count=row["citation_count"],
            influential_citation_count=row["influential_citation_count"],
            publication_type=row["publication_type"], url=row["url"],
            pdf_url=row["pdf_url"], oa_status=row["oa_status"],
            oa_license=row["oa_license"], oa_version=row["oa_version"],
            category=row["category"], status=row["status"], score=row["score"],
            score_details=json.loads(row["score_details_json"]),
            graph_depth=row["graph_depth"], pdf_path=row["pdf_path"],
            pdf_sha256=row["pdf_sha256"], download_error=row["download_error"],
            extra=json.loads(row["extra_json"]),
        )

    def cache_get(self, key: str) -> str | None:
        with self.connect() as con:
            row = con.execute(
                "SELECT payload FROM api_cache WHERE cache_key=?", (key,)
            ).fetchone()
        return row["payload"] if row else None

    def cache_put(self, key: str, source: str, payload: str) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO api_cache VALUES (?,?,?,?)",
                (key, source, payload, datetime.now(timezone.utc).isoformat()),
            )

    def upsert_review(self, review: PaperReview) -> None:
        with self.connect() as con:
            con.execute(
                """INSERT OR REPLACE INTO paper_reviews VALUES
                (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    review.stable_id,
                    review.topic,
                    review.paper_kind,
                    review.chinese_intro,
                    review.research_problem,
                    review.method,
                    review.contributions,
                    review.datasets_metrics,
                    review.limitations,
                    review.evidence_excerpt,
                    review.evidence_level,
                    review.summary_source,
                    review.project_url,
                    review.code_url,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def review_map(self) -> dict[str, PaperReview]:
        with self.connect() as con:
            rows = con.execute("SELECT * FROM paper_reviews").fetchall()
        return {
            row["stable_id"]: PaperReview(
                stable_id=row["stable_id"],
                topic=row["topic"],
                paper_kind=row["paper_kind"],
                chinese_intro=row["chinese_intro"],
                research_problem=row["research_problem"],
                method=row["method"],
                contributions=row["contributions"],
                datasets_metrics=row["datasets_metrics"],
                limitations=row["limitations"],
                evidence_excerpt=row["evidence_excerpt"],
                evidence_level=row["evidence_level"],
                summary_source=row["summary_source"],
                project_url=row["project_url"],
                code_url=row["code_url"],
            )
            for row in rows
        }

    def add_edge(self, source_id: str, target_id: str, relation: str) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT OR IGNORE INTO paper_edges VALUES (?,?,?)",
                (source_id, target_id, relation),
            )

    def edges(self) -> list[dict[str, str]]:
        with self.connect() as con:
            rows = con.execute("SELECT * FROM paper_edges").fetchall()
        return [dict(row) for row in rows]

    def upsert_resource(self, resource: Resource) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO resources VALUES (?,?,?,?,?,?,?)",
                (
                    resource.resource_id,
                    resource.title,
                    resource.kind,
                    resource.organization,
                    resource.year,
                    resource.url,
                    resource.description,
                ),
            )

    def resources(self) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT * FROM resources ORDER BY year DESC, title"
            ).fetchall()
        return [dict(row) for row in rows]
