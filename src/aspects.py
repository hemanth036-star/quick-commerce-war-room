"""Aspect detection: split a review into clauses and tag each clause with business aspects.

Why clauses?  "Delivery was fast but refund never came" is positive about DELIVERY
and negative about REFUND.  Scoring the whole review would blur the two.

Method: transparent keyword lexicon (English + common Hinglish).  This is the
baseline; Phase 3b compares it against a supervised model on a hand-labelled set.
"""
import re

ASPECTS: dict[str, list[str]] = {
    "delivery": [
        "deliver", "delivery", "delivered", "late", "delay", "delayed", "on time", "fast",
        "quick", "minutes", "mins", "min ", "rider", "delivery boy", "delivery partner",
        "eta", "slow", "jaldi", "der se", "time pe", "arrived", "never came", "not delivered",
    ],
    "pricing": [
        "price", "prices", "pricing", "cost", "costly", "expensive", "cheap", "overpriced",
        "fee", "fees", "handling", "surge", "platform fee", "delivery charge", "charges",
        "charged", "mrp", "discount", "offer", "offers", "coupon", "cashback", "mehenga",
        "mehnga", "sasta", "paisa", "paise", "small cart", "membership", "pass",
    ],
    "refund": [
        "refund", "refunded", "money back", "return", "returned", "replacement", "replace",
        "cancel", "cancelled", "canceled", "cancellation", "deducted", "debited",
        "paisa wapas", "paise wapas", "wapas",
    ],
    "quality": [
        "quality", "expired", "expiry", "rotten", "stale", "fresh", "freshness", "damaged",
        "broken", "spoiled", "spoilt", "leaked", "leaking", "wrong item", "missing item",
        "missing", "wrong product", "fake", "sada", "kharab", "old stock", "melted",
    ],
    "support": [
        "customer care", "customer service", "customer support", "support", "chat",
        "agent", "executive", "complaint", "complain", "resolve", "resolved", "unresolved",
        "helpline", "response", "no response", "bot", "escalate", "escalated", "escalation",
    ],
    "app_ux": [
        "app", "crash", "crashing", "bug", "glitch", "slow app", "loading", "login",
        "otp", "update", "ui", "interface", "payment failed", "checkout", "search",
        "address", "location", "notification", "ads", "hang",
    ],
}

# Clause boundaries: sentence punctuation + contrastive conjunctions (English + Hinglish)
_SPLIT = re.compile(r"[.!?\n;]+|\bbut\b|\bhowever\b|\bwhereas\b|\blekin\b|\bpar\b|\bbut then\b",
                    flags=re.IGNORECASE)

# One regex per aspect: whole words + common suffixes ("refund" -> refunds/refunded,
# but "fee" does NOT match "feedback" and "bot" does NOT match "bottle")
_PATTERNS = {
    a: re.compile(r"\b(" + "|".join(re.escape(k.strip()) for k in kws) + r")(s|es|ed|d|ing)?\b",
                  re.IGNORECASE)
    for a, kws in ASPECTS.items()
}


def split_clauses(text: str, min_words: int = 2) -> list[str]:
    parts = [p.strip(" ,-") for p in _SPLIT.split(text or "")]
    clauses = [p for p in parts if len(p.split()) >= min_words]
    return clauses or ([text.strip()] if text and text.strip() else [])


def detect_aspects(clause: str) -> list[str]:
    found = [a for a, pat in _PATTERNS.items() if pat.search(clause)]
    # "app" is very common in praise like "best app" -> only count app_ux if it's the only hit
    if "app_ux" in found and len(found) > 1:
        found.remove("app_ux")
    return found or ["general"]


def explode_review(review_id: str, text: str) -> list[dict]:
    """One row per (clause, aspect)."""
    rows = []
    for i, clause in enumerate(split_clauses(text)):
        for aspect in detect_aspects(clause):
            rows.append({"review_id": review_id, "clause_idx": i, "clause": clause, "aspect": aspect})
    return rows


if __name__ == "__main__":
    demo = "Delivery was super fast in 8 mins but refund for the expired milk never came. Customer care is useless"
    for r in explode_review("demo", demo):
        print(f"{r['aspect']:<10} | {r['clause']}")
