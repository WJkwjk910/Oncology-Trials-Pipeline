package org.cscie88c.oncology

import org.apache.spark.sql.{Column, DataFrame, SparkSession}
import org.apache.spark.sql.expressions.Window
import org.apache.spark.sql.functions._

// Gold: aggregate Silver into the analytics tables that answer proposal questions 1 to 4.
// Each table is written as Parquet for later jobs and as one CSV file for the charts.
// The stop reason rules live in core (StopReasons, TrialStatus) and are unit tested without Spark.
object GoldJob {

  // the last 10 complete start years; the snapshot is from Dec 7, 2026, so 2026 is partial
  // and includes trials with estimated (future) start dates
  val FirstYear = 2016
  val LastYear = 2025

  def main(args: Array[String]): Unit = {
    val dataDir = args.headOption.getOrElse("/opt/spark-data")
    val spark = SparkSession.builder().appName("GoldJob").getOrCreate()

    def silver(name: String): DataFrame = spark.read.parquet(s"$dataDir/silver/$name")
    def write(df: DataFrame, name: String): Unit = {
      df.write.mode("overwrite").parquet(s"$dataDir/gold/$name")
      df.coalesce(1).write.mode("overwrite").option("header", "true").csv(s"$dataDir/gold/csv/$name")
    }

    val trials = silver("oncology_trials").cache()
    val stopReasonOf = udf((reason: String) => StopReasons.classify(reason))

    // 1. Trials by cancer type and start year (question 1)
    val byCancerYear = trials
      .filter(col("start_year").between(FirstYear, LastYear))
      .groupBy("cancer_type", "start_year")
      .agg(count(lit(1)).as("trials"))
      .orderBy("cancer_type", "start_year")

    // 2. Trial status by phase; stopped_pct is the share of ended trials that were terminated or withdrawn (question 2)
    def withStatus(status: String): Column = sum(when(col("overall_status") === status, 1).otherwise(0))
    val statusByPhase = trials
      .groupBy("phase")
      .agg(
        count(lit(1)).as("trials"),
        withStatus("COMPLETED").as("completed"),
        withStatus("TERMINATED").as("terminated"),
        withStatus("WITHDRAWN").as("withdrawn"),
        withStatus("SUSPENDED").as("suspended")
      )
      .withColumn(
        "stopped_pct",
        round(try_divide(lit(100.0) * (col("terminated") + col("withdrawn")),
          col("completed") + col("terminated") + col("withdrawn")), 1)
      )
      .orderBy("phase")

    // 3. Why stopped trials ended, by phase, using the free-text reason sorted into categories (question 2)
    val stopReasons = trials
      .filter(col("overall_status").isin(TrialStatus.Stopped.toSeq: _*))
      .withColumn("reason", stopReasonOf(col("why_stopped")))
      .groupBy("phase", "reason")
      .agg(count(lit(1)).as("trials"))
      .orderBy(col("phase"), col("trials").desc)

    // 4. Enrollment, duration, and number of sites by phase (question 3);
    //    medians, because a few very large trials would pull averages up
    val phaseMetrics = trials
      .filter(col("phase") =!= "Not applicable")
      .groupBy("phase")
      .agg(
        count(lit(1)).as("trials"),
        percentile_approx(col("enrollment"), lit(0.5), lit(10000)).as("median_enrollment"),
        percentile_approx(col("duration_months"), lit(0.5), lit(10000)).as("median_duration_months"),
        percentile_approx(col("site_count"), lit(0.5), lit(10000)).as("median_sites"),
        round(avg("site_count"), 1).as("avg_sites")
      )
      .orderBy("phase")

    // 5. Most common primary endpoint types by cancer type, ranked within each cancer type (question 4)
    val trialsPerCancer = trials.groupBy("cancer_type").agg(count(lit(1)).as("cancer_trials"))
    val endpointsByCancer = silver("primary_endpoints")
      .groupBy("cancer_type", "endpoint_type")
      .agg(countDistinct("nct_id").as("trials"))
      .join(trialsPerCancer, "cancer_type")
      .withColumn("pct_of_trials", round(lit(100.0) * col("trials") / col("cancer_trials"), 1))
      .withColumn("rank", row_number().over(
        Window.partitionBy("cancer_type").orderBy(col("trials").desc, col("endpoint_type"))))
      .orderBy("cancer_type", "rank")

    write(byCancerYear, "trials_by_cancer_year")
    write(statusByPhase, "status_by_phase")
    write(stopReasons, "stop_reasons_by_phase")
    write(phaseMetrics, "phase_metrics")
    write(endpointsByCancer, "endpoints_by_cancer")

    // 6. Reconciliation: every Silver trial is counted once by phase, and the year table adds up
    val totalTrials = trials.count()
    val statusTotal = statusByPhase.agg(sum("trials")).first().getLong(0)
    val inYears = trials.filter(col("start_year").between(FirstYear, LastYear)).count()
    val yearTotal = byCancerYear.agg(sum("trials")).first().getLong(0)
    val checksPass = statusTotal == totalTrials && yearTotal == inYears

    println(s"===== Gold reconciliation =====")
    println(s"Silver trials: $totalTrials, counted in status_by_phase: $statusTotal")
    println(s"Trials starting $FirstYear-$LastYear: $inYears, counted in trials_by_cancer_year: $yearTotal")
    println(s"Checks ${if (checksPass) "passed" else "FAILED"}")

    println("===== Trial status by phase =====")
    statusByPhase.show(false)
    println("===== Why trials stopped (all phases) =====")
    stopReasons.groupBy("reason").agg(sum("trials").as("trials")).orderBy(col("trials").desc).show(false)
    println("===== Enrollment, duration, and sites by phase (medians) =====")
    phaseMetrics.show(false)

    spark.stop()
    if (!checksPass) System.exit(1)
  }
}