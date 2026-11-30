"""Phase 1b: clean raw parquet snapshots and load them into DuckDB.

Cleaning steps
  1. Drop empty / duplicate reviews (by reviewId)
  2. Normalise text (whitespace, repeated chars like "sooooo")
  3. Script detection: english / hinglish-or-other / devanagari
  4. Swiggy keyword filter -> keep only Instamart-related reviews
  5. Feature columns: word_count, month, has_reply, reply_hours

Usage:  python -m src.clean_load
"""
import re

import duckdb
import pandas as pd

from src.utils import DB_PATH, PROCESSED_DIR, RAW_DIR, get_logger, load_config

log = get_logger("clean_load")
EXPORT_PARQUET = PROCESSED_DIR / "reviews.parquet"
EXPORT_SUMMARY = PROCESSED_DIR / "monthly_summary.csv"

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF☀-➿]")
HINGLISH_HINTS = {"hai", "nahi", "nhi", "bhai", "kya", "bahut", "bekar", "accha", "acha",
                  "paisa", "paise", "mera", "mujhe", "kar", "diya", "raha", "hota", "wapas"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS reviews (
    review_id      VARCHAR PRIMARY KEY,
    app            VARCHAR,
    user_hash      VARCHAR,
    rating         INTEGER,
    text           VARCHAR,
    text_clean     VARCHAR,
    script         VARCHAR,
    word_count     INTEGER,
    thumbs_up      INTEGER,
    app_version    VARCHAR,
    review_at      TIMESTAMP,
    review_month   DATE,
    has_reply      BOOLEAN,
    reply_hours    DOUBLE,
    scraped_at     TIMESTAMP
);
"""


def normalise(text: str) -> str:
    t = EMOJI.sub(" ", text.lower())
    t = re.sub(r"(.)\1{2,}", r"\1\1", t)          # "sooooo" -> "soo"
    t = re.sub(r"http\S+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def detect_script(text: str) -> str:
    if DEVANAGARI.search(text):
        return "devanagari"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "hinglish" if len(words & HINGLISH_HINTS) >= 2 else "english"


def clean(df: pd.DataFrame, conf: dict) -> pd.DataFrame:
    n0 = len(df)
    df = df.rename(columns={"reviewId": "review_id", "content": "text", "score": "rating",
                            "thumbsUpCount": "thumbs_up", "at": "review_at",
                            "appVersion": "app_version"})
    df = df.dropna(subset=["text"])
    df = df[df["text"].str.strip().str.len() > 2]
    df = df.sort_values("scraped_at").drop_duplicates("review_id", keep="last")

    # keyword filter for apps that mix several businesses (e.g. Swiggy)
    for key, app_cfg in conf["apps"].items():
        kws = app_cfg.get("keyword_filter")
        if kws:
            pattern = "|".join(re.escape(k) for k in kws)
            mask = (df["app"] == key) & ~df["text"].str.contains(pattern, case=False, regex=True)
            log.info(f"{key}: keyword filter drops {mask.sum()} non-relevant reviews")
            df = df[~mask]

    df["text_clean"] = df["text"].map(normalise)
    df["script"] = df["text"].map(detect_script)
    df["word_count"] = df["text_clean"].str.split().str.len()
    df["review_at"] = pd.to_datetime(df["review_at"])
    df["review_month"] = df["review_at"].dt.to_period("M").dt.to_timestamp()
    df["has_reply"] = df["replyContent"].notna() if "replyContent" in df else False
    if "repliedAt" in df:
        df["reply_hours"] = (pd.to_datetime(df["repliedAt"]) - df["review_at"]).dt.total_seconds() / 3600
    else:
        df["reply_hours"] = None

    log.info(f"cleaning: {n0} -> {len(df)} rows")
    cols = ["review_id", "app", "user_hash", "rating", "text", "text_clean", "script",
            "word_count", "thumbs_up", "app_version", "review_at", "review_month",
            "has_reply", "reply_hours", "scraped_at"]
    return df[cols]


def load(df: pd.DataFrame) -> None:
    con = duckdb.connect(str(DB_PATH))
    con.execute(SCHEMA)
    con.register("new_rows", df)
    con.execute("INSERT OR REPLACE INTO reviews SELECT * FROM new_rows")  # upsert
    con.execute("""
        CREATE OR REPLACE VIEW monthly_summary AS
        SELECT app, review_month,
               count(*)                          AS n_reviews,
               round(avg(rating), 2)             AS avg_rating,
               round(avg((rating <= 2)::INT) * 100, 1)  AS pct_negative,
               round(avg(has_reply::INT) * 100, 1)    AS pct_replied,
               round(median(reply_hours), 1)     AS median_reply_hours
        FROM reviews GROUP BY 1, 2 ORDER BY 1, 2
    """)
    total = con.execute("SELECT app, count(*) FROM reviews GROUP BY 1 ORDER BY 1").fetchall()
    log.info(f"database now holds: {dict(total)}")
    # Exports that get committed to git (the .duckdb file itself is git-ignored)
    con.execute(f"COPY reviews TO '{EXPORT_PARQUET}' (FORMAT parquet, COMPRESSION zstd)")
    con.execute(f"COPY (SELECT * FROM monthly_summary) TO '{EXPORT_SUMMARY}' (HEADER)")
    con.close()


def seed_db_from_export() -> None:
    """In CI the DB doesn't exist yet: rebuild it from the committed parquet."""
    if DB_PATH.exists() or not EXPORT_PARQUET.exists():
        return
    con = duckdb.connect(str(DB_PATH))
    con.execute(SCHEMA)
    con.execute(f"INSERT INTO reviews SELECT * FROM read_parquet('{EXPORT_PARQUET}')")
    log.info(f"seeded DB from {EXPORT_PARQUET.name}")
    con.close()


def main():
    seed_db_from_export()
    files = sorted(RAW_DIR.glob("*.parquet"))
    if not files:
        log.warning("No raw files found. Run `python -m src.scrape_reviews` first.")
        return
    raw = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    load(clean(raw, load_config()))


if __name__ == "__main__":
    main()
