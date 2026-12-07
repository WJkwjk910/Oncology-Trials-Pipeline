package org.cscie88c.oncology

import scala.io.Source

final case class CriteriaLine(section: String, lineNo: Int, text: String)

object Phases {
  private val labels = Map(
    "EARLY_PHASE1" -> "Early Phase 1",
    "PHASE1" -> "Phase 1",
    "PHASE1/PHASE2" -> "Phase 1/2",
    "PHASE2" -> "Phase 2",
    "PHASE2/PHASE3" -> "Phase 2/3",
    "PHASE3" -> "Phase 3",
    "PHASE4" -> "Phase 4"
  )

  /** AACT phase code to a readable label. NA, null, and unknown codes become "Not applicable". */
  def normalize(raw: String): String =
    Option(raw).map(_.trim.toUpperCase).flatMap(labels.get).getOrElse("Not applicable")
}

object CancerTypes {

  /** Rules are (keyword, cancer type), checked in order, so specific keywords come first. */
  def loadRules(resource: String = "cancer_types.csv"): Seq[(String, String)] = {
    val src = Source.fromResource(resource)
    try
      src.getLines().drop(1).map(_.trim).filter(_.nonEmpty).map { line =>
        val Array(keyword, cancerType) = line.split(",", 2).map(_.trim)
        (keyword.toLowerCase, cancerType)
      }.toVector
    finally src.close()
  }

  // Words that mark a MeSH term as a cancer. The Neoplasms branch of MeSH also holds cysts (for example
  // polycystic ovary syndrome), paraneoplastic conditions (myasthenia gravis), and benign growths (leiomyoma),
  // so a trial must also have at least one of its own terms that names a cancer.
  private val cancerWords = Seq("neoplas", "cancer", "carcinoma", "tumor", "tumour", "sarcoma", "lymphoma",
    "leukemia", "melanoma", "myeloma", "glioma", "blastoma", "mesothelioma", "metasta", "myelodysplastic", "hodgkin")

  def isCancer(meshTerms: Seq[String]): Boolean =
    meshTerms.filter(_ != null).map(_.toLowerCase).exists(t => cancerWords.exists(t.contains))

  /** The first rule that matches any of a trial's MeSH terms decides its cancer type. */
  def classify(meshTerms: Seq[String], rules: Seq[(String, String)]): String = {
    val terms = meshTerms.filter(_ != null).map(_.toLowerCase)
    rules
      .collectFirst { case (keyword, cancerType) if terms.exists(_.contains(keyword)) => cancerType }
      .getOrElse("Other")
  }
}

object Criteria {
  // Bullets seen in AACT: "* ", "- ", "• ", "1. ", "1\\. ", "(1) ", "a) ", "ii. "
  private val Bullet = """^(?:\\?[*\-•]|\(?\d{1,2}\\?[.)]|[a-zA-Z]\\?[.)]|[ivxIVX]{1,4}\\?[.)])\s+""".r
  // Headers seen in AACT: "Inclusion Criteria:", "Key Exclusion Criteria:", "Inclusion criteria for patients:", "Exclusion:"
  private val HeaderWithColon = """^(?:[a-z]+ ){0,2}(non-inclusion|inclusion|exclusion)(?: criteria)?(?: for [a-z ]+)?\s*:.*$""".r
  private val HeaderAlone = """^(?:[a-z]+ ){0,2}(non-inclusion|inclusion|exclusion)(?: criteria)?$""".r
  private val Empty = Set("", "na", "n/a", "none", "none.", "not applicable")

  def clean(line: String): String = Bullet.replaceFirstIn(line.trim, "").trim

  private def section(word: String): String = if (word == "inclusion") "inclusion" else "exclusion"

  /** If a line is a section header, returns the section and any text after the colon. */
  def header(line: String): Option[(String, String)] = {
    val cleaned = clean(line)
    cleaned.toLowerCase match {
      case HeaderWithColon(word) => Some(section(word) -> cleaned.drop(cleaned.indexOf(':') + 1).trim)
      case HeaderAlone(word)     => Some(section(word) -> "")
      case _                     => None
    }
  }

  /** Splits AACT criteria text on ~ into numbered inclusion and exclusion lines.
    * Lines before any header are marked "unspecified". Empty or NA lines are dropped.
    */
  def split(text: String): Seq[CriteriaLine] = {
    if (text == null) return Seq.empty
    val (_, lines) = text.split("~").foldLeft(("unspecified", Vector.empty[(String, String)])) {
      case ((current, acc), raw) =>
        header(raw) match {
          case Some((newSection, rest)) => (newSection, acc :+ (newSection -> rest))
          case None                     => (current, acc :+ (current -> clean(raw)))
        }
    }
    lines
      .filterNot { case (_, t) => Empty.contains(t.toLowerCase) || t.length < 3 }
      .groupBy(_._1).toSeq
      .flatMap { case (sec, ls) => ls.zipWithIndex.map { case ((_, t), i) => CriteriaLine(sec, i + 1, t) } }
      .sortBy(l => (l.section, l.lineNo))
  }
}

object Endpoints {
  // Checked in order, so the more specific survival types come before plain "survival".
  // Words of 4 letters or fewer (os, pcr, ttp) must match as whole words.
  private val rules: Seq[(String, Seq[String])] = Seq(
    "Progression free survival or time to progression" -> Seq("progression free survival", "progression-free survival",
      "pfs", "time to progression", "time to disease progression", "ttp", "time to treatment failure"),
    "Event or disease free survival" -> Seq("disease free survival", "disease-free survival", "event free survival",
      "event-free survival", "relapse free survival", "relapse-free survival", "recurrence free", "recurrence-free",
      "dfs", "efs", "rfs"),
    "Overall survival" -> Seq("overall survival", "os", "survival"),
    "Response rate" -> Seq("response", "remission", "orr", "pcr", "disease control", "dcr", "clinical benefit", "cbr", "dor"),
    "Safety and dose finding" -> Seq("adverse event", "toxicit", "dose limiting", "dose-limiting", "maximum tolerated",
      "recommended phase 2 dose", "recommended phase ii dose", "rp2d", "safety", "dlt", "mtd"),
    "Pharmacokinetics" -> Seq("pharmacokinetic", "cmax", "auc", "plasma concentration"),
    "Surgical outcome and local control" -> Seq("r0 resection", "resection rate", "postoperative complication",
      "surgical complication", "local control"),
    "Feasibility" -> Seq("feasibility", "recruitment rate", "accrual", "retention", "acceptability", "adherence", "compliance"),
    "Diagnostic accuracy" -> Seq("diagnostic accuracy", "detection rate", "sensitivity", "specificity"),
    "Quality of life and symptoms" -> Seq("quality of life", "qol", "patient reported", "patient-reported", "fatigue",
      "anxiety", "depression", "distress", "stress", "pain", "satisfaction")
  )

  private def hasWord(text: String, word: String): Boolean =
    if (word.length <= 4) s"\\b${java.util.regex.Pattern.quote(word)}\\b".r.findFirstIn(text).isDefined
    else text.contains(word)

  /** Tags a primary outcome measure with an endpoint type. The first matching rule wins. */
  def classify(measure: String): String = {
    val m = Option(measure).getOrElse("").toLowerCase
    rules.collectFirst { case (label, words) if words.exists(hasWord(m, _)) => label }.getOrElse("Other")
  }
}
