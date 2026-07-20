import json

from world_paper_miner.exports import (
    export_catalog,
    select_supplemental_links,
    write_report,
)
from world_paper_miner.models import Paper


def test_exports_and_report(settings):
    paper = Paper(
        title="World Models",
        source="arxiv",
        authors=["David Ha", "Jürgen Schmidhuber"],
        year=2018,
        arxiv_id="1803.10122",
        category="foundations",
        status="accepted",
        score=0.9,
        pdf_path="papers/foundations/1803.10122.pdf",
        pdf_sha256="a" * 64,
    )
    export_catalog([paper], settings)
    report = write_report([paper], settings)

    assert (settings.path("exports") / "papers.csv").exists()
    line = (settings.path("exports") / "papers.jsonl").read_text(encoding="utf-8")
    assert json.loads(line)["arxiv_id"] == "1803.10122"
    assert "@article{" in (
        settings.path("exports") / "references.bib"
    ).read_text(encoding="utf-8")
    assert "PDFs verified: 1" in report.read_text(encoding="utf-8")


def test_recent_supplemental_links_exclude_open_and_old(settings):
    recent_closed = Paper(
        title="Recent Restricted Paper",
        source="crossref",
        year=2025,
        venue="IEEE Transactions on Pattern Analysis and Machine Intelligence",
        doi="10.1/recent",
        category="foundations",
        score=0.8,
    )
    recent_open = Paper(
        title="Recent Open Paper",
        source="arxiv",
        year=2025,
        arxiv_id="2501.00001",
        pdf_url="https://arxiv.org/pdf/2501.00001.pdf",
        category="foundations",
        score=0.9,
    )
    old_closed = Paper(
        title="Old Restricted Paper",
        source="crossref",
        year=2010,
        doi="10.1/old",
        category="foundations",
        score=0.9,
    )
    result = select_supplemental_links(
        [recent_closed, recent_open, old_closed], settings
    )
    assert [paper.title for paper in result] == ["Recent Restricted Paper"]
