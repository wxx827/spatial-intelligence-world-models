from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import datetime
from typing import Iterable

from .config import Settings
from .models import Paper, normalize_title


TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]+", re.I)
SPATIAL_SIGNALS = {
    "3d", "4d", "spatial", "scene", "video", "embodied", "robot",
    "world", "environment", "occupancy", "lidar", "gaussian", "nerf",
    "physics", "physical", "interactive", "egocentric", "geometry",
}


def tokens(text: str) -> set[str]:
    return {token.casefold() for token in TOKEN_RE.findall(text)}


def classify(paper: Paper, settings: Settings) -> tuple[str, float]:
    haystack = f"{paper.title} {paper.abstract}".casefold()
    hay_tokens = tokens(haystack)
    best_category = "foundations"
    best = 0.0
    for category, phrases in settings.data["topics"].items():
        category_score = 0.0
        for phrase in phrases:
            phrase_tokens = tokens(phrase)
            if phrase.casefold() in haystack:
                phrase_score = 2.0 + 0.25 * len(phrase_tokens)
            elif phrase_tokens:
                phrase_score = len(phrase_tokens & hay_tokens) / len(phrase_tokens)
            else:
                phrase_score = 0.0
            category_score = max(category_score, phrase_score)
        if category_score > best:
            best_category, best = category, category_score
    confidence = min(1.0, best / 3.0)
    return best_category, confidence


def is_manually_rejected(paper: Paper, settings: Settings) -> bool:
    reject_ids = settings.data.get("manual_reject_ids") or set()
    if not reject_ids:
        return False
    keys = {key.casefold() for key in paper.dedupe_keys}
    if paper.catalog_id:
        keys.add(paper.catalog_id.casefold())
    return bool(keys & reject_ids)


def score_paper(paper: Paper, settings: Settings) -> float:
    category, relevance = classify(paper, settings)
    paper.category = category
    if is_manually_rejected(paper, settings):
        paper.score_details = {"manual_reject": 1.0}
        paper.score = 0.0
        paper.status = "rejected"
        return paper.score
    now = datetime.now().year
    recency = 0.0
    if paper.year:
        recency = max(0.0, 1.0 - max(0, now - paper.year) / 15)
    citations = min(1.0, math.log1p(max(0, paper.citation_count)) / math.log(1001))
    oa = 1.0 if paper.pdf_url else (0.35 if paper.oa_status else 0.0)
    graph = max(0.0, 1.0 - 0.4 * paper.graph_depth)
    foundation_bonus = 0.0
    normalized = normalize_title(paper.title)
    if any(normalize_title(seed) == normalized for seed in settings.data["seed_titles"]):
        foundation_bonus = 1.0
    excluded = any(
        term.casefold() in f"{paper.title} {paper.abstract}".casefold()
        for term in settings.data.get("exclude_terms", [])
    )
    paper_tokens = tokens(f"{paper.title} {paper.abstract}")
    spatial_hits = len(SPATIAL_SIGNALS & paper_tokens)
    spatiality = min(1.0, spatial_hits / 4)
    generic_world_model = (
        "world model" in f"{paper.title} {paper.abstract}".casefold()
        and spatial_hits <= 1
    )
    details = {
        "relevance": relevance,
        "recency": recency,
        "citations": citations,
        "open_access": oa,
        "graph": graph,
        "foundation_bonus": foundation_bonus,
        "spatiality": spatiality,
        "generic_world_model": 1.0 if generic_world_model else 0.0,
        "excluded": 1.0 if excluded else 0.0,
    }
    total = (
        0.42 * relevance
        + 0.16 * spatiality
        + 0.14 * recency
        + 0.12 * citations
        + 0.12 * oa
        + 0.03 * graph
        + 0.01 * foundation_bonus
    )
    if excluded:
        total *= 0.05
    elif generic_world_model:
        total *= 0.55
    paper.score_details = details
    paper.score = round(total, 6)
    accept = float(settings.data["accept_threshold"])
    review = float(settings.data["review_threshold"])
    paper.status = "accepted" if total >= accept else "review" if total >= review else "rejected"
    return paper.score


def apply_quotas(papers: Iterable[Paper], settings: Settings) -> list[Paper]:
    ranked = sorted(papers, key=lambda p: (p.score, p.citation_count), reverse=True)
    # The primary deliverable is an OA PDF corpus. Prefer downloadable papers
    # within each relevance tier, then fall back to metadata-only classics if
    # a category cannot fill its quota.
    selection_order = sorted(
        ranked,
        key=lambda p: (
            bool(p.pdf_path),
            bool(p.pdf_url),
            p.score,
            p.citation_count,
        ),
        reverse=True,
    )
    quotas = {k: int(v) for k, v in settings.data["quotas"].items()}
    target = settings.target_count
    has_full_pdf_corpus = sum(bool(p.pdf_path) for p in ranked) >= target
    chosen: list[Paper] = []
    seen: set[str] = set()
    grouped: dict[str, list[Paper]] = defaultdict(list)
    for paper in selection_order:
        grouped[paper.category].append(paper)
    for category, quota in quotas.items():
        category_count = 0
        for paper in grouped[category]:
            if category_count >= quota:
                break
            if paper.stable_id in seen:
                continue
            if paper.status == "rejected":
                continue
            if has_full_pdf_corpus and not paper.pdf_path:
                continue
            if not has_full_pdf_corpus and not (paper.pdf_path or paper.pdf_url):
                continue
            paper.status = "accepted"
            chosen.append(paper)
            seen.add(paper.stable_id)
            category_count += 1
    for paper in selection_order:
        if len(chosen) >= target:
            break
        if paper.stable_id not in seen and paper.status != "rejected":
            paper.status = "accepted"
            chosen.append(paper)
            seen.add(paper.stable_id)
    accepted = {p.stable_id for p in chosen}
    for paper in ranked:
        if paper.stable_id not in accepted and paper.status == "accepted":
            paper.status = "review"
    return ranked
