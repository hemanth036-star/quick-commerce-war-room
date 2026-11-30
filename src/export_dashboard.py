"""Export small, git-friendly files the dashboard reads (no DuckDB needed online).

Usage:  python -m src.export_dashboard      (run after src.analyze_aspects)

Writes to data/processed/:
    aspect_weekly.csv     app x week x aspect: mentions, % negative, net sentiment
    examples.parquet      evidence: most-upvoted clauses per app x aspect x sentiment
    kpis.csv              per-app headline numbers
"""
import duckdb

from src.utils import DB_PATH, PROCESSED_DIR, get_logger

log = get_logger("export")
EXAMPLES_PER_CELL = 40


def main():
    con = duckdb.connect(str(DB_PATH), read_only=True)

    con.execute(f"""
        COPY (
            SELECT a.app, date_trunc('week', r.review_at)::DATE AS week, a.aspect,
                   count(*) AS mentions,
                   round(avg((a.sentiment = 'negative')::INT) * 100, 1) AS pct_negative,
                   round(avg(a.sent_score), 3) AS net_sentiment
            FROM review_aspects a JOIN reviews r USING (review_id)
            GROUP BY ALL ORDER BY ALL
        ) TO '{PROCESSED_DIR / "aspect_weekly.csv"}' (HEADER)""")

    con.execute(f"""
        COPY (
            WITH dedup AS (              -- one row per distinct clause, keep the most-upvoted
                SELECT a.app, a.aspect, a.sentiment, a.clause, r.text AS full_review,
                       r.rating, r.thumbs_up, r.review_at::DATE AS date
                FROM review_aspects a JOIN reviews r USING (review_id)
                WHERE a.aspect <> 'general' AND length(a.clause) BETWEEN 25 AND 300
                QUALIFY row_number() OVER (PARTITION BY a.app, a.aspect, a.sentiment, lower(a.clause)
                                           ORDER BY r.thumbs_up DESC) = 1
            )
            SELECT * FROM dedup
            QUALIFY row_number() OVER (PARTITION BY app, aspect, sentiment
                                       ORDER BY thumbs_up DESC, length(clause) DESC) <= {EXAMPLES_PER_CELL}
        ) TO '{PROCESSED_DIR / "examples.parquet"}' (FORMAT parquet, COMPRESSION zstd)""")

    con.execute(f"""
        COPY (
            SELECT app, count(*) AS reviews, round(avg(rating), 2) AS avg_rating,
                   round(avg((rating <= 2)::INT) * 100, 1) AS pct_1_2_star,
                   round(avg(has_reply::INT) * 100, 1) AS pct_replied,
                   min(review_at)::DATE AS first_date, max(review_at)::DATE AS last_date
            FROM reviews GROUP BY app ORDER BY app
        ) TO '{PROCESSED_DIR / "kpis.csv"}' (HEADER)""")

    con.close()
    log.info("dashboard files written: aspect_weekly.csv, examples.parquet, kpis.csv")


if __name__ == "__main__":
    main()
