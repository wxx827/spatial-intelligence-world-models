from __future__ import annotations

import hashlib
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from pypdf import PdfReader

from .config import Settings
from .models import Paper


TRUSTED_OA_HOST_SUFFIXES = (
    "arxiv.org",
    "openalex.org",
    "semanticscholar.org",
    "acm.org",
    "ieee.org",
    "springer.com",
    "nature.com",
    "plos.org",
    "frontiersin.org",
    "mdpi.com",
    "biorxiv.org",
    "openreview.net",
)


class PdfValidationError(ValueError):
    pass


def safe_component(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    value = re.sub(r"\s+", "_", value).strip("._ ")
    return value[:100] or "paper"


def is_eligible_oa(paper: Paper) -> bool:
    if not paper.pdf_url or not paper.pdf_url.startswith(("http://", "https://")):
        return False
    if paper.arxiv_id and "arxiv.org" in paper.pdf_url:
        return True
    if paper.oa_status or paper.oa_license or paper.extra.get("is_oa"):
        return True
    host = (urlparse(paper.pdf_url).hostname or "").casefold()
    return any(host == suffix or host.endswith("." + suffix) for suffix in TRUSTED_OA_HOST_SUFFIXES)


def validate_pdf(path: str | Path, min_bytes: int = 10_240) -> tuple[str, int]:
    path = Path(path)
    size = path.stat().st_size
    if size < min_bytes:
        raise PdfValidationError(f"file is only {size} bytes")
    with path.open("rb") as handle:
        if handle.read(5) != b"%PDF-":
            raise PdfValidationError("missing PDF signature")
    try:
        pages = len(PdfReader(str(path)).pages)
    except Exception as exc:
        raise PdfValidationError(f"PDF parser failed: {exc}") from exc
    if pages < 1:
        raise PdfValidationError("PDF has no pages")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest, pages


class Downloader:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.session = requests.Session()
        self.session.headers["User-Agent"] = settings.data["network"]["user_agent"]
        self._last_by_host: dict[str, float] = {}

    def destination(self, paper: Paper) -> Path:
        category = safe_component(paper.category or "uncategorized")
        identity = paper.arxiv_id or paper.doi or paper.stable_id.split(":", 1)[-1]
        return self.settings.path("papers") / category / f"{safe_component(identity)}.pdf"

    def download(self, paper: Paper) -> Paper:
        if not is_eligible_oa(paper):
            paper.download_error = "metadata-only: no verified open-access PDF URL"
            return paper
        destination = self.destination(paper)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            try:
                digest, pages = validate_pdf(destination)
                paper.pdf_path = str(destination.relative_to(self.settings.root))
                paper.pdf_sha256 = digest
                paper.download_error = None
                paper.extra["pdf_pages"] = pages
                return paper
            except PdfValidationError:
                destination.rename(destination.with_suffix(".invalid.pdf"))
        temp = destination.with_suffix(".pdf.part")
        # PDF mirrors are less reliable than metadata APIs. Keep a bad mirror
        # from blocking a large resumable batch for several minutes.
        retries = min(1, int(self.settings.data["network"]["retries"]))
        timeout = min(20, int(self.settings.data["network"]["timeout_seconds"]))
        host = urlparse(paper.pdf_url or "").hostname or "unknown"
        for attempt in range(retries + 1):
            try:
                elapsed = time.monotonic() - self._last_by_host.get(host, 0)
                delay = float(self.settings.data["network"]["default_delay_seconds"])
                if elapsed < delay:
                    time.sleep(delay - elapsed)
                with self.session.get(
                    paper.pdf_url, timeout=timeout, stream=True, allow_redirects=True
                ) as response:
                    self._last_by_host[host] = time.monotonic()
                    if response.status_code in {401, 402, 403}:
                        paper.download_error = (
                            f"metadata-only: access denied ({response.status_code})"
                        )
                        return paper
                    if response.status_code == 429 or response.status_code >= 500:
                        raise requests.HTTPError(
                            f"HTTP {response.status_code}", response=response
                        )
                    response.raise_for_status()
                    with temp.open("wb") as handle:
                        for chunk in response.iter_content(1024 * 128):
                            if chunk:
                                handle.write(chunk)
                digest, pages = validate_pdf(temp)
                os.replace(temp, destination)
                paper.pdf_path = str(destination.relative_to(self.settings.root))
                paper.pdf_sha256 = digest
                paper.download_error = None
                paper.extra["pdf_pages"] = pages
                return paper
            except (requests.RequestException, PdfValidationError, OSError) as exc:
                temp.unlink(missing_ok=True)
                if attempt >= retries:
                    paper.download_error = str(exc)
                    return paper
                retry_after = 0
                response = getattr(exc, "response", None)
                if response is not None:
                    retry_after = int(response.headers.get("Retry-After", "0") or 0)
                time.sleep(max(retry_after, 2**attempt))
        return paper
