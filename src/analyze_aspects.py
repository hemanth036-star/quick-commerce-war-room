"""Phase 3: aspect-based sentiment for every review -> DuckDB + exports.

Usage:
    python -m src.analyze_aspects --limit 2000          # quick test on 2k reviews
    python -m src.analyze_aspects                       # all reviews (xlmr model)
    python -m src.analyze_aspects --backend stars       # fast baseline, no model

Outputs
    table  review_aspects   one row per (review, clause, aspect) with sentiment
    view   aspect_summary   per app x aspect: mentions, % negative, net sentiment
    view   aspect_monthly   same, per month (for trend charts)
    view   pain_share       share of each app's negative mentions by aspect
    data/processed/aspect_summary.csv, aspect_monthly.csv, pain_share.csv
"""
import argparse
import time

import duckdb
import pandas as pd

from src.aspects import explode_review
from src.sentiment import XLMRSentiment, stars_sentiment
from src.utils import DB_PATH, PROCESSED_DIR, get_logger

log = get_logger("aspects")

VIEWS = {
    "aspect_summary": """
        SELECT app, aspect,
               count(*)                                              AS mentions,
               round(avg((sentiment = 'negative')::INT) * 100, 1)    AS pct_negative,
               round(avg((sentiment = 'positive')::INT) * 100, 1)    AS pct_positive,
               round(avg(sent_score), 3)                             AS net_sentiment
        FROM review_aspects GROUP BY 1, 2 ORDER BY 1, mentions DESC""",
    "aspect_monthly": """
        SELECT app, review_month, aspect, count(*) AS mentions,
               round(avg((sentiment = 'negative')::INT) * 100, 1) AS pct_negative,
               round(avg(sent_score), 3) AS net_sentiment
        FROM review_aspects GROUP BY 1, 2, 3 ORDER BY 1, 2, 3""",
    "pain_share": """
        SELECT app, aspect, count(*) AS negative_mentions,
               round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY app), 1) AS pct_of_app_complaints
        FROM review_aspects
        WHERE sentiment = 'negative' AND aspect <> 'general'
        GROUP BY 1, 2 ORDER BY 1, negative_mentions DESC""",
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--backend", choices=["xlmr", "stars"], default="xlmr")
    p.add_argument("--limit", type=int, help="random sample of N reviews (for testing)")
    p.add_argument("--batch-size", type=int, default=64)
    args = p.parse_args()

    con = duckdb.connect(str(DB_PATH))
    q = "SELECT review_id, app, review_month, rating, text FROM reviews"
    if args.limit:
        q += f" USING SAMPLE {args.limit} ROWS (reservoir, 42)"
    reviews = con.execute(q).df()
    log.info(f"{len(reviews):,} reviews loaded")

    # 1. split into clauses + tag aspects
    t0 = time.time()
    rows = [r for rid, txt in zip(reviews.review_id, reviews.text) for r in explode_review(rid, txt)]
    df = pd.DataFrame(rows).merge(reviews.drop(columns="text"), on="review_id")
    log.info(f"{len(df):,} clause-aspect rows in {time.time() - t0:.1f}s | "
             f"aspect counts: {df.aspect.value_counts().to_dict()}")

    # 2. sentiment, computed once per unique clause (many duplicates like "nice app")
    if args.backend == "stars":
        df = pd.concat([df.reset_index(drop=True), stars_sentiment(df.rating).reset_index(drop=True)], axis=1)
    else:
        uniq = df["clause"].drop_duplicates().tolist()
        log.info(f"running model on {len(uniq):,} unique clauses")
        t0 = time.time()
        preds = XLMRSentiment(args.batch_size).predict(uniq)
        preds["clause"] = uniq
        df = df.merge(preds, on="clause", how="left")
        log.info(f"model done in {(time.time() - t0) / 60:.1f} min")
    df["backend"] = args.backend

    # 3. store + views + exports
    con.register("new_rows", df)
    con.execute("CREATE OR REPLACE TABLE review_aspects AS SELECT * FROM new_rows")
    for name, sql in VIEWS.items():
        con.execute(f"CREATE OR REPLACE VIEW {name} AS {sql}")
        con.execute(f"COPY (SELECT * FROM {name}) TO '{PROCESSED_DIR / (name + '.csv')}' (HEADER)")

    print("\n=== % of each app's complaints, by aspect ===")
    print(con.sql("""PIVOT pain_share ON app USING first(pct_of_app_complaints)
                     GROUP BY aspect ORDER BY aspect"""))
    print("\n=== net sentiment by aspect (-1 bad .. +1 good) ===")
    print(con.sql("""PIVOT (SELECT * FROM aspect_summary WHERE aspect <> 'general')
                     ON app USING first(net_sentiment) GROUP BY aspect ORDER BY aspect"""))
    con.close()


if __name__ == "__main__":
    main()
