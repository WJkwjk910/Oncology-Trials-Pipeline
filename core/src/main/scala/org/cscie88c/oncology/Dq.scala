package org.cscie88c.oncology

// One data quality result row: which table, which check, and whether it passed
final case class DqResult(
  table: String,
  check: String,
  severity: String,
  failedCount: Long,
  totalRows: Long,
  status: String
)

// Pure functions for data quality, with no Spark, so they can be unit tested directly
object Dq {

  // pass when nothing failed; otherwise the status is the check's severity
  def evaluate(table: String, check: String, severity: String, failedCount: Long, totalRows: Long): DqResult = {
    val status =
      if (failedCount == 0L) "pass"
      else if (severity == "critical") "critical"
      else "warning"
    DqResult(table, check, severity, failedCount, totalRows, status)
  }

  // expected columns that are not in the file's header
  def missingColumns(expected: Seq[String], actual: Seq[String]): Seq[String] =
    expected.filterNot(actual.toSet)

  // true when any check failed at critical severity, which stops the job
  def hasCritical(results: Seq[DqResult]): Boolean =
    results.exists(_.status == "critical")
}