"""Generate a small synthetic raw file so the pipeline can be tested offline.

Usage:  python -m src.make_sample      (then: python -m src.clean_load)
Delete data/raw/sample_*.parquet before using real data.
"""
import random
from datetime import datetime, timedelta

import pandas as pd

from src.utils import RAW_DIR

TEMPLATES = [
    (5, "Super fast delivery, got my order in 9 minutes!"),
    (1, "Milk was expired and refund still not received after 5 days"),
    (2, "Prices are higher than local store plus handling fee. Too costly"),
    (1, "Bhai refund nahi aaya abhi tak, bahut bekar service hai"),
    (4, "Good app but customer support takes too long to reply"),
    (5, "Instamart groceries delivered fresh, vegetables were good"),
    (1, "Food order was cold and late"),          # dropped by Swiggy keyword filter
    (3, "App keeps crashing on checkout 😡😡"),
    (2, "Wrong item delivered, support closed my chat without resolving"),
    (5, "सबसे तेज़ डिलीवरी, बहुत अच्छा"),
]


def main(n_per_app: int = 300) -> None:
    rows = []
    start = datetime(2025, 1, 1)
    for app in ["blinkit", "zepto", "instamart"]:
        for i in range(n_per_app):
            rating, text = random.choice(TEMPLATES)
            at = start + timedelta(days=random.randint(0, 600), minutes=random.randint(0, 1440))
            replied = random.random() < 0.4
            rows.append({
                "app": app, "reviewId": f"{app}-{i}", "content": text, "score": rating,
                "thumbsUpCount": random.randint(0, 50), "reviewCreatedVersion": "15.1",
                "at": at, "replyContent": "Sorry for the trouble" if replied else None,
                "repliedAt": at + timedelta(hours=random.randint(1, 72)) if replied else None,
                "appVersion": "15.1", "user_hash": f"u{random.randint(0, 9999)}",
                "scraped_at": datetime.now(),
            })
    out = RAW_DIR / "sample_synthetic.parquet"
    pd.DataFrame(rows).to_parquet(out, index=False)
    print(f"wrote {len(rows)} synthetic reviews -> {out}")


if __name__ == "__main__":
    main()
