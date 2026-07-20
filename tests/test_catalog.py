from world_paper_miner.db import Catalog
from world_paper_miner.models import Paper, normalize_arxiv_id, normalize_doi


def test_identifier_normalization():
    assert normalize_doi("https://doi.org/10.1234/ABC") == "10.1234/abc"
    assert normalize_arxiv_id("https://arxiv.org/pdf/2401.12345v2.pdf") == "2401.12345"


def test_catalog_deduplicates_doi_and_merges_richer_data(settings):
    catalog = Catalog(settings.path("database"))
    first = Paper(title="A World Model", source="crossref", doi="10.1/ABC", year=2024)
    second = Paper(
        title="A World Model",
        source="openalex",
        doi="https://doi.org/10.1/abc",
        year=2024,
        abstract="A much richer abstract.",
        pdf_url="https://example.org/open.pdf",
        oa_status="green",
    )
    assert catalog.upsert(first) == catalog.upsert(second)
    papers = catalog.papers()
    assert len(papers) == 1
    assert papers[0].abstract == "A much richer abstract."
    assert papers[0].pdf_url == "https://example.org/open.pdf"


def test_catalog_deduplicates_normalized_title_and_year(settings):
    catalog = Catalog(settings.path("database"))
    catalog.upsert(Paper(title="World Models!", source="a", year=2018))
    catalog.upsert(Paper(title="World   Models", source="b", year=2018))
    assert len(catalog.papers()) == 1


def test_catalog_can_clear_duplicate_pdf_path(settings):
    catalog = Catalog(settings.path("database"))
    paper = Paper(
        title="Duplicate PDF",
        source="test",
        year=2024,
        pdf_path="papers/duplicate.pdf",
        pdf_sha256="a" * 64,
    )
    catalog.upsert(paper)
    paper.pdf_path = None
    paper.download_error = "duplicate content of doi:10.1/original"
    catalog.upsert(paper)
    saved = catalog.papers()[0]
    assert saved.pdf_path is None
    assert saved.download_error.startswith("duplicate content")
