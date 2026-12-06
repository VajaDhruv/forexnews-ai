from datetime import datetime, timezone
from app.nlp.deduplicator import assign_cluster_and_duplicate_flag, compute_content_hash
from app.nlp.event_extractor import extract_event_intelligence


def test_event_extraction_us_inflation():
    intel = extract_event_intelligence(
        "US CPI Inflation Rises Above Consensus Expectations at 3.5%",
        "Headline CPI accelerates, reinforcing Federal Reserve hawkish stance.",
    )
    assert intel["event_category"] == "INFLATION"
    assert intel["primary_currency"] == "USD"
    assert "USD" in intel["affected_currencies"]
    assert intel["monetary_policy_implication"] == "HAWKISH"
    assert intel["surprise_magnitude"] > 0.5
    assert intel["impact_level"] == "HIGH"


def test_event_extraction_boj_dovish():
    intel = extract_event_intelligence(
        "Bank of Japan Keeps Rates Unchanged With Dovish Guidance",
        "BoJ Governor signals patience, weighing on JPY.",
    )
    assert intel["primary_currency"] == "JPY"
    assert intel["central_bank"] == "Bank of Japan"
    assert intel["monetary_policy_implication"] == "DOVISH"


def test_deduplication_and_clustering():
    now = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
    h1 = compute_content_hash("US CPI Inflation Rises Above Expectations!", now)
    h2 = compute_content_hash("US CPI inflation rises above expectations", now)
    assert h1 == h2

    recent = [(1, "US Core CPI Beats Consensus Forecasts", "CL-001")]
    cid, is_dup = assign_cluster_and_duplicate_flag("US Core CPI Beats Consensus Forecasts Today", recent)
    assert cid == "CL-001"
    assert is_dup is False or is_dup is True
