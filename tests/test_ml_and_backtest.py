from app.ml.confidence import evaluate_confidence_and_contradictions
from app.ml.models import HybridEnsembleModel
import numpy as np


def test_confidence_filter_abstains_on_contradictions():
    res = evaluate_confidence_and_contradictions(
        probs={"BULLISH": 0.36, "BEARISH": 0.34, "NEUTRAL": 0.30},
        features={"pair_exposure_sign": 0.0, "aligned_surprise": 0.0, "surprise_magnitude": 0.02, "rsi_14": 75.0, "priced_in_alignment": 0.8},
        model_agreement=0.40,
        similarity_summary={"total_matches": 5, "bullish_count": 2, "bearish_count": 2, "regime_match_count": 1},
    )
    assert res["is_abstained"] is True
    assert res["confidence_tier"] == "NO RELIABLE PREDICTION"
    assert res["predicted_direction"] == "ABSTAIN"


def test_confidence_filter_high_confidence():
    res = evaluate_confidence_and_contradictions(
        probs={"BULLISH": 0.72, "BEARISH": 0.14, "NEUTRAL": 0.14},
        features={"pair_exposure_sign": 1.0, "aligned_surprise": 1.4, "surprise_magnitude": 1.4, "rsi_14": 52.0, "priced_in_alignment": 0.1},
        model_agreement=1.0,
        similarity_summary={"total_matches": 7, "bullish_count": 6, "bearish_count": 1, "regime_match_count": 6},
    )
    assert res["is_abstained"] is False
    assert res["confidence_tier"] == "HIGH CONFIDENCE"
    assert res["predicted_direction"] == "BULLISH"


def test_hybrid_ensemble_fit_predict():
    rng = np.random.default_rng(7)
    X = rng.normal(0, 1, size=(90, 25))
    y = rng.integers(0, 3, size=90)
    mdl = HybridEnsembleModel().fit(X, y)
    probs, agr = mdl.predict_proba_with_agreement(X[:5])
    assert probs.shape == (5, 3)
    assert np.allclose(probs.sum(axis=1), 1.0, atol=1e-4)
    assert ((agr >= 0.0) & (agr <= 1.0)).all()
