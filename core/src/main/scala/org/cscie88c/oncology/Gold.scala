package org.cscie88c.oncology

// Gold rules: pure Scala functions used by GoldJob, unit tested without Spark.

object TrialStatus {
  // trials that ended early; SUSPENDED trials are only paused and may restart
  val Stopped: Set[String] = Set("TERMINATED", "WITHDRAWN")
  // trials that are no longer running, used as the denominator for the stop rate
  val Ended: Set[String] = Stopped + "COMPLETED"
}

object StopReasons {
  // categories checked in order; the first one whose keywords appear in the reason wins,
  // so a reason such as "slow enrollment and change in sponsor direction" counts as low accrual
  private val rules: Seq[(String, Seq[String])] = Seq(
    "COVID-19" -> Seq("covid", "pandemic", "coronavirus"),
    "Low accrual" -> Seq("accru", "enrol", "recruit", "lack of patients", "lack of participants", "no patients", "no participants"),
    "Funding" -> Seq("fund", "budget", "financ"),
    "Sponsor or business decision" -> Seq("sponsor", "business", "strateg", "company", "portfolio", "pipeline", "commercial"),
    "Efficacy or futility" -> Seq("efficacy", "futil", "lack of benefit", "lack of activity", "lack of response", "did not show", "interim analysis", "no benefit"),
    "Safety or toxicity" -> Seq("safety", "toxic", "adverse", "death"),
    "Investigator or site" -> Seq("investigator", " pi ", "staff", "left the institution", " site"),
    "Drug supply" -> Seq("supply", "manufactur")
  )

  // phrases that deny a safety problem, such as "not driven by safety concerns" or "no safety reasons"
  private val NotSafety = """\b(?:no|not)\b[^.;]{0,40}?\bsafety\b""".r

  /** A free-text why_stopped reason as one category; a missing reason is "Not given". */
  def classify(reason: String): String =
    Option(reason).map(_.trim.toLowerCase).filter(_.nonEmpty) match {
      case None => "Not given"
      case Some(text) =>
        val cleaned = " " + NotSafety.replaceAllIn(text, " ").replaceAll("[^a-z0-9 ]", " ") + " "
        rules
          .collectFirst { case (category, keywords) if keywords.exists(cleaned.contains) => category }
          .getOrElse("Other")
    }
}