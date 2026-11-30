# 🛒 Quick-Commerce War Room
### Competitive intelligence on Blinkit vs Zepto vs Swiggy Instamart from customer reviews

> **Business question:** *Which quick-commerce app is winning customer satisfaction, why are customers unhappy, and where is the gap a competitor could exploit?*

<!-- After Phase 6, put the live dashboard link + a screenshot here -->
**🔗 Live dashboard:** https://quick-commerce-war-room.streamlit.app/  |  **📄 Strategy memo:** _coming soon_

---

## 💡 Key insights
_145,305 Google Play reviews (Sep–Nov 2026) → 198K clause-level aspect mentions, scored with multilingual XLM-RoBERTa._

| Aspect (net sentiment, −1 to +1) | Blinkit | Instamart | Zepto |
|---|---|---|---|
| App experience | **+0.38** | +0.22 | −0.13 |
| Delivery | **+0.08** | −0.01 | −0.21 |
| Pricing & fees | **−0.30** 🔻 | −0.07 | −0.18 |
| Product quality | −0.29 | −0.33 | **−0.50** 🔻 |
| Refunds | −0.53 | −0.59 | −0.60 |
| Customer support | −0.48 | −0.54 | **−0.65** 🔻 |

1. **Speed is no longer a differentiator.** Delivery is the most-discussed aspect for every app, yet its sentiment is near zero or negative: customers only mention it when it fails.
2. **The competition has moved to post-order trust.** Refunds and support are the most negative aspects for all three players.
3. **Blinkit leads on experience but is most exposed on price and fees** (most negative pricing sentiment, −0.30).
4. **Zepto trails on almost every aspect; support is a quarter (25%) of its complaints.** Fixing resolution speed is likely its highest-ROI move.
5. **Gap for a new entrant:** transparent pricing plus instant, no-questions refunds, which no incumbent does well today.

---

## 🎯 Problem
India's quick-commerce apps all promise ~10-minute delivery and compete for the same urban customers. Thousands of Play Store reviews arrive every week, but star ratings alone don't explain *why* customers are unhappy.

This project turns raw reviews into **aspect-level insight** (delivery, pricing, refunds, quality, support, app UX) and **business recommendations** for:
- **Incumbents:** what to fix first
- **Investors:** who is gaining or losing customer goodwill
- **New entrants:** which unmet need to position around

## 🏗️ Architecture
```
Google Play reviews ──► scraper (incremental, weekly via GitHub Actions)
                              │
                              ▼
                 clean ─► DuckDB (SQL) ─► processed parquet + monthly KPIs
                              │
                              ▼
          NLP: aspect-based sentiment + topic modeling     (Phase 3–4)
                              │
                              ▼
        Streamlit dashboard  +  strategy memo               (Phase 6, 8)
```

## 📁 Structure
```
config/apps.yaml              apps tracked + scrape settings
src/scrape_reviews.py         Play Store scraper (paginated, incremental, hashed usernames)
src/clean_load.py             cleaning, Hinglish/Devanagari detection, DuckDB upsert, exports
src/pipeline.py               scrape → clean → load in one command
src/find_app_ids.py           look up Play Store package IDs
src/make_sample.py            synthetic data for offline testing
src/aspects.py                clause splitting + aspect lexicon (English + Hinglish)
src/sentiment.py              XLM-RoBERTa / star-rating sentiment backends
src/analyze_aspects.py        Phase 3 runner → review_aspects table + summary views
src/export_dashboard.py       small files for the dashboard (weekly trends, evidence, KPIs)
app/streamlit_app.py          dashboard
app/insights.md               strategy memo shown in the dashboard
data/processed/               committed outputs (reviews.parquet, monthly_summary.csv)
.github/workflows/            weekly auto-refresh
```

## 🚀 Quickstart
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m src.find_app_ids zepto                     # verify package IDs in config/apps.yaml
python -m src.scrape_reviews --max 2000              # quick test run
python -m src.clean_load                             # clean + load into DuckDB
python -m src.pipeline                               # full run (uses max from config)

# Phase 3 – aspect-based sentiment (local)
pip install -r requirements-nlp.txt
python -m src.analyze_aspects --limit 2000           # quick test
python -m src.analyze_aspects                        # all reviews

# Dashboard
python -m src.export_dashboard
pip install -r app/requirements.txt
streamlit run app/streamlit_app.py
```
Query the data:
```python
import duckdb
con = duckdb.connect("data/warroom.duckdb")
con.sql("SELECT * FROM monthly_summary WHERE app = 'zepto'").df()
```

## 🧹 Data notes
| Item | Handling |
|---|---|
| Swiggy app mixes food + Instamart | Keyword filter keeps only grocery/Instamart reviews |
| Hinglish & Devanagari reviews | Tagged in `script` column for multilingual NLP later |
| Privacy | Usernames are SHA-256 hashed; no raw names stored |
| Duplicates across runs | Upsert on `review_id` |
| Selection bias | Unhappy users review more → compare apps **relative** to each other, not absolute satisfaction |

## 🗺️ Roadmap
- [x] **Phase 1–2:** Scraper, cleaning, DuckDB warehouse, weekly automation
- [x] **Phase 3:** Clause-level aspect tagging + multilingual XLM-RoBERTa sentiment (vs star-rating baseline)
- [ ] **Phase 3b:** Hand-labelled gold set → evaluate lexicon vs supervised model (F1)
- [ ] **Phase 4:** Topic discovery (BERTopic) for emerging complaints
- [x] **Phase 5–6:** KPIs + Streamlit dashboard: aspect heatmap, complaint mix, weekly trends, evidence explorer, auto-generated strategy readout
- [ ] **Phase 7:** Google Trends demand signal
- [ ] **Phase 8:** Strategy memo with recommendations for each player and a new entrant

## ⚖️ Disclaimer
Independent student project for educational and research purposes, not affiliated with any company named. Only publicly available reviews are analyzed, in aggregate.
