"""Streamlit dashboard over the Gold tables of the oncology trials pipeline.

Reads the five Gold CSVs in sample_data/gold, so it runs without the full AACT dataset.
Run locally:  streamlit run dashboard/app.py
"""
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

GOLD = Path(__file__).resolve().parent.parent / "sample_data" / "gold"
REPO_URL = "https://github.com/WJkwjk910/Oncology-Trials-Pipeline"
BLUE = "#257de0"
PHASE_ORDER = ["Early Phase 1", "Phase 1", "Phase 1/2", "Phase 2", "Phase 2/3",
               "Phase 3", "Phase 4", "Not applicable"]

st.set_page_config(page_title="Oncology Clinical Trials Explorer", layout="wide")


@st.cache_data
def load(name: str) -> pd.DataFrame:
    return pd.read_csv(GOLD / f"{name}.csv")


by_year = load("trials_by_cancer_year")
status = load("status_by_phase")
reasons = load("stop_reasons_by_phase")
metrics = load("phase_metrics")
endpoints = load("endpoints_by_cancer")

# ---------- Header and headline numbers (all computed from the Gold tables) ----------
st.title("Oncology Clinical Trials Explorer")
st.caption("Interventional cancer trials from ClinicalTrials.gov (AACT snapshot, Dec 7, 2026), "
           f"cleaned and summarized by a Scala + Spark pipeline. [Source code]({REPO_URL})")

total_trials = int(status["trials"].sum())
stopped = int((status["terminated"] + status["withdrawn"]).sum())
low_accrual_share = reasons.loc[reasons["reason"] == "Low accrual", "trials"].sum() / reasons["trials"].sum()
per_year = by_year.groupby("start_year")["trials"].sum()
growth = per_year.loc[per_year.index.max()] / per_year.loc[per_year.index.min()] - 1

k1, k2, k3, k4 = st.columns(4)
k1.metric("Cancer trials analyzed", f"{total_trials:,}")
k2.metric("Stopped early (terminated or withdrawn)", f"{stopped:,}")
k3.metric("Stopped for low enrollment", f"{low_accrual_share:.0%}")
k4.metric(f"Growth in trial starts, {per_year.index.min()}–{per_year.index.max()}", f"+{growth:.0%}")

st.divider()

# ---------- Trial starts by year ----------
st.subheader("Trial starts per year by cancer type")
ranked = (by_year[by_year["cancer_type"] != "Other"]
          .groupby("cancer_type")["trials"].sum().sort_values(ascending=False).index.tolist())
picked = st.multiselect("Cancer types to compare", ranked, default=ranked[:5])
if picked:
    line = (alt.Chart(by_year[by_year["cancer_type"].isin(picked)])
            .mark_line(point=True, strokeWidth=2)
            .encode(x=alt.X("start_year:O", title="Start year"),
                    y=alt.Y("trials:Q", title="Trials started"),
                    color=alt.Color("cancer_type:N", title="Cancer type", sort=picked,
                                    scale=alt.Scale(scheme="tableau10")),
                    tooltip=["cancer_type", "start_year", "trials"]))
    st.altair_chart(line, width="stretch")
else:
    st.info("Pick at least one cancer type.")

st.divider()

# ---------- Why trials stop, and how often, by phase ----------
st.subheader("Why trials stop early, and how often")
phases = [p for p in PHASE_ORDER if p in set(status["phase"])]
picked_phases = st.multiselect("Phases", phases, default=phases)

left, right = st.columns(2)
with left:
    sel = reasons[reasons["phase"].isin(picked_phases)].groupby("reason", as_index=False)["trials"].sum()
    if sel.empty:
        st.info("Pick at least one phase.")
    else:
        sel["share"] = sel["trials"] / sel["trials"].sum()
        bars = (alt.Chart(sel)
                .mark_bar(color=BLUE, cornerRadiusEnd=4)
                .encode(y=alt.Y("reason:N", sort="-x", title=None),
                        x=alt.X("trials:Q", title="Terminated or withdrawn trials"),
                        tooltip=["reason", "trials", alt.Tooltip("share:Q", format=".0%")]))
        labels = bars.mark_text(align="left", dx=4, color="#666666").encode(text=alt.Text("share:Q", format=".0%"))
        st.markdown("**Stop reasons** (free text sorted into categories by keyword rules)")
        st.altair_chart(bars + labels, width="stretch")

with right:
    rate = status[status["phase"].isin(picked_phases)]
    st.markdown("**Stop rate:** share of ended trials (completed, terminated or withdrawn) that stopped early")
    rate_chart = (alt.Chart(rate)
                  .mark_bar(color=BLUE, cornerRadiusEnd=4)
                  .encode(y=alt.Y("phase:N", sort=phases, title=None),
                          x=alt.X("stopped_pct:Q", title="Stopped early, % of ended trials"),
                          tooltip=["phase", "trials", "completed", "terminated", "withdrawn", "stopped_pct"]))
    rate_labels = rate_chart.mark_text(align="left", dx=4, color="#666666").encode(
        text=alt.Text("stopped_pct:Q", format=".1f"))
    st.altair_chart(rate_chart + rate_labels, width="stretch")

st.divider()

# ---------- A typical trial by phase ----------
st.subheader("What a typical trial looks like at each phase")
table = (metrics.set_index("phase").reindex([p for p in PHASE_ORDER if p in set(metrics["phase"])])
         .rename(columns={"trials": "Trials", "median_enrollment": "Median enrollment (patients)",
                          "median_duration_months": "Median duration (months)",
                          "median_sites": "Median sites", "avg_sites": "Average sites"}))
st.dataframe(table, width="stretch")
st.caption("Median sites is 1 for most phases because many trials run at a single hospital; "
           "the average shows how far large multi-site trials pull it up.")

st.divider()

# ---------- Endpoints by cancer type ----------
st.subheader("Most common primary endpoints")
cancers = [c for c in ranked if c in set(endpoints["cancer_type"])]
cancer = st.selectbox("Cancer type", cancers, index=0)
top = (endpoints[(endpoints["cancer_type"] == cancer) & (endpoints["endpoint_type"] != "Other")]
       .sort_values("pct_of_trials", ascending=False).head(8))
ep_chart = (alt.Chart(top)
            .mark_bar(color=BLUE, cornerRadiusEnd=4)
            .encode(y=alt.Y("endpoint_type:N", sort="-x", title=None),
                    x=alt.X("pct_of_trials:Q", title=f"% of {cancer.lower()} trials with this primary endpoint"),
                    tooltip=["endpoint_type", "trials", "pct_of_trials"]))
ep_labels = ep_chart.mark_text(align="left", dx=4, color="#666666").encode(text=alt.Text("pct_of_trials:Q", format=".1f"))
st.altair_chart(ep_chart + ep_labels, width="stretch")

st.caption("Data: ClinicalTrials.gov via AACT (Clinical Trials Transformation Initiative). "
           "Registry data is self-reported by sponsors. Built by Won Jun Kang.")
