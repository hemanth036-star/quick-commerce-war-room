"""Run Phase 1 end-to-end: seed DB -> scrape (incremental) -> clean -> load -> export.

Usage:  python -m src.pipeline [--max 2000]
"""
import sys

from src import clean_load, scrape_reviews

if __name__ == "__main__":
    clean_load.seed_db_from_export()   # so the scraper knows where it stopped last time
    scrape_reviews.main()
    sys.argv = sys.argv[:1]
    clean_load.main()
