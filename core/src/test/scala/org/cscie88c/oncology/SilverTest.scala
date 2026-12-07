package org.cscie88c.oncology

import org.scalatest.funsuite.AnyFunSuite

class SilverTest extends AnyFunSuite {

  test("phases are normalized and NA or null become Not applicable") {
    assert(Phases.normalize("PHASE1/PHASE2") == "Phase 1/2")
    assert(Phases.normalize("EARLY_PHASE1") == "Early Phase 1")
    assert(Phases.normalize("NA") == "Not applicable")
    assert(Phases.normalize(null) == "Not applicable")
  }

  test("specific cancer keywords win over general ones") {
    val rules = CancerTypes.loadRules()
    assert(CancerTypes.classify(Seq("neoplasms", "carcinoma, non-small-cell lung"), rules) == "Lung")
    assert(CancerTypes.classify(Seq("precursor cell lymphoblastic leukemia-lymphoma"), rules) == "Leukemia")
    assert(CancerTypes.classify(Seq("squamous cell carcinoma of head and neck"), rules) == "Head and neck")
    assert(CancerTypes.classify(Seq("neoplasms", "recurrence"), rules) == "Other")
  }

  test("criteria are split on ~ into numbered inclusion and exclusion lines") {
    val text = "Inclusion Criteria:~* Age 18 or older~* ECOG 0-1~Exclusion Criteria:~* Prior chemotherapy"
    assert(Criteria.split(text) == Seq(
      CriteriaLine("exclusion", 1, "Prior chemotherapy"),
      CriteriaLine("inclusion", 1, "Age 18 or older"),
      CriteriaLine("inclusion", 2, "ECOG 0-1")
    ))
  }

  test("empty and NA sections are dropped, text on the header line is kept") {
    val text = "Inclusion Criteria: Adults with stage IV melanoma~Exclusion Criteria: NA"
    assert(Criteria.split(text) == Seq(CriteriaLine("inclusion", 1, "Adults with stage IV melanoma")))
    assert(Criteria.split(null).isEmpty)
  }

  test("numbered bullets are removed") {
    assert(Criteria.clean("1. Measurable disease per RECIST 1.1") == "Measurable disease per RECIST 1.1")
    assert(Criteria.clean("a) Life expectancy over 3 months") == "Life expectancy over 3 months")
  }

  test("primary endpoints are tagged by type") {
    assert(Endpoints.classify("Progression-free survival (PFS)") == "Progression free survival or time to progression")
    assert(Endpoints.classify("Time to progression (TTP)") == "Progression free survival or time to progression")
    assert(Endpoints.classify("Disease-free survival") == "Event or disease free survival")
    assert(Endpoints.classify("OS") == "Overall survival")
    assert(Endpoints.classify("Recommended phase 2 dose (RP2D)") == "Safety and dose finding")
    assert(Endpoints.classify("Disease control rate (DCR)") == "Response rate")
    assert(Endpoints.classify("Recruitment rate") == "Feasibility")
    assert(Endpoints.classify("Overall Survival") == "Overall survival")
    assert(Endpoints.classify("Number of participants with dose limiting toxicities") == "Safety and dose finding")
    assert(Endpoints.classify("Objective response rate (ORR)") == "Response rate")
    assert(Endpoints.classify("Change in tumor size") == "Other")
  }

  test("short keywords only match whole words") {
    assert(Endpoints.classify("Authorization of sauce") == "Other")
  }

  test("header variants and escaped bullets are handled") {
    val text = "* INCLUSION CRITERIA:~1\\. Stage III or IV disease~Key Exclusion Criteria:~(1) Pregnancy"
    assert(Criteria.split(text) == Seq(
      CriteriaLine("exclusion", 1, "Pregnancy"),
      CriteriaLine("inclusion", 1, "Stage III or IV disease")
    ))
    assert(Criteria.header("Non-inclusion criteria:").map(_._1).contains("exclusion"))
    assert(Criteria.header("Patients must meet the inclusion criteria below").isEmpty)
  }

  test("lines before any header are unspecified") {
    assert(Criteria.split("DISEASE CHARACTERISTICS:~Histologically confirmed lymphoma").map(_.section).distinct == Seq("unspecified"))
  }

  test("trials need a cancer term, not only a term filed under Neoplasms") {
    assert(CancerTypes.isCancer(Seq("neoplasms", "pain")))
    assert(CancerTypes.isCancer(Seq("nasopharyngeal carcinoma")))
    assert(!CancerTypes.isCancer(Seq("polycystic ovary syndrome")))
    assert(!CancerTypes.isCancer(Seq("myasthenia gravis", "leiomyoma")))
  }
}
