import json

from world_paper_miner.db import Catalog
from world_paper_miner.models import Paper, Resource
from world_paper_miner.site import build_site
from world_paper_miner.summarizer import extractive_review, summarize_catalog


def test_review_schema_and_extractive_evidence(settings):
    catalog = Catalog(settings.path("database"))
    paper = Paper(
        title="Thinking in Space",
        source="arxiv",
        year=2025,
        abstract=(
            "Spatial reasoning remains difficult for multimodal models. "
            "We present a cognitive-map framework for video understanding. "
            "We evaluate the method on a spatial benchmark and show improved accuracy."
        ),
        category="spatial_reasoning",
        status="accepted",
    )
    catalog.upsert(paper)
    review = extractive_review(paper, settings)
    catalog.upsert_review(review)
    saved = catalog.review_map()[paper.stable_id]
    assert saved.evidence_level == "abstract"
    assert "Thinking in Space" in saved.chinese_intro
    assert "cognitive-map" in saved.method


def test_summarize_is_resumable(settings):
    catalog = Catalog(settings.path("database"))
    catalog.upsert(
        Paper(
            title="Interactive 3D Worlds",
            source="test",
            abstract="We propose an interactive 3D world generation framework.",
            category="interactive_world_generation",
            status="accepted",
        )
    )
    first = summarize_catalog(catalog, settings)
    second = summarize_catalog(catalog, settings)
    assert first["created"] == 1
    assert second["cached"] == 1


def test_static_site_contains_search_data(settings):
    catalog = Catalog(settings.path("database"))
    paper = Paper(
        title="A Spatial World Model",
        source="test",
        abstract="We present a 3D world model.",
        category="spatial_reasoning",
        status="accepted",
    )
    catalog.upsert(paper)
    catalog.upsert_review(extractive_review(paper, settings))
    catalog.upsert_resource(
        Resource(
            title="Marble",
            kind="product",
            organization="World Labs",
            year=2025,
            url="https://example.org/marble",
        )
    )
    site = build_site(catalog, settings)
    payload = json.loads((site / "data" / "papers.json").read_text(encoding="utf-8"))
    assert payload["papers"][0]["review"]["chinese_intro"]
    assert payload["resources"][0]["title"] == "Marble"
    assert (site / "index.html").exists()
