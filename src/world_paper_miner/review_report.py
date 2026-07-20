from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from .config import Settings
from .db import Catalog
from .models import Paper
from .summarizer import TOPIC_ZH


def _paper_link(paper: Paper) -> str:
    if paper.pdf_path:
        pdf_path = paper.pdf_path.replace("\\", "/")
        return f"[本地 PDF](../{pdf_path})"
    if paper.arxiv_id:
        return f"[arXiv](https://arxiv.org/abs/{paper.arxiv_id})"
    if paper.doi:
        return f"[DOI](https://doi.org/{paper.doi})"
    return f"[来源]({paper.url})" if paper.url else "仅元数据"


def write_review_outline(catalog: Catalog, settings: Settings) -> Path:
    papers = catalog.papers("status='accepted'")
    reviews = catalog.review_map()
    grouped: dict[str, list[Paper]] = defaultdict(list)
    for paper in papers:
        grouped[paper.category or "uncategorized"].append(paper)
    for values in grouped.values():
        values.sort(
            key=lambda p: ((p.year or 0), p.score, p.citation_count), reverse=True
        )
    surveys = [
        p for p in papers
        if reviews.get(p.stable_id)
        and reviews[p.stable_id].paper_kind in {"survey", "benchmark"}
    ]
    years = Counter(p.year for p in papers if p.year)
    lines = [
        "# 空间智能世界模型综述写作提纲",
        "",
        "## 语料概况",
        f"- 可检索论文：{len(papers)}",
        f"- 本地 PDF：{sum(bool(p.pdf_path) for p in papers)}",
        f"- 2024–2026：{sum((p.year or 0) >= 2024 for p in papers)}",
        f"- 已生成结构化介绍：{sum(p.stable_id in reviews for p in papers)}",
        f"- 年份峰值：{', '.join(f'{year}（{count}）' for year, count in years.most_common(5))}",
        "",
        "## 建议的综述主线",
        "1. 从二维视觉表征走向三维/四维持久世界表征。",
        "2. 从被动重建走向可控生成、动态预测和物理模拟。",
        "3. 从局部感知走向认知地图、空间记忆与全局推理。",
        "4. 从开放环视频生成走向行动条件下的闭环交互。",
        "5. 从生成质量指标走向几何、物理、长期一致性和任务效用评测。",
        "",
        "## 定义与边界",
        "- 本库将空间智能世界模型定义为：能够表征、重建、生成、预测或模拟三维环境，并支持空间推理或主体交互的模型。",
        "- Marble、World API 等项目资料用于说明产业愿景，不作为同行评审论文计数。",
        "- “world model”仅作名称但缺少空间、动态或交互证据的工作会降权。",
        "",
    ]
    for category, label in TOPIC_ZH.items():
        category_papers = grouped.get(category, [])
        lines.extend(
            [
                f"## {label}",
                f"该分支当前收录 {len(category_papers)} 篇；"
                f"其中 2024–2026 年 {sum((p.year or 0) >= 2024 for p in category_papers)} 篇。",
                "",
                "### 代表性与最新论文",
            ]
        )
        for paper in category_papers[:15]:
            review = reviews.get(paper.stable_id)
            intro = review.chinese_intro if review else "尚未生成介绍。"
            lines.append(
                f"- **{paper.title}**（{paper.year or '年份未知'}，"
                f"{paper.venue or paper.source}）— {intro} {_paper_link(paper)}"
            )
        lines.extend(
            [
                "",
                "### 写作检查点",
                "- 比较输入模态、内部表示、时间跨度、控制信号与输出形式。",
                "- 区分视觉逼真度、几何一致性、物理合理性和任务有效性。",
                "- 核查论文详情中的“局限与待核查项”，不要仅依据摘要作强结论。",
                "",
            ]
        )
    lines.extend(["## 优先阅读的综述与评测", ""])
    for paper in sorted(
        surveys, key=lambda p: ((p.year or 0), p.citation_count), reverse=True
    )[:40]:
        lines.append(
            f"- **{paper.title}**（{paper.year or '年份未知'}）— {_paper_link(paper)}"
        )
    lines.extend(
        [
            "",
            "## 研究缺口候选",
            "- 生成世界的长期几何持久性与可编辑性缺少统一评测。",
            "- 视觉真实不等于物理可交互；碰撞、可供性和因果动力学仍需独立验证。",
            "- 空间推理基准与生成式世界模型之间尚缺统一的闭环任务。",
            "- 真实机器人策略在生成世界中的训练收益与 sim-to-real 可靠性证据不足。",
            "- 不同三维表示（显式几何、Gaussian Splatting、NeRF、occupancy、点云）的公平比较仍不充分。",
            "",
            "## 使用说明",
            "- 本文件自动生成，用于搭建综述结构，不替代阅读全文。",
            "- 在本地网站中按主题、年份、类型和 PDF 状态筛选，并打开每篇论文的证据摘录。",
        ]
    )
    output = settings.root / "reports" / "spatial_intelligence_review_outline.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")
    write_quality_sample(catalog, settings)
    return output


def write_quality_sample(catalog: Catalog, settings: Settings) -> Path:
    reviews = catalog.review_map()
    grouped: dict[str, list[Paper]] = defaultdict(list)
    for paper in catalog.papers("status='accepted'"):
        if paper.stable_id in reviews:
            grouped[paper.category].append(paper)
    lines = [
        "# 论文介绍抽样核查",
        "",
        "每个主题按最新年份与相关性抽取 10 篇。`待核查` 表示摘要没有直接给出该字段，"
        "写综述时应阅读全文，不应把缺失信息推断为论文结论。",
        "",
    ]
    for category, label in TOPIC_ZH.items():
        sample = sorted(
            grouped.get(category, []),
            key=lambda p: ((p.year or 0), p.score),
            reverse=True,
        )[:10]
        lines.extend([f"## {label}", ""])
        for paper in sample:
            review = reviews[paper.stable_id]
            missing = [
                name for name, value in (
                    ("方法", review.method),
                    ("结果", review.contributions),
                    ("数据集/指标", review.datasets_metrics),
                    ("局限", review.limitations),
                )
                if "未" in value and ("说明" in value or "讨论" in value)
            ]
            flag = f"；待核查：{'、'.join(missing)}" if missing else "；字段完整"
            lines.append(
                f"- {paper.title}（{paper.year or '年份未知'}；证据："
                f"{review.evidence_level}{flag}）"
            )
        lines.append("")
    output = settings.root / "reports" / "summary_quality_sample.md"
    output.write_text("\n".join(lines), encoding="utf-8")
    return output
