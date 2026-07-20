from world_paper_miner.models import Paper
from world_paper_miner.ranking import apply_quotas, classify, is_manually_rejected, score_paper


def test_classification_and_exclusion(settings):
    relevant = Paper(
        title="Learning a Robotic World Model",
        abstract="Action-conditioned latent dynamics for robot control.",
        source="test",
        year=2025,
        pdf_url="https://arxiv.org/pdf/2501.00001.pdf",
        oa_status="green",
    )
    category, confidence = classify(relevant, settings)
    assert category == "embodied_robotics"
    assert confidence > 0
    score_paper(relevant, settings)
    assert relevant.score > 0.28

    excluded = Paper(
        title="An Economic World Model",
        abstract="Macroeconomic forecasting.",
        source="test",
        year=2025,
    )
    score_paper(excluded, settings)
    assert excluded.status == "rejected"
    assert excluded.score_details["excluded"] == 1.0


def test_manual_reject_forces_rejection(settings):
    settings.data["manual_reject_ids"] = {"arxiv:2412.14171"}
    paper = Paper(
        title="Learning a Robotic World Model",
        abstract="Action-conditioned latent dynamics for robot control.",
        source="test",
        year=2025,
        arxiv_id="2412.14171",
        pdf_url="https://arxiv.org/pdf/2412.14171.pdf",
        oa_status="green",
    )
    assert is_manually_rejected(paper, settings)
    score_paper(paper, settings)
    assert paper.status == "rejected"
    assert paper.score == 0.0
    assert paper.score_details == {"manual_reject": 1.0}


def test_manual_reject_not_reaccepted_by_quota(settings):
    settings.data["manual_reject_ids"] = {"arxiv:2412.14171"}
    rejected = Paper(
        title="Rejected World Model",
        source="test",
        year=2025,
        arxiv_id="2412.14171",
        pdf_path="papers/foundations/2412.14171.pdf",
    )
    rejected.category = "foundations"
    score_paper(rejected, settings)
    good = Paper(title="Good World Model", source="test", year=2025)
    good.category = "foundations"
    good.score = 0.9
    good.status = "accepted"
    ranked = apply_quotas([rejected, good], settings)
    accepted_titles = {p.title for p in ranked if p.status == "accepted"}
    assert "Rejected World Model" not in accepted_titles


def test_quota_selection_is_bounded(settings):
    papers = []
    for index, category in enumerate(
        ["foundations", "model_based_rl", "embodied_robotics", "foundations"]
    ):
        paper = Paper(title=f"Paper {index}", source="test", year=2025)
        paper.category = category
        paper.score = 0.9 - index * 0.05
        paper.status = "accepted"
        papers.append(paper)
    ranked = apply_quotas(papers, settings)
    assert sum(p.status == "accepted" for p in ranked) == settings.target_count
    assert {p.category for p in ranked if p.status == "accepted"} == {
        "foundations", "model_based_rl", "embodied_robotics"
    }
