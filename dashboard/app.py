"""Oncology Trials Explorer: a Streamlit app over the oncology clinical trials pipeline.

Pages (sidebar):
  Overview       KPIs and charts for the trials that match the sidebar filters
  Trial browser  every matching trial, with links to ClinicalTrials.gov
  How it works   the pipeline: architecture, data funnel, stages, examples, quality checks

Data comes from sample_data/ (Gold tables, a trial-level table and pipeline check results), so the app
runs without the full AACT dataset.  Run locally:  streamlit run dashboard/app.py
"""
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DATA = Path(__file__).resolve().parent.parent / "sample_data"
GOLD, PIPE = DATA / "gold", DATA / "pipeline"
REPO_URL = "https://github.com/WJkwjk910/Oncology-Trials-Pipeline"
SRC = f"{REPO_URL}/blob/main/core/src/main/scala/org/cscie88c/oncology"
NAVY, BLUE, LIGHT_BLUE, GREY = "#0C447C", "#185FA5", "#9CC3EC", "#5E6B78"
SERIES = ["#185FA5", "#1D9E75", "#D85A30", "#7F77DD", "#BA7517", "#D4537E", "#5E5E5E", "#378ADD", "#639922", "#993C1D"]
PHASE_ORDER = ["Early Phase 1", "Phase 1", "Phase 1/2", "Phase 2", "Phase 2/3", "Phase 3", "Phase 4", "Not applicable"]
ENDED, STOPPED = {"Completed", "Terminated", "Withdrawn"}, {"Terminated", "Withdrawn"}

st.set_page_config(page_title="Oncology Trials Explorer", page_icon=":material/biotech:", layout="wide")

# Small amount of CSS for the parts the theme can't reach: KPI cards, white chart cards, brand block.
st.markdown("""
<style>
.block-container {padding-top: 2rem; max-width: 1250px;}
.kpi {background: #fff; border: 1px solid #DCE3EB; border-radius: 10px; padding: 14px 16px; height: 100%;}
.kpi .label {font-size: 0.8rem; color: #5E6B78;}
.kpi .value {font-size: 1.55rem; font-weight: 600; color: #042C53; line-height: 1.3;}
.kpi .note {font-size: 0.78rem; color: #5E6B78;}
.kpi.accent {background: #E6F1FB; border-color: #9CC3EC;}
.kpi.accent .label, .kpi.accent .note {color: #185FA5;}
.kpi.accent .value {color: #0C447C;}
div[data-testid="stVerticalBlockBorderWrapper"] {background: #fff;}
.brand {font-size: 1.4rem; font-weight: 600; color: #fff; line-height: 1.25;}
.tagline {font-size: 0.85rem; color: #9CC3EC; margin: 4px 0 12px;}
section[data-testid="stSidebar"] a {color: #9CC3EC !important;}
.subtle {color: #5E6B78; font-size: 0.9rem;}
[data-testid="stHeaderActionElements"] {display: none;}
.intro {background: #fff; border: 1px solid #DCE3EB; border-radius: 10px; padding: 14px 18px; margin-bottom: 14px; font-size: 0.95rem; line-height: 1.6; color: #1B2430;}
.intro b {color: #0C447C;}
.finding {font-size: 1.25rem; font-weight: 600; color: #042C53; margin: 6px 0 2px;}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ data
@st.cache_data
def load_csv(folder: Path, name: str) -> pd.DataFrame:
    return pd.read_csv(folder / f"{name}.csv")


@st.cache_data
def load_trials() -> pd.DataFrame:
    df = pd.read_parquet(DATA / "trials" / "oncology_trials.parquet")
    for c in ["start_year", "enrollment", "duration_months"]:
        df[c] = df[c].astype("Int64")
    df["link"] = "https://clinicaltrials.gov/study/" + df["nct_id"]
    df[["stop_category", "why_stopped"]] = df[["stop_category", "why_stopped"]].fillna("")
    # newest registrations first (NCT IDs are assigned in registration order)
    return df.sort_values("nct_id", ascending=False)


trials = load_trials()
endpoints = load_csv(GOLD, "endpoints_by_cancer")
bronze_dq, silver_dq = load_csv(PIPE, "bronze_dq_summary"), load_csv(PIPE, "silver_dq_summary")
row_counts = load_csv(PIPE, "silver_row_counts").set_index("step")["rows"]
CANCERS = (trials.loc[trials["cancer_type"] != "Other", "cancer_type"].value_counts().index.tolist() + ["Other"])
PHASES = [p for p in PHASE_ORDER if p in set(trials["phase"])]


def trial_table(df: pd.DataFrame, height: int = 420):
    """The trial list used on several pages: IDs link to ClinicalTrials.gov."""
    st.dataframe(
        df[["link", "brief_title", "cancer_type", "phase", "overall_status", "start_year", "enrollment",
            "site_count", "stop_category", "why_stopped"]],
        hide_index=True, width="stretch", height=height,
        column_config={
            "link": st.column_config.LinkColumn("Trial", display_text=r"https://clinicaltrials\.gov/study/(.*)"),
            "brief_title": st.column_config.TextColumn("Title", width="large"),
            "cancer_type": "Cancer type", "phase": "Phase", "overall_status": "Status",
            "start_year": st.column_config.NumberColumn("Start year", format="%d"),
            "enrollment": st.column_config.NumberColumn("Enrollment", format="%d"),
            "site_count": st.column_config.NumberColumn("Sites", format="%d"),
            "stop_category": "Stop reason",
            "why_stopped": st.column_config.TextColumn("Stop reason (as written)", width="large"),
        },
    )


def kpi(col, label: str, value: str, note: str = "", accent: bool = False):
    col.markdown(f'<div class="kpi{" accent" if accent else ""}"><div class="label">{label}</div>'
                 f'<div class="value">{value}</div><div class="note">{note}</div></div>', unsafe_allow_html=True)


def hbar(df, y, x, x_title, fmt, sort="-x", highlight_first=False, tooltip=None, height=None, x_format=None):
    base = alt.Chart(df, height=height) if height else alt.Chart(df)
    color = (alt.condition(alt.datum.rank == 1, alt.value(BLUE), alt.value(LIGHT_BLUE))
             if highlight_first else alt.value(BLUE))
    bars = base.mark_bar(cornerRadiusEnd=4).encode(
        y=alt.Y(f"{y}:N", sort=sort, title=None, axis=alt.Axis(labelLimit=260)),
        x=alt.X(f"{x}:Q", title=x_title, axis=alt.Axis(grid=True, gridColor="#EDF1F5", **({"format": x_format} if x_format else {}))),
        color=color, tooltip=tooltip or [y, x])
    return bars, bars.mark_text(align="left", dx=4, color=GREY).encode(text=alt.Text(f"{x}:Q", format=fmt))


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown('<div class="brand">Oncology Trials Explorer</div>'
                '<div class="tagline">Cancer trial intelligence from ClinicalTrials.gov</div>', unsafe_allow_html=True)
    page = st.radio("Page", ["Overview", "Trial browser", "How it works"], label_visibility="collapsed")
    st.divider()
    st.markdown("**Filters**")
    f_cancer = st.multiselect("Cancer type", CANCERS, placeholder="All cancer types")
    f_phase = st.multiselect("Phase", PHASES, placeholder="All phases")
    st.divider()
    st.caption(f"Data: ClinicalTrials.gov via AACT, snapshot Dec 7, 2026.  \n"
               f"Built by Won Jun Kang · [Source code]({REPO_URL})")

scope = trials
if f_cancer:
    scope = scope[scope["cancer_type"].isin(f_cancer)]
if f_phase:
    scope = scope[scope["phase"].isin(f_phase)]
scope_name = (", ".join(f_cancer) if 0 < len(f_cancer) <= 2 else "selected") if f_cancer else "cancer"


# ------------------------------------------------------------------ Overview
def overview():
    ended = scope["overall_status"].isin(ENDED).sum()
    stopped = scope[scope["overall_status"].isin(STOPPED)]
    reasons = stopped["stop_category"].value_counts().rename_axis("reason").reset_index(name="trials")
    reasons["share"] = reasons["trials"] / max(len(stopped), 1)
    reasons["rank"] = range(1, len(reasons) + 1)
    top = reasons.iloc[0] if len(reasons) else None

    st.title("Oncology Trials Explorer", anchor=False)
    st.markdown(
        '<div class="intro"><b>The problem:</b> ClinicalTrials.gov registers every U.S. clinical trial, but the raw '
        'data is messy: inconsistent phase labels, free-text reasons for stopping, and eligibility rules written '
        'as paragraphs.<br><b>What I built:</b> a batch pipeline in Scala and Apache Spark that cleans the full '
        'registry (614,850 trials, 15.9M rows) into analysis-ready data on 80,652 interventional cancer trials.'
        '<br><b>What you can explore:</b> the findings on this page, every trial behind them in the '
        '<i>Trial browser</i>, and how the pipeline works step by step in <i>How it works</i>. '
        'Use the sidebar filters to focus on a cancer type or phase.</div>', unsafe_allow_html=True)
    if top is not None:
        st.markdown(f'<div class="finding">{top["reason"]} is the top reason {scope_name} trials stop early</div>',
                    unsafe_allow_html=True)
    filt = " · ".join(filter(None, [", ".join(f_cancer) or "All cancer types", ", ".join(f_phase) or "all phases"]))
    st.markdown(f'<p class="subtle">{len(scope):,} interventional trials · {filt}</p>', unsafe_allow_html=True)

    per_year = scope.groupby("start_year").size()
    y0, y1 = per_year.get(2016, 0), per_year.get(2025, 0)
    c1, c2, c3, c4 = st.columns(4)
    kpi(c1, "Trials analyzed", f"{len(scope):,}", "interventional cancer trials")
    kpi(c2, "Stopped early", f"{len(stopped):,}",
        f"{len(stopped) / ended:.0%} of ended trials" if ended else "no ended trials")
    kpi(c3, "Top stop reason", top["reason"] if top is not None else "n/a",
        f"{top['share']:.0%} of early stops" if top is not None else "", accent=True)
    kpi(c4, "New trials, 2016 to 2025", f"{y1 / y0 - 1:+.0%}" if y0 else "n/a", f"{y0:,} to {y1:,} trial starts")
    st.write("")

    left, right = st.columns([3, 2])
    with left.container(border=True):
        st.markdown("**Why trials stop early**  \n<span class='subtle'>Share of terminated or withdrawn trials. "
                    "Click a bar to list those trials.</span>", unsafe_allow_html=True)
        if reasons.empty:
            st.info("No stopped trials match these filters.")
            picked = []
        else:
            pick = alt.selection_point(fields=["reason"], name="pick")
            bars, labels = hbar(reasons, "reason", "share", None, ".0%", highlight_first=True, x_format=".0%",
                                tooltip=["reason", "trials", alt.Tooltip("share:Q", format=".0%")])
            bars = bars.add_params(pick).encode(opacity=alt.condition(pick, alt.value(1), alt.value(0.45)))
            event = st.altair_chart(bars + labels, on_select="rerun", key="reasons", width="stretch")
            picked = [p["reason"] for p in event.selection.get("pick", [])] if event else []
    with right.container(border=True):
        st.markdown("**Stop rate by phase**  \n<span class='subtle'>Terminated or withdrawn, "
                    "% of ended trials</span>", unsafe_allow_html=True)
        by_phase = (scope[scope["overall_status"].isin(ENDED)]
                    .assign(stopped=lambda d: d["overall_status"].isin(STOPPED))
                    .groupby("phase")["stopped"].agg(["mean", "size"]).reset_index())
        if by_phase.empty:
            st.info("No ended trials match these filters.")
        else:
            b, l = hbar(by_phase, "phase", "mean", None, ".0%", sort=PHASES, x_format=".0%",
                        tooltip=["phase", alt.Tooltip("size:Q", title="ended trials"),
                                 alt.Tooltip("mean:Q", title="stopped early", format=".0%")])
            st.altair_chart(b + l, width="stretch")

    if picked:
        sel = stopped[stopped["stop_category"].isin(picked)]
        with st.container(border=True):
            st.markdown(f"**{len(sel):,} trials stopped for: {', '.join(picked)}**  \n"
                        "<span class='subtle'>Click a trial ID to open it on ClinicalTrials.gov. "
                        "Click the bar again to clear.</span>", unsafe_allow_html=True)
            trial_table(sel, height=320)

    left, right = st.columns([3, 2])
    with left.container(border=True):
        st.markdown("**Trial starts per year**", unsafe_allow_html=True)
        shown = f_cancer or [c for c in CANCERS if c != "Other"][:5]
        yearly = (scope[scope["cancer_type"].isin(shown) & scope["start_year"].between(2016, 2025)]
                  .groupby(["cancer_type", "start_year"]).size().reset_index(name="trials"))
        st.markdown(f"<span class='subtle'>{'Selected' if f_cancer else 'Five largest'} cancer types, "
                    "2016 to 2025</span>", unsafe_allow_html=True)
        if yearly.empty:
            st.info("No trial starts match these filters.")
        else:
            yearly["start_year"] = yearly["start_year"].astype(int)
            line = alt.Chart(yearly).mark_line(point=True, strokeWidth=2).encode(
                x=alt.X("start_year:O", title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("trials:Q", title="Trials started", axis=alt.Axis(gridColor="#EDF1F5")),
                color=alt.Color("cancer_type:N", title=None, sort=shown,
                                scale=alt.Scale(domain=shown, range=SERIES[:len(shown)]),
                                legend=alt.Legend(orient="bottom", columns=5)),
                tooltip=["cancer_type", "start_year", "trials"])
            st.altair_chart(line, width="stretch")
    with right.container(border=True):
        st.markdown("**A typical trial by phase**  \n<span class='subtle'>Medians across matching trials</span>",
                    unsafe_allow_html=True)
        typical = (scope.groupby("phase").agg(patients=("enrollment", "median"),
                                              months=("duration_months", "median"),
                                              sites=("site_count", "mean"))
                   .reindex([p for p in PHASES if p in set(scope["phase"])]).rename_axis("Phase").reset_index())
        st.dataframe(typical, width="stretch", hide_index=True, column_config={
            "patients": st.column_config.NumberColumn("Patients", format="%d"),
            "months": st.column_config.NumberColumn("Months", format="%d"),
            "sites": st.column_config.NumberColumn("Avg. sites", format="%.1f")})

    with st.container(border=True):
        st.markdown("**Most common primary endpoints**", unsafe_allow_html=True)
        options = [c for c in (f_cancer or CANCERS) if c in set(endpoints["cancer_type"])]
        if options:
            cancer = st.selectbox("Cancer type", options, index=0, label_visibility="collapsed")
            ep = (endpoints[(endpoints["cancer_type"] == cancer) & (endpoints["endpoint_type"] != "Other")]
                  .sort_values("pct_of_trials", ascending=False).head(6))
            b, l = hbar(ep, "endpoint_type", "pct_of_trials", f"% of {cancer.lower()} trials", ".0f",
                        tooltip=["endpoint_type", "trials", "pct_of_trials"])
            st.altair_chart(b + l, width="stretch")


# ------------------------------------------------------------------ Trial browser
def browser():
    st.title("Trial browser", anchor=False)
    st.markdown('<p class="subtle">Every trial behind the numbers. The sidebar filters apply here too; '
                'click a trial ID to open its full record on ClinicalTrials.gov.</p>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns([2, 2, 2, 3])
    f_status = c1.multiselect("Status", sorted(trials["overall_status"].unique()), placeholder="All statuses")
    f_reason = c2.multiselect("Stop reason", sorted(r for r in trials["stop_category"].unique() if r),
                              placeholder="Any")
    years = trials["start_year"].dropna()
    f_years = c3.slider("Start year", int(years.min()), int(years.max()), (int(years.min()), int(years.max())))
    f_text = c4.text_input("Title contains", placeholder="immunotherapy")

    df = scope
    if f_status:
        df = df[df["overall_status"].isin(f_status)]
    if f_reason:
        df = df[df["stop_category"].isin(f_reason)]
    full_range = f_years == (int(years.min()), int(years.max()))
    if not full_range:
        df = df[df["start_year"].between(*f_years).fillna(False)]
    if f_text.strip():
        df = df[df["brief_title"].str.contains(f_text.strip(), case=False, regex=False, na=False)]

    ended = df["overall_status"].isin(ENDED).sum()
    stopped_n = df["overall_status"].isin(STOPPED).sum()
    k1, k2, k3 = st.columns(3)
    kpi(k1, "Matching trials", f"{len(df):,}")
    kpi(k2, "Median enrollment", "n/a" if df["enrollment"].dropna().empty else f"{int(df['enrollment'].median()):,}",
        "patients, as registered")
    kpi(k3, "Stopped early", "n/a" if not ended else f"{stopped_n / ended:.0%}", "of ended trials")
    st.write("")
    trial_table(df, height=560)
    st.download_button("Download as CSV", df.drop(columns=["link"]).to_csv(index=False),
                       file_name="oncology_trials.csv", mime="text/csv", icon=":material/download:")


# ------------------------------------------------------------------ How it works
def how_it_works():
    st.title("How it works", anchor=False)
    st.markdown('<p class="subtle">A batch pipeline in Scala and Apache Spark turns the raw registry into the '
                'data behind this app. Every number here comes from the pipeline\'s own output.</p>',
                unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown("**Architecture**")
        st.graphviz_chart("""
        digraph {
          rankdir=LR; bgcolor="transparent";
          node [shape=box, style="rounded,filled", fillcolor="#E6F1FB", color="#185FA5", fontname="Helvetica", fontsize=11, fontcolor="#0C447C"];
          edge [color="#5E6B78"];
          raw    [label="AACT registry\\n8 tables, 15.9M rows"];
          bronze [label="Bronze\\ntyped Parquet\\n33 quality checks"];
          silver [label="Silver\\n80,652 cancer trials\\ncleaned and labeled"];
          gold   [label="Gold\\n5 analytics tables\\nreconciliation checks"];
          out    [label="This app", fillcolor="#0C447C", fontcolor="#FFFFFF", color="#0C447C"];
          raw -> bronze -> silver -> gold -> out;
        }""", width="stretch")
        st.markdown("<span class='subtle'>Each layer reads only the layer before it, so any stage can be re-run "
                    "and checked on its own. Jobs run with spark-submit on a Spark 4.0 cluster in Docker. "
                    "Business rules are plain Scala functions in a separate module, unit tested without Spark.  \n"
                    "Scala 2.13 · Apache Spark 4.0 · Parquet · Docker · ScalaTest · Python (pandas, Altair, "
                    "Streamlit)</span>", unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown("**From 614,850 registered trials to 80,652**")
        funnel = pd.DataFrame({
            "order": [1, 2, 3, 4, 5],
            "step": ["All registered trials", "Filed under the MeSH Neoplasms branch", "Name an actual cancer",
                     "Interventional", "Have eligibility criteria"],
            "trials": [int(bronze_dq.loc[bronze_dq["table"] == "studies", "totalRows"].iloc[0]),
                       int(row_counts["trials filed under MeSH Neoplasms"]), int(row_counts["cancer trials"]),
                       int(row_counts["interventional cancer trials"]),
                       int(row_counts["with eligibility criteria (oncology_trials)"])]})
        b, l = hbar(funnel, "step", "trials", None, ",d", sort=alt.SortField("order"), height=200)
        st.altair_chart(b + l, width="stretch")
        st.markdown(
            "- **Neoplasms branch:** trials tagged with terms from the tumor branch of MeSH, the National Library "
            "of Medicine's vocabulary.\n"
            f"- **Name an actual cancer:** that branch also holds cysts, benign growths and paraneoplastic "
            f"conditions; a second rule dropped "
            f"{int(row_counts['dropped: no cancer term (cysts, benign, paraneoplastic)']):,} trials without a "
            "cancer term.\n"
            "- **Interventional:** observational studies are dropped, keeping trials that assign an intervention.\n"
            f"- **Eligibility criteria:** {int(row_counts['dropped: no criteria'])} trials had none.")

    st.markdown("#### What each stage does")
    b, s, g = st.columns(3)
    with b.container(border=True):
        st.markdown("**Bronze: load and check**")
        st.markdown("- Reads 8 raw AACT tables\n- Casts columns to types and writes Parquet\n"
                    "- 33 checks: empty tables, missing or duplicate trial IDs, unparseable values\n"
                    "- A critical failure stops the pipeline")
    with s.container(border=True):
        st.markdown("**Silver: clean and label**")
        st.markdown("- Keeps interventional cancer trials\n- Labels 27 cancer types plus Other\n"
                    "- Standardizes phases and dates\n"
                    f"- Splits criteria into {int(row_counts['criteria lines']):,} lines\n"
                    f"- Tags {int(row_counts['primary endpoints']):,} primary endpoints")
    with g.container(border=True):
        st.markdown("**Gold: summarize**")
        st.markdown("- Sorts stop reasons into 10 categories\n- Builds 5 summary tables\n"
                    "- Writes Parquet and CSV\n- Reconciles every count with Silver")

    with st.container(border=True):
        st.markdown("**Before and after: one real trial**  \n<span class='subtle'>"
                    "[NCT00266331](https://clinicaltrials.gov/study/NCT00266331), a Phase 2 breast cancer study, "
                    "as it arrives and as Silver stores it</span>", unsafe_allow_html=True)
        st.dataframe(pd.DataFrame({
            "Field": ["Phase", "Condition (MeSH term)", "Cancer type", "Eligibility criteria"],
            "Raw AACT": ["PHASE2", "Breast Neoplasms", "(not in the data)", "one text field, lines joined by ~"],
            "After Silver": ["Phase 2", 'kept: names a cancer ("neoplas")', "Breast",
                             "6 lines, each tagged inclusion or exclusion"]}), hide_index=True, width="stretch")
        rc, cc = st.columns(2)
        rc.markdown("<span class='subtle'>Raw eligibility text (bullets and typos as written)</span>",
                    unsafe_allow_html=True)
        rc.code('Inclusion Criteria:~1\\. Breast Cancer~* Radiation~Exclusion Criteria:~1. Post Mastectomy~'
                '2. Previous irradiation of the same breast~3. Pregnacy~4. Younger than 18 years of age',
                language=None, wrap_lines=True)
        cc.markdown("<span class='subtle'>After Criteria.split</span>", unsafe_allow_html=True)
        cc.dataframe(pd.DataFrame({
            "section": ["inclusion"] * 2 + ["exclusion"] * 4, "line": [1, 2, 1, 2, 3, 4],
            "text": ["Breast Cancer", "Radiation", "Post Mastectomy", "Previous irradiation of the same breast",
                     "Pregnacy", "Younger than 18 years of age"]}), hide_index=True, width="stretch")

    with st.container(border=True):
        st.markdown("**Turning free text into categories**  \n<span class='subtle'>Real stop reasons from the "
                    "registry. Categories are checked in order and the first match wins; phrases that deny a "
                    "safety problem are removed first.</span>", unsafe_allow_html=True)
        st.dataframe(pd.DataFrame({
            "Reason as written": [
                "slow accrual", "Poor accrual and funding ended", "lack of funding",
                "This study was terminated based on a business decision by the Sponsor.",
                "Sponsor decision to prematurely stop the study, not linked to any safety concern.",
                "The study was stopped after the first Interim Analysis due to futility.",
                "Due to COVID and OR access",
                "Withdrawn due to change in plan for this study and not due to safety reasons."],
            "Category": ["Low accrual", "Low accrual (checked before Funding)", "Funding",
                         "Sponsor or business decision", "Sponsor or business decision (safety denial removed)",
                         "Efficacy or futility", "COVID-19", "Other (safety denial removed, nothing else matches)"]}),
            hide_index=True, width="stretch")
        with st.expander("The Scala rule (Gold.scala)"):
            st.code('''object StopReasons {
  // categories checked in order; the first one whose keywords appear in the reason wins
  private val rules: Seq[(String, Seq[String])] = Seq(
    "COVID-19" -> Seq("covid", "pandemic", "coronavirus"),
    "Low accrual" -> Seq("accru", "enrol", "recruit", "lack of patients", ...),
    "Funding" -> Seq("fund", "budget", "financ"),
    "Sponsor or business decision" -> Seq("sponsor", "business", "strateg", ...),
    "Efficacy or futility" -> Seq("efficacy", "futil", "interim analysis", ...),
    "Safety or toxicity" -> Seq("safety", "toxic", "adverse", "death"),
    ...
  )

  // phrases that deny a safety problem, such as "not driven by safety concerns"
  private val NotSafety = """\\b(?:no|not)\\b[^.;]{0,40}?\\bsafety\\b""".r

  def classify(reason: String): String =
    Option(reason).map(_.trim.toLowerCase).filter(_.nonEmpty) match {
      case None => "Not given"
      case Some(text) =>
        val cleaned = " " + NotSafety.replaceAllIn(text, " ").replaceAll("[^a-z0-9 ]", " ") + " "
        rules.collectFirst { case (category, keywords) if keywords.exists(cleaned.contains) => category }
          .getOrElse("Other")
    }
}''', language="scala")
            st.markdown(f"[Gold.scala]({SRC}/Gold.scala) · [Silver.scala]({SRC}/Silver.scala) "
                        "(phases, cancer types, criteria, endpoints)")

    with st.container(border=True):
        st.markdown("**Quality checks and tests**")
        total = len(trials)
        q1, q2, q3, q4 = st.columns(4)
        kpi(q1, "Bronze checks", f"{int((bronze_dq['status'] == 'pass').sum())} / {len(bronze_dq)}", "passed")
        kpi(q2, "Silver checks", f"{int((silver_dq['status'] == 'pass').sum())} / {len(silver_dq)}",
            f"passed, {int((silver_dq['status'] == 'warning').sum())} warning")
        recon = total == int(row_counts["with eligibility criteria (oncology_trials)"])
        kpi(q3, "Gold reconciliation", "Matches" if recon else "Mismatch", f"{total:,} trials counted once")
        kpi(q4, "Unit tests", "20 / 20", "passing, ScalaTest")
        st.write("")
        warn = int(silver_dq.loc[silver_dq["status"] == "warning", "failedCount"].sum())
        st.markdown(
            "- **Bronze:** empty tables and missing trial IDs are critical, as are duplicate IDs in one-row-per-trial "
            "tables; values that fail to parse are warnings.\n"
            f"- **Silver:** the one warning is real: {warn} trials have criteria text with no usable lines.\n"
            "- **Gold:** totals are reconciled with Silver, and the job exits with an error if any count is off.\n"
            "- **Unit tests:** data quality grading (5), Silver rules (10), Gold stop-reason rules (5).")
        with st.expander("Every data quality check"):
            st.dataframe(pd.concat([bronze_dq.assign(layer="Bronze"), silver_dq.assign(layer="Silver")])
                         [["layer", "table", "check", "severity", "failedCount", "totalRows", "status"]],
                         hide_index=True, width="stretch")

    with st.container(border=True):
        st.markdown("**Limitations**")
        st.markdown(
            "- Registry data is self-reported by sponsors, and \"terminated\" does not always mean a trial failed.\n"
            "- Keyword rules leave 21% of stop reasons as Other; a language model could classify these better.\n"
            "- The cancer keyword \"neoplas\" also matches paraneoplastic conditions, a known gap.\n"
            "- Results come from one snapshot (Dec 7, 2026).")
    st.caption("Built by Won Jun Kang as the final project for CSCI E-88C, Harvard Extension School, Fall 2026.")


{"Overview": overview, "Trial browser": browser, "How it works": how_it_works}[page]()
