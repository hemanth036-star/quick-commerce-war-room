"""Look up Play Store package IDs.  Usage: python -m src.find_app_ids zepto"""
import sys
from google_play_scraper import search


def main(query: str) -> None:
    for r in search(query, lang="en", country="in", n_hits=5):
        app_id = r.get("appId")
        if not app_id:
            continue
        print(f"{app_id:<40} {str(r.get('title')):<35} score={r.get('score')}")


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]) or "quick commerce grocery")
