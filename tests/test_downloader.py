from pypdf import PdfWriter
import pytest

from world_paper_miner.downloader import (
    PdfValidationError,
    is_eligible_oa,
    safe_component,
    validate_pdf,
)
from world_paper_miner.models import Paper


def test_safe_windows_filename():
    assert safe_component('doi:10.1/a<b>c?') == "doi_10.1_a_b_c"


def test_open_access_gate():
    arxiv = Paper(
        title="Open",
        source="arxiv",
        arxiv_id="2401.00001",
        pdf_url="https://arxiv.org/pdf/2401.00001.pdf",
    )
    unknown = Paper(
        title="Unknown",
        source="web",
        pdf_url="https://unknown.example/paper.pdf",
    )
    assert is_eligible_oa(arxiv)
    assert not is_eligible_oa(unknown)


def test_pdf_validation(tmp_path):
    valid = tmp_path / "valid.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.add_metadata({"/Padding": "x" * 12_000})
    with valid.open("wb") as handle:
        writer.write(handle)
    digest, pages = validate_pdf(valid)
    assert len(digest) == 64
    assert pages == 1

    invalid = tmp_path / "invalid.pdf"
    invalid.write_bytes(b"<html>not a pdf</html>" * 1000)
    with pytest.raises(PdfValidationError):
        validate_pdf(invalid)
