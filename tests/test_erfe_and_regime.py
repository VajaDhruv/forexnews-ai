import numpy as np
import pandas as pd
from app.db.models import ExtractedEvent, NewsArticle
from app.erfe.cross_currency import build_cross_currency_network
from app.erfe.fingerprint import generate_event_fingerprint
from app.erfe.similarity import find_similar_historical_events
from app.ml.regime import detect_market_regime


def test_market_regime_detection():
    # Trending up series
    prices = np.linspace(1.08, 1.12, 60)
    df = pd.DataFrame(
        {
            "open": prices - 0.0005,
            "high": prices + 0.0010,
            "low": prices - 0.0010,
            "close": prices,
        }
    )
    reg = detect_market_regime(df, jpy_momentum=-0.3, aud_momentum=0.4)
    assert reg["trend_regime"] == "TRENDING"
    assert reg["risk_regime"] == "RISK_ON"
    assert "TRENDING" in reg["regime_label"]


def test_erfe_fingerprint_and_similarity(db_session):
    ev = (
        db_session.query(ExtractedEvent)
        .join(NewsArticle, ExtractedEvent.article_id == NewsArticle.id)
        .order_by(NewsArticle.published_at.desc())
        .first()
    )
    assert ev is not None
    fp = generate_event_fingerprint(db_session, ev, pair_symbol="EUR/USD")
    assert fp.event_id == ev.id
    assert len(fp.vector_json) > 10

    sim = find_similar_historical_events(db_session, ev, pair_symbol="EUR/USD", top_k=5, horizon="1h")
    assert len(sim["matches"]) == 5
    for m in sim["matches"]:
        # Strictly prior timestamps (no look-ahead leakage)
        assert m["published_at"] < ev.article.published_at.isoformat()


def test_cross_currency_network(db_session):
    ev = db_session.query(ExtractedEvent).order_by(ExtractedEvent.id.desc()).first()
    net = build_cross_currency_network(db_session, ev)
    assert len(net["nodes"]) == 9  # 8 G8 + XAU
    assert len(net["edges"]) >= 9
    types = {e["evidence_type"] for e in net["edges"]}
    assert "CAUSAL_DIRECT" in types
