from __future__ import annotations

import json
import os
import re
from pathlib import Path

import requests
from pypdf import PdfReader

from .config import Settings
from .db import Catalog
from .models import Paper, PaperReview


TOPIC_ZH = {
    "3d_4d_reconstruction": "三维/四维场景表征与重建",
    "spatial_reasoning": "空间推理与认知地图",
    "interactive_world_generation": "可交互世界生成",
    "physical_dynamics": "物理与动态模拟",
    "embodied_robotics": "具身智能与机器人",
    "benchmarks_surveys": "数据集、评测与综述",
}

SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def paper_kind(paper: Paper) -> str:
    title = paper.title.casefold()
    if "survey" in title or "review" in title:
        return "survey"
    if "benchmark" in title or "dataset" in title:
        return "benchmark"
    if paper.venue:
        return "peer_reviewed"
    if paper.arxiv_id or "preprint" in paper.publication_type.casefold():
        return "preprint"
    return "paper"


def _sentences(text: str) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    return [part.strip() for part in SENTENCE_RE.split(clean) if len(part.strip()) > 20]


def _pick(sentences: list[str], keywords: tuple[str, ...], fallback: str) -> str:
    for keyword in keywords:
        for sentence in sentences:
            if keyword in sentence.casefold():
                return sentence[:700]
    return fallback


def evidence_text(paper: Paper, settings: Settings) -> tuple[str, str]:
    if paper.abstract.strip():
        return paper.abstract.strip(), "abstract"
    if paper.pdf_path:
        path = settings.root / paper.pdf_path
        try:
            reader = PdfReader(str(path))
            text = " ".join((page.extract_text() or "") for page in reader.pages[:3])
            if text.strip():
                return text.strip(), "pdf-first-3-pages"
        except Exception:
            pass
    return paper.title, "metadata-only"


def extractive_review(paper: Paper, settings: Settings) -> PaperReview:
    evidence, level = evidence_text(paper, settings)
    sentences = _sentences(evidence)
    first = sentences[0] if sentences else "现有元数据未提供可抽取的摘要说明。"
    problem = _pick(
        sentences,
        ("challenge", "problem", "however", "lack", "difficult", "gap"),
        first,
    )
    method = _pick(
        sentences,
        ("we propose", "we present", "method", "framework", "model", "approach"),
        "摘要未明确说明核心方法。",
    )
    contribution = _pick(
        sentences,
        ("we show", "outperform", "achieve", "introduce", "demonstrate", "result"),
        "摘要未明确说明主要实验结论。",
    )
    datasets = _pick(
        sentences,
        ("dataset", "benchmark", "evaluate", "metric", "accuracy", "fid", "psnr"),
        "摘要未说明数据集或评测指标。",
    )
    limitation = _pick(
        sentences,
        ("limitation", "future", "remain", "fail", "bottleneck"),
        "摘要未直接讨论局限，需要阅读全文后补充。",
    )
    topic_zh = TOPIC_ZH.get(paper.category, paper.category or "空间智能")
    intro = (
        f"该论文归入“{topic_zh}”方向，题为《{paper.title}》。"
        f"根据{('摘要' if level == 'abstract' else '可用正文')}，其核心内容是：{first[:360]}"
    )
    extra = paper.extra or {}
    return PaperReview(
        stable_id=paper.stable_id,
        topic=paper.category or "uncategorized",
        paper_kind=paper_kind(paper),
        chinese_intro=intro,
        research_problem=problem,
        method=method,
        contributions=contribution,
        datasets_metrics=datasets,
        limitations=limitation,
        evidence_excerpt=evidence[:1500],
        evidence_level=level,
        summary_source="extractive-v1",
        project_url=str(extra.get("project_url") or ""),
        code_url=str(extra.get("code_url") or ""),
    )


class OpenAIRefiner:
    def __init__(self):
        self.key = os.getenv("OPENAI_API_KEY", "")
        self.base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

    @property
    def available(self) -> bool:
        return bool(self.key)

    def refine(self, review: PaperReview) -> PaperReview:
        prompt = {
            "title": "只依据证据生成中文论文卡片，不得补造数字或结论",
            "topic": review.topic,
            "evidence": review.evidence_excerpt,
            "required_json_keys": [
                "chinese_intro", "research_problem", "method", "contributions",
                "datasets_metrics", "limitations",
            ],
        }
        response = requests.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.key}"},
            json={
                "model": self.model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": "你是严谨的学术文献整理助手，仅输出JSON。"},
                    {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
                ],
            },
            timeout=90,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"].strip()
        content = re.sub(r"^```(?:json)?|```$", "", content, flags=re.I).strip()
        data = json.loads(content)
        for key in (
            "chinese_intro", "research_problem", "method", "contributions",
            "datasets_metrics", "limitations",
        ):
            if isinstance(data.get(key), str) and data[key].strip():
                setattr(review, key, data[key].strip())
        review.summary_source = f"openai-compatible:{self.model}"
        return review


def summarize_catalog(
    catalog: Catalog,
    settings: Settings,
    *,
    limit: int | None = None,
    use_llm: bool = False,
    force: bool = False,
) -> dict[str, int]:
    existing = catalog.review_map()
    papers = catalog.papers("status='accepted'")
    if limit is not None:
        papers = papers[:limit]
    refiner = OpenAIRefiner()
    counts = {"created": 0, "cached": 0, "llm_refined": 0, "llm_failed": 0}
    for paper in papers:
        if not force and paper.stable_id in existing:
            counts["cached"] += 1
            continue
        review = extractive_review(paper, settings)
        if use_llm and refiner.available:
            try:
                review = refiner.refine(review)
                counts["llm_refined"] += 1
            except (requests.RequestException, KeyError, ValueError, json.JSONDecodeError):
                counts["llm_failed"] += 1
        catalog.upsert_review(review)
        counts["created"] += 1
    return counts
