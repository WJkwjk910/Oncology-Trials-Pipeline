package org.cscie88c.oncology

import org.apache.spark.sql.{DataFrame, SparkSession}
import org.apache.spark.sql.functions._

// Silver: keep interventional cancer trials, clean them, label each with a cancer type,
// split eligibility text into single lines, and tag primary endpoints.
// The rules live in core (Phases, CancerTypes, Criteria, Endpoints) and are unit tested without Spark.
object SilverJob {

  def main(args: Array[String]): Unit = {
    val dataDir = args.headOption.getOrElse("/opt/spark-data")
    val spark = SparkSession.builder().appName("SilverJob").getOrCreate()
    import spark.implicits._

    def bronze(table: String): DataFrame = spark.read.parquet(s"$dataDir/bronze/$table")
    def write(df: DataFrame, name: String): Unit = df.write.mode("overwrite").parquet(s"$dataDir/silver/$name")

    val rules = CancerTypes.loadRules()
    val phaseOf = udf((p: String) => Phases.normalize(p))
    val cancerTypeOf = udf((terms: String) => CancerTypes.classify(terms.split("\\|").toSeq, rules))
    val isCancerOf = udf((terms: String) => CancerTypes.isCancer(terms.split("\\|").toSeq))
    val endpointOf = udf((measure: String) => Endpoints.classify(measure))

    // 1. Trials filed under Neoplasms in MeSH (directly or as an ancestor).
    val browse = bronze("browse_conditions")
    val neoplasmIds = browse.filter(col("downcase_mesh_term") === "neoplasms").select("nct_id").distinct()

    // 2. Keep trials whose own MeSH terms (mesh-list) name a cancer, and give each one cancer type.
    val cancerTypes = browse
      .filter(col("mesh_type") === "mesh-list")
      .join(neoplasmIds, "nct_id")
      .groupBy("nct_id")
      .agg(concat_ws("|", collect_set(col("downcase_mesh_term"))).as("mesh_terms"))
      .filter(isCancerOf(col("mesh_terms")))
      .select(col("nct_id"), cancerTypeOf(col("mesh_terms")).as("cancer_type"))
      .cache()
    val cancerIds = cancerTypes.select("nct_id")

    // 3. Supporting facts per trial: interventions, number of sites, trial length.
    val interventions = bronze("interventions")
      .groupBy("nct_id")
      .agg(
        sort_array(collect_set(col("intervention_type"))).as("intervention_types"),
        sort_array(collect_set(col("name"))).as("intervention_names")
      )
    val sites = bronze("facilities").groupBy("nct_id").agg(count(lit(1)).as("site_count"))
    val duration = bronze("calculated_values").select(col("nct_id"), col("actual_duration").as("duration_months"))

    val eligibilities = bronze("eligibilities")
      .filter(col("criteria").isNotNull && length(trim(col("criteria"))) > 0)
      .select("nct_id", "gender", "minimum_age", "maximum_age", "criteria")

    // 4. Join everything into one row per trial. Only interventional trials with criteria are kept.
    val cancerStudies = bronze("studies")
      .filter(upper(col("study_type")) === "INTERVENTIONAL")
      .join(cancerIds, "nct_id")
      .cache()

    val trials = cancerStudies
      .join(eligibilities, "nct_id")
      .join(cancerTypes, "nct_id")
      .join(interventions, Seq("nct_id"), "left")
      .join(sites, Seq("nct_id"), "left")
      .join(duration, Seq("nct_id"), "left")
      .select(
        col("nct_id"),
        col("brief_title"),
        phaseOf(col("phase")).as("phase"),
        col("overall_status"),
        col("why_stopped"),
        col("enrollment"),
        col("enrollment_type"),
        col("start_date"),
        year(col("start_date")).as("start_year"),
        col("primary_completion_date"),
        col("duration_months"),
        coalesce(col("site_count"), lit(0L)).as("site_count"),
        coalesce(col("cancer_type"), lit("Other")).as("cancer_type"),
        col("source_class"),
        col("gender"),
        col("minimum_age"),
        col("maximum_age"),
        col("intervention_types"),
        col("intervention_names"),
        col("criteria")
      )
      .cache()

    // 5. Eligibility text split into one row per criteria line.
    val criteriaLines = trials
      .select("nct_id", "criteria")
      .as[(String, String)]
      .flatMap { case (id, text) => Criteria.split(text).map(l => (id, l.section, l.lineNo, l.text)) }
      .toDF("nct_id", "section", "line_no", "text")

    // 6. Primary outcomes tagged with an endpoint type.
    val primaryEndpoints = bronze("design_outcomes")
      .filter(lower(col("outcome_type")) === "primary")
      .join(trials.select("nct_id", "cancer_type", "phase"), "nct_id")
      .select(col("nct_id"), col("cancer_type"), col("phase"), col("measure"), endpointOf(col("measure")).as("endpoint_type"))

    write(trials.drop("criteria"), "oncology_trials")
    write(criteriaLines, "criteria_lines")
    write(primaryEndpoints, "primary_endpoints")

    // 7. Row counts at each step, and data quality checks.
    val lines = spark.read.parquet(s"$dataDir/silver/criteria_lines")
    val endpoints = spark.read.parquet(s"$dataDir/silver/primary_endpoints")
    val nNeoplasm = neoplasmIds.count()
    val nCancer = cancerTypes.count()
    val nInterventional = cancerStudies.count()
    val nTrials = trials.count()
    val nDistinct = trials.select("nct_id").distinct().count()
    val nLines = lines.count()
    val nWithLines = lines.select("nct_id").distinct().count()
    val nUnspecified = lines.filter(col("section") === "unspecified").count()
    val nEndpoints = endpoints.count()
    val nOther = trials.filter(col("cancer_type") === "Other").count()

    val steps = Seq(
      ("trials filed under MeSH Neoplasms", nNeoplasm),
      ("dropped: no cancer term (cysts, benign, paraneoplastic)", nNeoplasm - nCancer),
      ("cancer trials", nCancer),
      ("interventional cancer trials", nInterventional),
      ("with eligibility criteria (oncology_trials)", nTrials),
      ("dropped: no criteria", nInterventional - nTrials),
      ("criteria lines", nLines),
      ("criteria lines without a section header", nUnspecified),
      ("primary endpoints", nEndpoints),
      ("trials with cancer type Other", nOther)
    ).toDF("step", "rows")

    val results = Seq(
      Dq.evaluate("oncology_trials", "empty_table", "critical", if (nTrials == 0L) 1L else 0L, nTrials),
      Dq.evaluate("oncology_trials", "duplicate_nct_id", "critical", nTrials - nDistinct, nTrials),
      Dq.evaluate("criteria_lines", "trials_without_lines", "warning", nTrials - nWithLines, nTrials),
      Dq.evaluate("primary_endpoints", "empty_table", "warning", if (nEndpoints == 0L) 1L else 0L, nEndpoints)
    )

    println("===== Silver row counts =====")
    steps.show(truncate = false)
    println("===== Oncology trials by cancer type =====")
    trials.groupBy("cancer_type").count().orderBy(desc("count")).show(40, truncate = false)
    println("===== Primary endpoint types =====")
    endpoints.groupBy("endpoint_type").count().orderBy(desc("count")).show(truncate = false)
    println("===== Sample criteria lines =====")
    // One recent phase 3 lung cancer trial, to show what the split lines look like.
    val sampleId = trials
      .filter(col("cancer_type") === "Lung" && col("phase") === "Phase 3" && col("start_year") >= 2020)
      .select("nct_id").orderBy("nct_id").as[String].head()
    lines.filter(col("nct_id") === sampleId).orderBy("section", "line_no").show(12, truncate = 90)
    println("===== Silver data quality summary =====")
    val summary = results.toDF()
    summary.show(truncate = false)

    steps.coalesce(1).write.mode("overwrite").parquet(s"$dataDir/silver/row_counts")
    summary.coalesce(1).write.mode("overwrite").parquet(s"$dataDir/silver/dq_summary")

    spark.stop()
    if (Dq.hasCritical(results)) {
      println("A critical check failed. Stopping with exit code 1.")
      System.exit(1)
    }
  }
}
