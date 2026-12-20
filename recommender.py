"""Purchase recommendation. Never based on sentiment alone: rating, positive %, negative % and volume all count."""
MIN_REVIEWS = 10


def recommend(avg_rating, pos_pct, neg_pct, n_reviews):
    """pos_pct / neg_pct are fractions (0-1). Returns label, bootstrap colour, score and explanation."""
    if not n_reviews:
        return {"label": "Buy with Caution", "level": "warning", "score": None,
                "reason": "There are no customer reviews yet, so no reliable recommendation can be made."}
    score = 0.4 * (avg_rating / 5) + 0.3 * pos_pct + 0.3 * (1 - neg_pct)
    facts = (f"Average rating {avg_rating:.1f}/5 from {n_reviews} reviews, "
             f"{pos_pct * 100:.0f}% positive and {neg_pct * 100:.0f}% negative.")
    if n_reviews < MIN_REVIEWS:
        label, level, why = "Buy with Caution", "warning", f"Only {n_reviews} reviews, which is too few to be confident."
    elif score >= 0.75 and neg_pct < 0.15 and avg_rating >= 4.0:
        label, level, why = "Recommended to Buy", "success", "Customers rate it highly and complaints are rare."
    elif score < 0.58 or neg_pct > 0.30 or avg_rating < 3.0:
        label, level, why = "Not Recommended", "danger", "Ratings are weak or a large share of customers are unhappy."
    else:
        label, level, why = "Buy with Caution", "warning", "Feedback is mixed, so check the negative reviews first."
    return {"label": label, "level": level, "score": round(score, 3), "reason": f"{why} {facts}"}
