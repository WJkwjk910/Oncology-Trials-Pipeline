"""Streamlit dashboard for the oncology clinical trials pipeline.

Tab 1 (Findings) charts the five Gold tables. Tab 2 (How it works) walks through the pipeline:
architecture, the data funnel, each stage, before/after examples, and the quality checks.
Everything is read from sample_data/, so it runs without the full AACT dataset.

Run locally:  streamlit run dashboard/app.py
"""
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DATA = Path(__file__).resolve().parent.parent / "sample_data"
GOLD = DATA / "gold"
PIPE = DATA / "pipeline"
REPO_URL = "https://github.com/WJkwjk910/Oncology-Trials-Pipeline"
SRC = f"{REPO_URL}/blob/main/core/src/main/scala/org/cscie88c/oncology"
BLUE = "#257de0"
GREY = "#666666"
PHASE_ORDER = ["Early Phase 1", "Phase 1", "Phase 1/2", "Phase 2", "Phase 2/3",
               "Phase 3", "Phase 4", "Not applicable"]

st.set_page_config(page_title="Oncology Clinical Trials Pipeline", layout="wide")


@st.cache_data
def load(folder: Path, name: str) -> pd.DataFrame:
    return pd.read_csv(folder / f"{name}.csv")


def hbar(df: pd.DataFrame, y: str, x: str, x_title: str, label_fmt: str, sort="-x", tooltip=None):
    """Horizontal bar chart with a value label at the end of each bar."""
    bars = (alt.Chart(df)
            .mark_bar(color=BLUE, cornerRadiusEnd=4)
            .encode(y=alt.Y(f"{y}:N", sort=sort, title=None, axis=alt.Axis(labelLimit=340)),
                    x=alt.X(f"{x}:Q", title=x_title),
                    tooltip=tooltip or [y, x]))
    labels = bars.mark_text(align="left", dx=4, color=GREY).encode(text=alt.Text(f"{x}:Q", format=label_fmt))
    return bars + labels


by_year = load(GOLD, "trials_by_cancer_year")
status = load(GOLD, "status_by_phase")
reasons = load(GOLD, "stop_reasons_by_phase")
metrics = load(GOLD, "phase_metrics")
endpoints = load(GOLD, "endpoints_by_cancer")
bronze_dq = load(PIPE, "bronze_dq_summary")
silver_dq = load(PIPE, "silver_dq_summary")
row_counts = load(PIPE, "silver_row_counts").set_index("step")["rows"]

# ====================== Header: what this is, in three lines ======================
st.title("Oncology Clinical Trials Pipeline")
st.markdown(
    "**The problem:** ClinicalTrials.gov registers every U.S. clinical trial, but the raw data is messy: "
    "inconsistent phase labels, free-text reasons for stopping, and eligibility rules written as paragraphs.  \n"
    "**What I built:** a batch pipeline in Scala and Apache Spark that cleans the full registry "
    "(614,850 trials, 15.9M rows) into analysis-ready data on 80,652 interventional cancer trials.  \n"
    "**What you can explore:** the findings below, and how the pipeline produced them in the "
    f"*How it works* tab. [Source code on GitHub]({REPO_URL})"
)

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

findings, how = st.tabs(["Findings", "How it works"])

# ================================ Tab 1: Findings ================================
with findings:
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
    st.subheader("Why trials stop early, and how often")
    phases = [p for p in PHASE_ORDER if p in set(status["phase"])]
    picked_phases = st.multiselect("Phases", phases, default=phases)
    left, right = st.columns(2)
    with left:
        sel = reasons[reasons["phase"].isin(picked_phases)].groupby("reason", as_index=False)["trials"].sum()
        st.markdown("**Stop reasons** (free text sorted into categories by keyword rules)")
        if sel.empty:
            st.info("Pick at least one phase.")
        else:
            sel["share"] = sel["trials"] / sel["trials"].sum()
            chart = (alt.Chart(sel).mark_bar(color=BLUE, cornerRadiusEnd=4)
                     .encode(y=alt.Y("reason:N", sort="-x", title=None, axis=alt.Axis(labelLimit=340)),
                             x=alt.X("trials:Q", title="Terminated or withdrawn trials"),
                             tooltip=["reason", "trials", alt.Tooltip("share:Q", format=".0%")]))
            st.altair_chart(chart + chart.mark_text(align="left", dx=4, color=GREY)
                            .encode(text=alt.Text("share:Q", format=".0%")), width="stretch")
    with right:
        st.markdown("**Stop rate:** share of ended trials (completed, terminated or withdrawn) that stopped early")
        rate = status[status["phase"].isin(picked_phases)]
        st.altair_chart(hbar(rate, "phase", "stopped_pct", "Stopped early, % of ended trials", ".1f", sort=phases,
                             tooltip=["phase", "trials", "completed", "terminated", "withdrawn", "stopped_pct"]),
                        width="stretch")

    st.divider()
    st.subheader("What a typical trial looks like at each phase")
    table = (metrics.set_index("phase").reindex([p for p in PHASE_ORDER if p in set(metrics["phase"])])
             .rename(columns={"trials": "Trials", "median_enrollment": "Median enrollment (patients)",
                              "median_duration_months": "Median duration (months)",
                              "median_sites": "Median sites", "avg_sites": "Average sites"}))
    st.dataframe(table, width="stretch")
    st.caption("Median sites is 1 for most phases because many trials run at a single hospital; "
               "the average shows how far large multi-site trials pull it up.")

    st.divider()
    st.subheader("Most common primary endpoints")
    cancers = [c for c in ranked if c in set(endpoints["cancer_type"])]
    cancer = st.selectbox("Cancer type", cancers, index=0)
    top = (endpoints[(endpoints["cancer_type"] == cancer) & (endpoints["endpoint_type"] != "Other")]
           .sort_values("pct_of_trials", ascending=False).head(8))
    st.altair_chart(hbar(top, "endpoint_type", "pct_of_trials",
                         f"% of {cancer.lower()} trials with this primary endpoint", ".1f",
                         tooltip=["endpoint_type", "trials", "pct_of_trials"]), width="stretch")

# ============================== Tab 2: How it works ==============================
with how:
    # ---------- Architecture ----------
    st.subheader("Architecture")
    st.graphviz_chart("""
    digraph {
      rankdir=LR; bgcolor="transparent";
      node [shape=box, style="rounded,filled", fillcolor="#e8f1fc", color="#257de0", fontname="Helvetica", fontsize=11];
      edge [color="#666666"];
      raw    [label="AACT registry\\n8 pipe-delimited tables\\n15.9M rows"];
      bronze [label="Bronze\\ntyped Parquet\\n33 quality checks"];
      silver [label="Silver\\n80,652 cancer trials\\ncleaned and labeled"];
      gold   [label="Gold\\n5 analytics tables\\nreconciliation checks"];
      out    [label="Charts and\\nthis dashboard", fillcolor="#f2f2f2", color="#999999"];
      raw -> bronze -> silver -> gold -> out;
    }
    """, width="stretch")
    st.markdown(
        "Each layer reads only the layer before it and writes its own tables, so any stage can be re-run "
        "and checked on its own. The jobs run with `spark-submit` on a Spark 4.0 cluster in Docker "
        "(one master, one worker). The business rules are plain Scala functions in a separate `core` module, "
        "so they are unit tested without starting Spark.  \n"
        "**Stack:** Scala 2.13 · Apache Spark 4.0 · Parquet · Docker · ScalaTest · Python (pandas, Altair, Streamlit)"
    )

    # ---------- Funnel ----------
    st.divider()
    st.subheader("From 614,850 trials to 80,652")
    funnel = pd.DataFrame({
        "order": [1, 2, 3, 4, 5],
        "step": ["All registered trials",
                 "Filed under the MeSH Neoplasms branch",
                 "Name an actual cancer",
                 "Interventional (assigned an intervention)",
                 "Have eligibility criteria"],
        "trials": [int(bronze_dq.loc[bronze_dq["table"] == "studies", "totalRows"].iloc[0]),
                   int(row_counts["trials filed under MeSH Neoplasms"]),
                   int(row_counts["cancer trials"]),
                   int(row_counts["interventional cancer trials"]),
                   int(row_counts["with eligibility criteria (oncology_trials)"])],
    })
    funnel["label"] = funnel["trials"].map("{:,}".format)
    f_bars = (alt.Chart(funnel, height=230).mark_bar(color=BLUE, cornerRadiusEnd=4)
              .encode(y=alt.Y("step:N", sort=alt.SortField("order"), title=None, axis=alt.Axis(labelLimit=340)),
                      x=alt.X("trials:Q", title="Trials"), tooltip=["step", "trials"]))
    st.altair_chart(f_bars + f_bars.mark_text(align="left", dx=4, color=GREY).encode(text="label:N"),
                    width="stretch")
    st.markdown(
        f"- **Neoplasms branch:** ClinicalTrials.gov tags each trial with terms from MeSH, the National Library of "
        f"Medicine's vocabulary. Trials under its Neoplasms (tumor) branch are the starting set.\n"
        f"- **Name an actual cancer:** that branch also holds cysts, benign growths and paraneoplastic conditions, "
        f"so a second rule keeps only trials with a term naming a cancer. It dropped "
        f"{int(row_counts['dropped: no cancer term (cysts, benign, paraneoplastic)']):,} trials.\n"
        f"- **Interventional:** observational studies (registries, surveys) are dropped, keeping trials that assign participants to an intervention.\n"
        f"- **Eligibility criteria:** {int(row_counts['dropped: no criteria'])} trials had none and were dropped."
    )

    # ---------- Stage by stage ----------
    st.divider()
    st.subheader("What each stage does")
    b, s, g = st.columns(3)
    with b.container(border=True):
        st.markdown("#### Bronze: load and check")
        st.markdown(
            "- Reads 8 raw AACT tables (studies, eligibilities, conditions, MeSH terms, interventions, "
            "outcomes, facilities, calculated values)\n"
            "- Casts each column to its type (int, date, boolean) and writes Parquet\n"
            "- Runs 33 checks: empty table, missing trial ID, duplicate trial ID, values that fail to parse\n"
            "- **A critical failure stops the pipeline**, so bad data never reaches Silver"
        )
    with s.container(border=True):
        st.markdown("#### Silver: clean and label")
        st.markdown(
            "- Keeps interventional cancer trials (the funnel above)\n"
            "- Labels each trial with a cancer type (27 types plus Other)\n"
            "- Standardizes phases and dates; computes duration and site counts\n"
            f"- Splits eligibility text into **{int(row_counts['criteria lines']):,}** inclusion and exclusion lines\n"
            f"- Tags **{int(row_counts['primary endpoints']):,}** primary endpoints by type"
        )
    with g.container(border=True):
        st.markdown("#### Gold: summarize")
        st.markdown(
            "- Sorts free-text stop reasons into 10 categories\n"
            "- Builds 5 tables: trials by cancer and year, status by phase, stop reasons by phase, "
            "phase metrics (medians), endpoints by cancer type\n"
            "- Writes Parquet plus one CSV per table for charts\n"
            "- **Reconciliation checks** confirm every trial is counted exactly once"
        )

    # ---------- Before / after ----------
    st.divider()
    st.subheader("Before and after: one real trial")
    st.markdown("Trial [NCT00266331](https://clinicaltrials.gov/study/NCT00266331), a Phase 2 breast cancer "
                "skin-care study, as it arrives in the raw data and as Silver stores it.")
    st.dataframe(pd.DataFrame({
        "Field": ["Phase", "Condition (MeSH term)", "Cancer type", "Eligibility criteria"],
        "Raw AACT": ["PHASE2", "Breast Neoplasms", "(not in the data)", "one text field, lines joined by ~"],
        "After Silver": ["Phase 2", "kept: names a cancer (\"neoplas\")", "Breast",
                         "6 separate lines, each tagged inclusion or exclusion"],
    }), hide_index=True, width="stretch")
    raw_col, clean_col = st.columns(2)
    with raw_col:
        st.markdown("**Raw eligibility text** (mixed bullet styles, typos kept as written)")
        st.code('Inclusion Criteria:~1\\. Breast Cancer~* Radiation~Exclusion Criteria:~1. Post Mastectomy~'
                '2. Previous irradiation of the same breast~3. Pregnacy~4. Younger than 18 years of age',
                language=None, wrap_lines=True)
    with clean_col:
        st.markdown("**After `Criteria.split`**")
        st.dataframe(pd.DataFrame({
            "section": ["inclusion", "inclusion", "exclusion", "exclusion", "exclusion", "exclusion"],
            "line": [1, 2, 1, 2, 3, 4],
            "text": ["Breast Cancer", "Radiation", "Post Mastectomy", "Previous irradiation of the same breast",
                     "Pregnacy", "Younger than 18 years of age"],
        }), hide_index=True, width="stretch")

    st.markdown("#### Turning free text into categories")
    st.markdown("Real `why_stopped` reasons from the registry and the category the rules gave each one. "
                "Categories are checked in order and the first match wins; phrases that *deny* a safety problem "
                "are removed first, so \"not linked to any safety concern\" is not counted as a safety stop.")
    st.dataframe(pd.DataFrame({
        "Reason as written": [
            "slow accrual",
            "Poor accrual and funding ended",
            "lack of funding",
            "This study was terminated based on a business decision by the Sponsor.",
            "Sponsor decision to prematurely stop the study, not linked to any safety concern.",
            "The study was stopped after the first Interim Analysis due to futility.",
            "Due to COVID and OR access",
            "Withdrawn due to change in plan for this study and not due to safety reasons.",
        ],
        "Category": ["Low accrual", "Low accrual (checked before Funding)", "Funding",
                     "Sponsor or business decision", "Sponsor or business decision (safety denial removed)",
                     "Efficacy or futility", "COVID-19", "Other (safety denial removed, nothing else matches)"],
    }), hide_index=True, width="stretch")
    with st.expander("See the Scala rule (Gold.scala)"):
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
        st.markdown(f"[Full source]({SRC}/Gold.scala) · rules for phases, cancer types, criteria and endpoints "
                    f"are in [Silver.scala]({SRC}/Silver.scala)")
    st.markdown("Primary outcome measures are tagged the same way, for example:")
    st.dataframe(pd.DataFrame({
        "Outcome as written": ["Overall Survival (OS) at 3 Years", "Progression-free Survival (PFS) at 12 Weeks",
                               "Maximum tolerated dose (MTD)", "Pathological complete response rates"],
        "Endpoint type": ["Overall survival", "Progression free survival or time to progression",
                          "Safety and dose finding", "Response rate"],
    }), hide_index=True, width="stretch")

    # ---------- Quality checks and tests ----------
    st.divider()
    st.subheader("Quality checks and tests")
    bronze_pass = int((bronze_dq["status"] == "pass").sum())
    silver_pass = int((silver_dq["status"] == "pass").sum())
    silver_warn = int((silver_dq["status"] == "warning").sum())
    recon_ok = (total_trials == int(row_counts["with eligibility criteria (oncology_trials)"]))
    q1, q2, q3, q4 = st.columns(4)
    q1.metric("Bronze checks passed", f"{bronze_pass} / {len(bronze_dq)}")
    q2.metric("Silver checks", f"{silver_pass} pass, {silver_warn} warning")
    q3.metric("Gold reconciliation", "Matches" if recon_ok else "Mismatch")
    q4.metric("Unit tests passing", "20")
    st.markdown(
        f"- **Bronze** checks every table for emptiness and missing trial IDs (critical), duplicate IDs where a table "
        f"has one row per trial (critical), and values that fail to parse as numbers, dates or booleans (warning).\n"
        f"- **Silver** checks the cleaned tables. The one warning: "
        f"{int(silver_dq.loc[silver_dq['status'] == 'warning', 'failedCount'].sum())} trials have criteria text "
        f"that contained no usable lines.\n"
        f"- **Gold** reconciles its totals with Silver: all {total_trials:,} trials appear in the status table, and "
        f"all {int(by_year['trials'].sum()):,} trials starting 2016–2025 appear in the yearly table. "
        f"If either count is off, the job exits with an error.\n"
        f"- **Unit tests** (ScalaTest, 3 suites): data quality grading (5), Silver rules such as phases, cancer "
        f"labels, criteria splitting and endpoints (10), and Gold stop-reason rules (5)."
    )
    with st.expander("See every data quality check"):
        st.dataframe(pd.concat([bronze_dq.assign(layer="Bronze"), silver_dq.assign(layer="Silver")])
                     [["layer", "table", "check", "severity", "failedCount", "totalRows", "status"]],
                     hide_index=True, width="stretch")

    st.divider()
    st.subheader("Limitations")
    st.markdown(
        "- Registry data is self-reported by sponsors, and \"terminated\" does not always mean a trial failed.\n"
        "- Keyword rules leave 21% of stop reasons as \"Other\"; a language model could classify these better.\n"
        "- The cancer keyword \"neoplas\" also matches \"paraneoplastic\" conditions, a known gap.\n"
        "- Results come from one snapshot (Dec 7, 2026), processed locally in Docker."
    )

st.caption("Data: ClinicalTrials.gov via AACT (Clinical Trials Transformation Initiative). Built by Won Jun Kang.")
