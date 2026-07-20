from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Settings:
    root: Path
    data: dict[str, Any]

    def path(self, name: str) -> Path:
        return self.root / self.data["paths"][name]

    @property
    def target_count(self) -> int:
        return int(self.data.get("target_count", 500))

    @property
    def environment(self) -> dict[str, str]:
        return {
            "openalex_key": os.getenv("OPENALEX_API_KEY", ""),
            "s2_key": os.getenv("SEMANTIC_SCHOLAR_API_KEY", ""),
            "unpaywall_email": os.getenv("UNPAYWALL_EMAIL", ""),
        }


def _load_manual_reject_ids(config_dir: Path) -> set[str]:
    overrides_path = config_dir / "manual_overrides.yaml"
    if not overrides_path.exists():
        return set()
    with overrides_path.open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle) or {}
    ids: set[str] = set()
    for entry in payload.get("manual_rejects", []) or []:
        if not isinstance(entry, dict):
            continue
        catalog_id = entry.get("catalog_id")
        if catalog_id:
            ids.add(str(catalog_id).strip().lower())
        arxiv_id = entry.get("arxiv_id")
        if arxiv_id:
            ids.add(f"arxiv:{str(arxiv_id).strip().lower().removesuffix('.pdf')}")
        doi = entry.get("doi")
        if doi:
            ids.add(f"doi:{str(doi).strip().lower()}")
    return ids


def load_settings(path: str | Path = "config/world_models.yaml") -> Settings:
    config_path = Path(path).resolve()
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    required = {"paths", "topics", "quotas", "network"}
    missing = required.difference(data)
    if missing:
        raise ValueError(f"Missing configuration sections: {sorted(missing)}")
    data["manual_reject_ids"] = _load_manual_reject_ids(config_path.parent)
    root = config_path.parent.parent
    return Settings(root=root, data=data)
