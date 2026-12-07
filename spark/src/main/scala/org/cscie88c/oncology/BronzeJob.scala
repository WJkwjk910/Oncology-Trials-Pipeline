package org.cscie88c.oncology

import org.apache.spark.sql.{Column, DataFrame, Row, SparkSession}
import org.apache.spark.sql.functions._

// Bronze: read the 8 AACT tables, check them, and write typed Parquet copies.
// No rows are dropped or changed here; cleaning happens in Silver.
object BronzeJob {

  // The columns each table must have, and the type each column is cast to.
  // Files are read as text first, then cast, so a value that cannot be parsed becomes null and is counted.
  val tables: Seq[(String, Seq[(String, String)])] = Seq(
    "studies" -> Seq(
      "nct_id" -> "string", "study_type" -> "string", "overall_status" -> "string",
      "phase" -> "string", "enrollment" -> "int", "enrollment_type" -> "string",
      "start_date" -> "date", "primary_completion_date" -> "date", "completion_date" -> "date",
      "why_stopped" -> "string", "brief_title" -> "string", "source_class" -> "string"
    ),
    "eligibilities" -> Seq(
      "nct_id" -> "string", "gender" -> "string", "minimum_age" -> "string",
      "maximum_age" -> "string", "healthy_volunteers" -> "boolean", "criteria" -> "string"
    ),
    "conditions" -> Seq("id" -> "long", "nct_id" -> "string", "name" -> "string", "downcase_name" -> "string"),
    "browse_conditions" -> Seq(
      "id" -> "long", "nct_id" -> "string", "mesh_term" -> "string",
      "downcase_mesh_term" -> "string", "mesh_type" -> "string"
    ),
    "interventions" -> Seq("id" -> "long", "nct_id" -> "string", "intervention_type" -> "string", "name" -> "string"),
    "design_outcomes" -> Seq(
      "id" -> "long", "nct_id" -> "string", "outcome_type" -> "string",
      "measure" -> "string", "time_frame" -> "string"
    ),
    "facilities" -> Seq("id" -> "long", "nct_id" -> "string", "status" -> "string", "city" -> "string", "country" -> "string"),
    "calculated_values" -> Seq(
      "nct_id" -> "string", "number_of_facilities" -> "int", "actual_duration" -> "int",
      "were_results_reported" -> "boolean", "number_of_primary_outcomes_to_measure" -> "int"
    )
  )

  // Tables that must have exactly one row per trial
  val oneRowPerTrial: Set[String] = Set("studies", "eligibilities", "calculated_values")

  // AACT files: pipe separated, header row, long text wrapped in double quotes
  def readRaw(spark: SparkSession, dataDir: String, table: String): DataFrame =
    spark.read
      .option("header", "true")
      .option("sep", "|")
      .option("quote", "\"")
      .option("escape", "\"")
      .csv(s"$dataDir/raw/$table.txt")

  // read a count from an aggregate row; an empty table gives null, which means 0
  def countOf(row: Row, name: String): Long =
    Option(row.getAs[Any](name)).map(_.toString.toLong).getOrElse(0L)

  def processTable(spark: SparkSession, dataDir: String, table: String, cols: Seq[(String, String)]): Seq[DqResult] = {
    val raw = readRaw(spark, dataDir, table)
    val missing = Dq.missingColumns(cols.map(_._1), raw.columns.toSeq)

    if (missing.nonEmpty) {
      println(s"[$table] missing columns: ${missing.mkString(", ")}")
      Seq(Dq.evaluate(table, "missing_columns", "critical", missing.size.toLong, 0L))
    } else {
      val castCols = cols.filter(_._2 != "string")

      // one pass over the file computes every count
      val exprs: Seq[Column] = Seq(
        count(lit(1)).as("total"),
        sum(when(col("nct_id").isNull, 1).otherwise(0)).as("null_nct_id"),
        countDistinct(col("nct_id")).as("distinct_nct_id")
      ) ++ castCols.map { case (c, t) =>
        sum(when(col(c).isNotNull && trim(col(c)) =!= "" && col(c).cast(t).isNull, 1).otherwise(0)).as(s"bad_$c")
      }
      val stats = raw.agg(exprs.head, exprs.tail: _*).head()

      val total = countOf(stats, "total")
      val nullIds = countOf(stats, "null_nct_id")
      val duplicates = (total - nullIds) - countOf(stats, "distinct_nct_id")

      val base = Seq(
        Dq.evaluate(table, "empty_table", "critical", if (total == 0L) 1L else 0L, total),
        Dq.evaluate(table, "null_nct_id", "critical", nullIds, total)
      )
      val dupCheck =
        if (oneRowPerTrial(table)) Seq(Dq.evaluate(table, "duplicate_nct_id", "critical", duplicates, total))
        else Seq.empty
      val castChecks = castCols.map { case (c, t) =>
        Dq.evaluate(table, s"unparsed_$t:$c", "warning", countOf(stats, s"bad_$c"), total)
      }

      // write the typed copy; every source row is kept
      raw
        .select(cols.map { case (c, t) => col(c).cast(t).as(c) }: _*)
        .write.mode("overwrite")
        .parquet(s"$dataDir/bronze/$table")

      println(s"[$table] $total rows written to bronze/$table")
      base ++ dupCheck ++ castChecks
    }
  }

  def main(args: Array[String]): Unit = {
    val dataDir = args.headOption.getOrElse("/opt/spark-data")
    val spark = SparkSession.builder().appName("BronzeJob").getOrCreate()
    import spark.implicits._

    val results = tables.flatMap { case (table, cols) => processTable(spark, dataDir, table, cols) }
    val summary = results.toDF()

    println("===== Bronze data quality summary =====")
    summary.show(100, truncate = false)
    summary.coalesce(1).write.mode("overwrite").parquet(s"$dataDir/bronze/dq_summary")

    val critical = Dq.hasCritical(results)
    spark.stop()
    if (critical) {
      println("A critical check failed. Stopping with exit code 1.")
      System.exit(1)
    }
  }
}