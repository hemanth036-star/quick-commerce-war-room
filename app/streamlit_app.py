"""Quick-Commerce War Room: Streamlit dashboard.

Run locally:   streamlit run app/streamlit_app.py
Reads only the small files in data/processed/ (works on Streamlit Community Cloud).
"""
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).resolve().parents[1] / "data" / "processed"

# Fixed colour per app (validated categorical slots 1-3; colour follows the app, never its rank)
APP_COLORS = {"Blinkit": "#257de0", "Instamart": "#f47230", "Zepto": "#00b894"}
APP_NAMES = {"blinkit": "Blinkit", "instamart": "Instamart", "zepto": "Zepto"}
ASPECT_NAMES = {"delivery": "Delivery", "pricing": "Pricing & fees", "refund": "Refunds",
                "quality": "Product quality", "support": "Customer support", "app_ux": "App experience"}
ASPECT_ORDER = list(ASPECT_NAMES.values())
# Diverging red <-> grey <-> blue for net sentiment (-1 .. +1)
DIVERGING = [[0.0, "#b8292a"], [0.25, "#ec8a8a"], [0.5, "#efefef"], [0.75, "#84b9f3"], [1.0, "#1757ac"]]

st.set_page_config(page_title="Quick-Commerce War Room", page_icon="🛒", layout="wide")


# ---------- data ----------
@st.cache_data
def load():
    def tidy(df):
        if "app" in df:
            df["app"] = df["app"].map(APP_NAMES).fillna(df["app"])
        if "aspect" in df:
            df = df[df["aspect"] != "general"].copy()
            df["aspect"] = df["aspect"].map(ASPECT_NAMES).fillna(df["aspect"])
        return df

    kpis = tidy(pd.read_csv(DATA / "kpis.csv", parse_dates=["first_date", "last_date"]))
    summary = tidy(pd.read_csv(DATA / "aspect_summary.csv"))
    pain = tidy(pd.read_csv(DATA / "pain_share.csv"))
    weekly = tidy(pd.read_csv(DATA / "aspect_weekly.csv", parse_dates=["week"]))
    examples = tidy(pd.read_parquet(DATA / "examples.parquet"))
    return kpis, summary, pain, weekly, examples


try:
    kpis, summary, pain, weekly, examples = load()
except FileNotFoundError as e:
    st.error(f"Missing data file: {e.filename}. Run `python -m src.export_dashboard` first.")
    st.stop()

apps = sorted(kpis["app"])


# ---------- header ----------
st.title("🛒 Quick-Commerce War Room")
st.markdown(
    "**Blinkit vs Zepto vs Swiggy Instamart:** what customers praise and complain about, "
    "from Google Play reviews split into clauses and scored per business aspect "
    "with a multilingual XLM-RoBERTa sentiment model."
)
total = int(kpis["reviews"].sum())
period = f"{kpis['first_date'].min():%d %b %Y} – {kpis['last_date'].max():%d %b %Y}"
st.caption(f"{total:,} reviews analysed · {period} · new reviews are scraped weekly; "
           "sentiment analysis is re-run locally")

tab_overview, tab_trends, tab_evidence, tab_strategy, tab_method = st.tabs(
    ["📊 Overview", "📈 Trends", "🔎 Evidence", "🎯 Strategy", "⚙️ Method"])


# ---------- overview ----------
with tab_overview:
    cols = st.columns(len(apps))
    for col, app in zip(cols, apps):
        k = kpis.set_index("app").loc[app]
        top = pain[pain["app"] == app].sort_values("pct_of_app_complaints", ascending=False).iloc[0]
        with col.container(border=True):
            st.markdown(f"#### {app}")
            a, b = st.columns(2)
            a.metric("Avg rating", f"{k['avg_rating']:.2f} ★")
            b.metric("1–2★ reviews", f"{k['pct_1_2_star']:.0f}%")
            st.markdown(f"**Top complaint:** {top['aspect']} "
                        f"({top['pct_of_app_complaints']:.0f}% of complaints)")
            st.caption(f"{int(k['reviews']):,} reviews · company replied to {k['pct_replied']:.0f}%")

    left, right = st.columns([1.05, 1])

    with left:
        st.subheader("Net sentiment by aspect")
        st.caption("−1 = all negative, +1 = all positive. Red cells are where customers are unhappy.")
        hm = summary.pivot(index="aspect", columns="app", values="net_sentiment").reindex(ASPECT_ORDER)[apps]
        mentions = summary.pivot(index="aspect", columns="app", values="mentions").reindex(ASPECT_ORDER)[apps]
        fig = go.Figure(go.Heatmap(
            z=hm.values, x=hm.columns, y=hm.index, zmin=-1, zmax=1, colorscale=DIVERGING,
            text=hm.map(lambda v: "–" if pd.isna(v) else f"{v:+.2f}").values, texttemplate="%{text}",
            textfont={"size": 14}, customdata=mentions.values, xgap=2, ygap=2,
            hovertemplate="<b>%{x} · %{y}</b><br>Net sentiment %{z:+.2f}"
                          "<br>%{customdata:,} mentions<extra></extra>",
            colorbar={"title": "Net", "tickvals": [-1, 0, 1], "len": 0.8}))
        fig.update_layout(height=420, margin=dict(l=10, r=10, t=10, b=10),
                          yaxis={"autorange": "reversed"}, xaxis={"side": "top"})
        st.plotly_chart(fig, width="stretch")

    with right:
        st.subheader("What each app's complaints are about")
        st.caption("Share of each app's negative mentions, by aspect (each app sums to 100%).")
        p = pain.copy()
        p["aspect"] = pd.Categorical(p["aspect"], ASPECT_ORDER[::-1], ordered=True)
        fig = px.bar(p.sort_values("aspect"), x="pct_of_app_complaints", y="aspect", color="app",
                     barmode="group", orientation="h", color_discrete_map=APP_COLORS,
                     category_orders={"app": apps[::-1]},   # plotly stacks h-bars bottom-up
                     labels={"pct_of_app_complaints": "% of the app's complaints", "aspect": "", "app": "App"},
                     custom_data=["app", "negative_mentions"])
        fig.update_traces(marker_line_width=0,
                          hovertemplate="<b>%{customdata[0]} · %{y}</b><br>%{x:.1f}% of complaints"
                                        "<br>%{customdata[1]:,} negative mentions<extra></extra>")
        fig.update_layout(height=420, margin=dict(l=10, r=10, t=10, b=10), bargap=0.25, bargroupgap=0.08,
                          legend=dict(orientation="h", y=1.08, x=0, title=None, traceorder="reversed"),
                          xaxis=dict(ticksuffix="%", gridcolor="rgba(128,128,128,0.15)"))
        st.plotly_chart(fig, width="stretch")

    with st.expander("Table view"):
        st.dataframe(summary.pivot(index="aspect", columns="app",
                                   values=["net_sentiment", "pct_negative", "mentions"]).reindex(ASPECT_ORDER),
                     width="stretch")


# ---------- trends ----------
with tab_trends:
    c1, c2, c3 = st.columns([1.2, 1.5, 1])
    aspect = c1.selectbox("Aspect", ASPECT_ORDER, index=ASPECT_ORDER.index("Customer support"))
    sel_apps = c2.multiselect("Apps", apps, default=apps)
    metric = c3.radio("Metric", ["Net sentiment", "% negative"], horizontal=True)
    ycol = "net_sentiment" if metric == "Net sentiment" else "pct_negative"

    w = weekly[(weekly["aspect"] == aspect) & (weekly["app"].isin(sel_apps))]
    w = w[w["mentions"] >= 30]   # hide noisy weeks with too few mentions
    w = w[w["week"] < w["week"].max()] if len(w) else w   # drop the current, incomplete week

    fig = px.line(w, x="week", y=ycol, color="app", markers=True, color_discrete_map=APP_COLORS,
                  category_orders={"app": apps}, custom_data=["mentions"],
                  labels={"week": "", ycol: metric, "app": "App"})
    fig.update_traces(line_width=2, marker_size=8,
                      hovertemplate="<b>%{fullData.name}</b> · week of %{x|%d %b}<br>"
                                    + metric + ": %{y}<br>%{customdata[0]:,} mentions<extra></extra>")
    if ycol == "net_sentiment":
        fig.add_hline(y=0, line_width=1, line_color="rgba(128,128,128,0.6)")
    fig.update_layout(height=430, hovermode="x unified", margin=dict(l=10, r=10, t=30, b=10),
                      legend=dict(orientation="h", y=1.1, x=0, title=None),
                      yaxis=dict(gridcolor="rgba(128,128,128,0.15)",
                                 ticksuffix="%" if ycol == "pct_negative" else ""))
    st.subheader(f"{aspect}: weekly {metric.lower()}")
    st.plotly_chart(fig, width="stretch")
    st.caption("Weeks with fewer than 30 mentions for an app are hidden to avoid noise. "
               "The current, incomplete week is excluded.")


# ---------- evidence ----------
with tab_evidence:
    st.markdown("Real review clauses behind the numbers, ranked by how many users marked them helpful.")
    c1, c2, c3 = st.columns(3)
    e_app = c1.selectbox("App", apps, key="e_app")
    e_aspect = c2.selectbox("Aspect", ASPECT_ORDER, key="e_aspect")
    e_sent = c3.radio("Sentiment", ["negative", "positive", "neutral"], horizontal=True)
    ex = examples[(examples["app"] == e_app) & (examples["aspect"] == e_aspect)
                  & (examples["sentiment"] == e_sent)].head(15)
    if ex.empty:
        st.info("No examples for this combination.")
    for _, r in ex.iterrows():
        with st.container(border=True):
            st.markdown(f"> {r['clause']}")
            st.caption(f"{'★' * int(r['rating'])}{'☆' * (5 - int(r['rating']))} · "
                       f"{r['date']:%d %b %Y} · 👍 {int(r['thumbs_up'])}")
            if r["full_review"].strip() != r["clause"].strip():
                with st.expander("Full review"):
                    st.write(r["full_review"])


# ---------- strategy ----------
with tab_strategy:
    st.subheader("Auto-generated readout")
    st.caption("Computed from the data shown in the dashboard; updates whenever the analysis is re-run.")
    hm = summary.pivot(index="aspect", columns="app", values="net_sentiment")
    lines = []
    for app in apps:
        s = hm[app].dropna().sort_values()
        lines.append(f"- **{app}**: weakest on **{s.index[0]}** ({s.iloc[0]:+.2f}), "
                     f"strongest on **{s.index[-1]}** ({s.iloc[-1]:+.2f}).")
    industry = hm.mean(axis=1).dropna().sort_values()
    lines.append(f"- **Industry-wide pain points:** {industry.index[0]} ({industry.iloc[0]:+.2f}) and "
                 f"{industry.index[1]} ({industry.iloc[1]:+.2f}). Every player is weak here: "
                 "this is the gap a challenger can own.")
    leader = hm.mean().idxmax()
    lines.append(f"- **Best overall customer experience:** {leader} "
                 f"(average net sentiment {hm.mean().max():+.2f} across aspects).")
    st.markdown("\n".join(lines))

    memo = Path(__file__).with_name("insights.md")
    if memo.exists():
        st.divider()
        st.markdown(memo.read_text())


# ---------- method ----------
with tab_method:
    st.markdown("""
**Pipeline**
1. **Collect:** Google Play reviews scraped weekly (GitHub Actions), usernames hashed.
2. **Clean:** deduplicate, normalise, tag script (English / Hinglish / Devanagari), store in DuckDB.
3. **Split into clauses:** "*Delivery was fast **but** the refund never came*" becomes two clauses,
   so each aspect gets its own sentiment.
4. **Tag aspects:** English + Hinglish keyword lexicon (delivery, pricing, refunds, quality, support, app).
5. **Score sentiment:** `cardiffnlp/twitter-xlm-roberta-base-sentiment` (multilingual), per unique clause.
6. **Aggregate:** net sentiment = mean(P(positive) − P(negative)); complaint share = an aspect's
   share of an app's negative mentions.

**Caveats**
- Reviews over-represent unhappy users, so compare apps **relative** to each other, not absolute satisfaction.
- About 59% of clauses carry no specific aspect ("nice app"); aspect results use the rest.
- Keyword tagging is a transparent baseline; validation on a hand-labelled set is in progress.

Code: [github.com/hemanth036-star/quick-commerce-war-room](https://github.com/hemanth036-star/quick-commerce-war-room)
""")
