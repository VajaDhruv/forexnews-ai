from typing import Any


def evaluate_confidence_and_contradictions(
    probs: dict[str, float],
    features: dict[str, float],
    model_agreement: float,
    similarity_summary: dict[str, Any] | None = None,
    high_threshold: float = 0.56,
    moderate_threshold: float = 0.44,
) -> dict[str, Any]:
    """
    Contradiction & Uncertainty Engine + Confidence-Based Prediction Filter.
    Can abstain with 'NO RELIABLE PREDICTION' when evidence is insufficient or contradictory.
    """
    bull = float(probs.get("BULLISH", 0.33))
    bear = float(probs.get("BEARISH", 0.33))
    neut = float(probs.get("NEUTRAL", 0.34))

    sorted_p = sorted([("BULLISH", bull), ("BEARISH", bear), ("NEUTRAL", neut)], key=lambda x: x[1], reverse=True)
    top_dir, top_prob = sorted_p[0]
    second_prob = sorted_p[1][1]
    margin = top_prob - second_prob

    supporting: list[str] = []
    contradictory: list[str] = []

    # 1. Direct currency exposure check
    if features.get("pair_exposure_sign", 0.0) == 0.0:
        contradictory.append("No direct primary-currency exposure in this pair (indirect spillover only)")

    # 2. Surprise & sentiment check
    aligned_surp = features.get("aligned_surprise", 0.0)
    if abs(aligned_surp) >= 0.6:
        supporting.append(f"Aligned economic surprise ({aligned_surp:+.2f}) supports directional move")
    elif abs(features.get("surprise_magnitude", 0.0)) < 0.15:
        contradictory.append("In-line economic release with minimal surprise magnitude")

    # 3. Priced-in / RSI overextension check
    rsi = features.get("rsi_14", 50.0)
    priced_in = features.get("priced_in_alignment", 0.0)
    if priced_in > 0.45:
        contradictory.append(f"Pre-event 24h momentum ({priced_in:+.2f}%) suggests move may be partially priced in")
    if (top_dir == "BULLISH" and rsi > 72) or (top_dir == "BEARISH" and rsi < 28):
        contradictory.append(f"Extreme RSI ({rsi:.1f}) raises mean-reversion risk")

    # 4. Historical similarity & regime consistency check
    if similarity_summary:
        total_m = similarity_summary.get("total_matches", 0)
        reg_m = similarity_summary.get("regime_match_count", 0)
        b_cnt = similarity_summary.get("bullish_count", 0)
        r_cnt = similarity_summary.get("bearish_count", 0)
        if total_m >= 3:
            if (top_dir == "BULLISH" and b_cnt >= r_cnt + 2) or (top_dir == "BEARISH" and r_cnt >= b_cnt + 2):
                supporting.append(f"Historical analogues align ({b_cnt} bullish vs {r_cnt} bearish out of {total_m})")
            elif abs(b_cnt - r_cnt) <= 1:
                contradictory.append(f"Historical analogues are split ({b_cnt} bullish vs {r_cnt} bearish)")
            if reg_m < total_m / 2:
                contradictory.append(f"Current market regime differs from {total_m - reg_m} of {total_m} historical matches")
        else:
            contradictory.append("Insufficient prior historical analogues (<3 matches)")

    # 5. Model agreement check
    if model_agreement >= 0.75:
        supporting.append(f"Strong ensemble model agreement ({model_agreement:.0%})")
    elif model_agreement < 0.50:
        contradictory.append(f"Low agreement across ensemble sub-models ({model_agreement:.0%})")

    # Composite calibrated confidence score
    penalty = 0.06 * len(contradictory)
    confidence_score = max(0.15, min(0.95, 0.55 * top_prob + 0.30 * margin + 0.25 * model_agreement - penalty))

    # Abstention logic
    if (
        confidence_score < moderate_threshold
        or margin < 0.06
        or (len(contradictory) >= 3 and confidence_score < high_threshold)
        or top_dir == "NEUTRAL" and confidence_score < moderate_threshold + 0.05
    ):
        tier = "NO RELIABLE PREDICTION"
        final_dir = "ABSTAIN"
        is_abstained = True
    elif confidence_score >= high_threshold and len(contradictory) <= 1:
        tier = "HIGH CONFIDENCE"
        final_dir = top_dir
        is_abstained = False
    else:
        tier = "MODERATE CONFIDENCE"
        final_dir = top_dir
        is_abstained = False

    return {
        "predicted_direction": final_dir,
        "raw_top_direction": top_dir,
        "confidence_score": round(confidence_score, 4),
        "confidence_tier": tier,
        "is_abstained": is_abstained,
        "supporting_evidence": supporting,
        "contradictory_evidence": contradictory,
    }
