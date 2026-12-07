package org.cscie88c.oncology

import org.scalatest.funsuite.AnyFunSuite

class DqTest extends AnyFunSuite {

  test("a check with no failures passes") {
    assert(Dq.evaluate("studies", "null_nct_id", "critical", 0L, 100L).status == "pass")
  }

  test("a failed critical check is critical") {
    assert(Dq.evaluate("studies", "null_nct_id", "critical", 3L, 100L).status == "critical")
  }

  test("a failed warning check is only a warning") {
    assert(Dq.evaluate("studies", "unparsed_int:enrollment", "warning", 3L, 100L).status == "warning")
  }

  test("missingColumns lists expected columns absent from the header") {
    assert(Dq.missingColumns(Seq("nct_id", "phase"), Seq("nct_id")) == Seq("phase"))
  }

  test("hasCritical is true only when a critical check failed") {
    val ok   = Dq.evaluate("t", "a", "critical", 0L, 1L)
    val warn = Dq.evaluate("t", "b", "warning", 1L, 1L)
    val bad  = Dq.evaluate("t", "c", "critical", 1L, 1L)
    assert(!Dq.hasCritical(Seq(ok, warn)))
    assert(Dq.hasCritical(Seq(ok, bad)))
  }
}