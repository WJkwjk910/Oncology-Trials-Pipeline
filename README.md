# Oncology Protocol Assistant

CSCI E-88C final project (Won Jun Kang). A batch pipeline in Scala and Apache Spark over the public
ClinicalTrials.gov registry (AACT), focused on oncology trials: Bronze (ingestion and data quality),
Silver (oncology filter, cleaning, criteria splitting, endpoint tags), and Gold (analytics tables), plus charts.

## Data source

AACT daily flat file snapshot from the Clinical Trials Transformation Initiative:
https://aact.ctti-clinicaltrials.org/downloads

This project used the snapshot from Dec 7, 2026 (`20261207_export_ctgov.zip`, about 2.4 GB). The data is
public and is not included in this repository. Put the zip in `data/raw/` and extract these 8 tables there:

```
unzip data/raw/20261207_export_ctgov.zip -d data/raw studies.txt eligibilities.txt conditions.txt \
  browse_conditions.txt interventions.txt design_outcomes.txt facilities.txt calculated_values.txt
```

## Build and test

Java 17, sbt 1.9.9, Docker.

```
sbt test                       # 20 unit tests, no Spark needed
sbt spark/assembly && cp spark/target/scala-2.13/OncologyPipeline.jar docker/apps/spark/
```

## Run on the Spark cluster in Docker

```
docker compose -f docker-compose-spark.yml up -d
for job in BronzeJob SilverJob GoldJob; do
  docker exec spark-master /opt/spark/bin/spark-submit --class org.cscie88c.oncology.$job \
    --master spark://spark-master:7077 /opt/spark-apps/OncologyPipeline.jar /opt/spark-data
done
```

Outputs are written as Parquet to `data/bronze/`, `data/silver/`, and `data/gold/`, and GoldJob also writes one CSV
per table to `data/gold/csv/`.

## Charts

```
python3 visualization/make_charts.py   # needs pandas and matplotlib; writes visualization/charts/*.png
```

## Layout

- `core/`: pure Scala rules (phases, cancer types, criteria splitting, endpoints, stop reasons, data quality), unit tested without Spark
- `spark/`: the Spark jobs (BronzeJob, SilverJob, GoldJob)
- `visualization/`: chart script and the charts from the Gold tables
- `docker-compose-spark.yml`: Spark 4.0.2 master and one worker (2 cores, 4 GB)
