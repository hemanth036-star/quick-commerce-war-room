"""Phase 1a: scrape Google Play reviews for each app.

- Newest-first, paginated with continuation tokens
- Incremental: stops when it reaches reviews already in the database
- Usernames are hashed (privacy); raw snapshot saved as parquet

Usage:
    python -m src.scrape_reviews                 # all apps
    python -m src.scrape_reviews --apps zepto --max 2000
"""
import argparse
import hashlib
import time
from datetime import datetime, timezone

import duckdb
import pandas as pd
from google_play_scraper import Sort, reviews

from src.utils import DB_PATH, RAW_DIR, get_logger, load_config

log = get_logger("scraper")

KEEP_COLS = ["reviewId", "userName", "content", "score", "thumbsUpCount",
             "reviewCreatedVersion", "at", "replyContent", "repliedAt", "appVersion"]


def latest_review_date(app_key: str):
    """Most recent review already stored for this app (for incremental runs)."""
    if not DB_PATH.exists():
        return None
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        res = con.execute("SELECT max(review_at) FROM reviews WHERE app = ?", [app_key]).fetchone()
        return pd.Timestamp(res[0]) if res and res[0] else None
    except duckdb.CatalogException:
        return None
    finally:
        con.close()


def fetch_batch(package, cfg, token, retries=3):
    for attempt in range(retries):
        try:
            return reviews(package, lang=cfg["lang"], country=cfg["country"],
                           sort=Sort.NEWEST, count=cfg["batch_size"],
                           continuation_token=token)
        except Exception as e:  # network hiccups / rate limiting
            wait = 2 ** (attempt + 2)
            log.warning(f"{package}: {type(e).__name__} - retrying in {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"Failed to fetch reviews for {package}")


def scrape_app(app_key: str, app_cfg: dict, cfg: dict, max_reviews: int) -> pd.DataFrame:
    since = pd.Timestamp(cfg["since"])
    stop_at = latest_review_date(app_key)
    cutoff = max(since, stop_at) if stop_at is not None else since
    log.info(f"{app_key}: scraping newest reviews until {cutoff.date()} (max {max_reviews})")

    rows, token = [], None
    while len(rows) < max_reviews:
        batch, token = fetch_batch(app_cfg["package"], cfg, token)
        if not batch:
            break
        rows.extend(batch)
        oldest = pd.Timestamp(batch[-1]["at"])
        log.info(f"{app_key}: {len(rows):>6} reviews | oldest so far {oldest.date()}")
        if oldest <= cutoff or token is None:
            break
        time.sleep(cfg["sleep_seconds"])

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df = df[[c for c in KEEP_COLS if c in df.columns]]
    df = df[pd.to_datetime(df["at"]) > cutoff]
    # privacy: never keep raw usernames
    df["user_hash"] = df.pop("userName").fillna("").map(
        lambda u: hashlib.sha256(u.encode()).hexdigest()[:12])
    df.insert(0, "app", app_key)
    df["scraped_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
    return df


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--apps", nargs="*", help="subset of app keys from config")
    p.add_argument("--max", type=int, help="override max reviews per app")
    args = p.parse_args()

    conf = load_config()
    cfg = conf["scrape"]
    stamp = datetime.now().strftime("%Y%m%d_%H%M")

    for key, app_cfg in conf["apps"].items():
        if args.apps and key not in args.apps:
            continue
        df = scrape_app(key, app_cfg, cfg, args.max or cfg["max_reviews_per_app"])
        if df.empty:
            log.info(f"{key}: no new reviews")
            continue
        out = RAW_DIR / f"{key}_{stamp}.parquet"
        df.to_parquet(out, index=False)
        log.info(f"{key}: saved {len(df)} new reviews -> {out.name}")


if __name__ == "__main__":
    main()
