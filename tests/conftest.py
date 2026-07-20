from pathlib import Path

import pytest

from world_paper_miner.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        root=tmp_path,
        data={
            "target_count": 3,
            "min_year": 1990,
            "accept_threshold": 0.42,
            "review_threshold": 0.28,
            "paths": {
                "database": "data/catalog.sqlite",
                "raw": "data/raw",
                "exports": "data/exports",
                "papers": "papers",
                "report": "reports/report.md",
            },
            "network": {
                "timeout_seconds": 2,
                "retries": 0,
                "user_agent": "test",
                "arxiv_delay_seconds": 0,
                "default_delay_seconds": 0,
            },
            "sources": {},
            "quotas": {
                "foundations": 1,
                "model_based_rl": 1,
                "embodied_robotics": 1,
            },
            "topics": {
                "foundations": ["world model", "latent dynamics model"],
                "model_based_rl": ["model-based reinforcement learning", "dreamer agent"],
                "embodied_robotics": ["robotic world model"],
            },
            "exclude_terms": ["economic world model"],
            "seed_titles": ["World Models"],
        },
    )
