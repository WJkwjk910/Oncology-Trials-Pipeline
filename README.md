# Oncology Clinical Trials Pipeline

A Scala and Apache Spark pipeline that turns the full ClinicalTrials.gov registry (614,850 trials) into clean,
analysis-ready data on **80,652 interventional cancer trials**, and uses it to answer the questions a trial
planner asks before designing a new study.

**[Explore the live dashboard](https://oncology-trials-pipeline.streamlit.app)**: explore the findings, browse and filter all 80,652 trials with links to ClinicalTrials.gov, and see how the pipeline works step by step.

![Why cancer trials stop early](visualization/charts/3_stop_reasons.png)

## The problem

Every clinical trial in the U.S. must be registered on ClinicalTrials.gov, but the raw data is hard to use:
phase labels are inconsistent, reasons for stopping are free text, and eligibility rules are long paragraphs.
This project cleans and structures that data to answer four questions:

1. Which cancer types are seeing more trials?
2. How often do trials stop early, and why?
3. How many patients, sites, and months does a typical trial need at each phase?
4. Which outcomes do trials usually measure for each cancer type?

## Key findings

- **Not enrolling enough patients is the #1 reason cancer trials stop early:** 35% of the 12,016 terminated or
  withdrawn trials, far ahead of safety (2%).
- **Later-phase trials stop less often:** about 28% of ended Phase 1 and Phase 2 trials stopped early,
  vs. 21% of Phase 3 and 18% of Phase 4.
- **Phase 3 is a different scale of work:** a median of 311 patients across about 59 sites on average,
  vs. 44 patients in Phase 2.
- **New cancer trial starts grew 34% from 2016 to 2025,** led by colorectal (+61%) and lung (+47%) cancer.

| | |
|---|---|
| ![Trials stopped early by phase](visualization/charts/2_stopped_by_phase.png) | ![Enrollment, duration and sites by phase](visualization/charts/4_phase_metrics.png) |
| ![Trial starts per year by cancer type](visualization/charts/1_trials_by_year.png) | ![Most common primary endpoints by cancer type](visualization/charts/5_endpoints_by_cancer.png) |

## How it works

```mermaid
flowchart LR
    A["AACT registry<br/>8 tables, 15.9M rows"] --> B["Bronze<br/>typed Parquet<br/>33 quality checks"]
    B --> C["Silver<br/>80,652 cancer trials<br/>cleaned and labeled"]
    C --> D["Gold<br/>5 analytics tables<br/>reconciliation checks"]
    D --> E["Charts<br/>Python"]
```

- **Bronze** reads the 8 raw AACT tables, writes typed Parquet, and runs 33 data quality checks.
  A critical failure stops the pipeline, so bad data never moves forward.
- **Silver** keeps the interventional cancer trials (medical vocabulary terms plus keywords), labels each by
  cancer type, standardizes phases and dates, splits 1.86M eligibility criteria into separate lines, and tags
  136K primary endpoints by type.
- **Gold** sorts free-text stop reasons into categories (low accrual, funding, sponsor decision, safety, and more)
  and builds five summary tables. Reconciliation checks confirm every trial is counted exactly once.
- **Charts** are drawn from the Gold tables with pandas and matplotlib.

The business rules live in plain Scala functions in `core/`, separate from Spark, so they are unit tested in
milliseconds without starting a cluster (20 ScalaTest tests).

## Tech stack

Scala 2.13 · Apache Spark 4.0 · Docker (Spark master and worker) · Parquet · ScalaTest · Python (pandas, matplotlib)

## Limitations

- Registry data is self-reported by sponsors, and "terminated" does not always mean a trial failed.
- Stop reasons are classified with keyword rules; 21% fall into "Other."
- The cancer filter's keyword "neoplas" also matches "paraneoplastic" conditions.
- Results come from a single snapshot (Dec 7, 2026), run locally in Docker.

## Repository layout

- `core/`: pure Scala rules (phases, cancer types, criteria splitting, endpoints, stop reasons, data quality)
- `spark/`: the Spark jobs (BronzeJob, SilverJob, GoldJob)
- `visualization/`: the chart script and charts
- `sample_data/`: 20-row samples of the raw tables and the five Gold result tables
- `docker-compose-spark.yml`: Spark 4.0.2 master and one worker (2 cores, 4 GB)

## Run it yourself

**Data.** Download the AACT flat file snapshot from the Clinical Trials Transformation Initiative:
https://aact.ctti-clinicaltrials.org/downloads (about 2.4 GB; not included here). Put the zip in `data/raw/`
and extract the 8 tables:

```
unzip data/raw/20261207_export_ctgov.zip -d data/raw studies.txt eligibilities.txt conditions.txt \
  browse_conditions.txt interventions.txt design_outcomes.txt facilities.txt calculated_values.txt
```

**Build and test** (Java 17, sbt 1.9.9):

```
sbt test                       # 20 unit tests, no Spark needed
sbt spark/assembly && cp spark/target/scala-2.13/OncologyPipeline.jar docker/apps/spark/
```

**Run on the Spark cluster in Docker:**

```
docker compose -f docker-compose-spark.yml up -d
for job in BronzeJob SilverJob GoldJob; do
  docker exec spark-master /opt/spark/bin/spark-submit --class org.cscie88c.oncology.$job \
    --master spark://spark-master:7077 /opt/spark-apps/OncologyPipeline.jar /opt/spark-data
done
```

Outputs are written as Parquet to `data/bronze/`, `data/silver/` and `data/gold/`; GoldJob also writes one CSV
per table to `data/gold/csv/`.

**Charts:**

```
python3 visualization/make_charts.py   # needs pandas and matplotlib
```

---

Built by Won Jun Kang as the final project for CSCI E-88C (Harvard Extension School, Fall 2026).
Data: ClinicalTrials.gov via AACT, Clinical Trials Transformation Initiative.
