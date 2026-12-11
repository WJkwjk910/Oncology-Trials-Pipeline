package org.cscie88c.oncology

import org.scalatest.funsuite.AnyFunSuite

class GoldTest extends AnyFunSuite {

  test("stop reasons are grouped into categories") {
    assert(StopReasons.classify("Slow accrual") == "Low accrual")
    assert(StopReasons.classify("Study was terminated due to lack of funding") == "Funding")
    assert(StopReasons.classify("Terminated due to safety") == "Safety or toxicity")
    assert(StopReasons.classify("Covid19 Pandemia") == "COVID-19")
    assert(StopReasons.classify("Requested by PI") == "Investigator or site")
  }

  test("the first matching category wins, so accrual beats sponsor") {
    assert(StopReasons.classify("Slow enrollment and change in sponsor direction") == "Low accrual")
  }

  test("a reason that denies a safety problem is not counted as safety") {
    assert(StopReasons.classify("Terminated for strategic reasons. The decision was not based on any safety concerns") ==
      "Sponsor or business decision")
    assert(StopReasons.classify("No safety reasons. Low recruitment.") == "Low accrual")
  }

  test("missing and unmatched reasons") {
    assert(StopReasons.classify(null) == "Not given")
    assert(StopReasons.classify("  ") == "Not given")
    assert(StopReasons.classify("withdrawn") == "Other")
  }

  test("stopped trials are terminated or withdrawn, and ended trials also include completed") {
    assert(TrialStatus.Stopped == Set("TERMINATED", "WITHDRAWN"))
    assert(TrialStatus.Ended.contains("COMPLETED") && !TrialStatus.Ended.contains("SUSPENDED"))
  }
}