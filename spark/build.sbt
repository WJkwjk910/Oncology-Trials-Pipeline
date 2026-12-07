name := "spark"

libraryDependencies ++= Seq(
  "org.apache.spark" %% "spark-core"  % "4.0.2" % Provided,
  "org.apache.spark" %% "spark-sql"   % "4.0.2" % Provided,
  "org.apache.spark" %% "spark-mllib" % "4.0.2" % Provided
)

// Each job (BronzeJob, SilverJob, ...) is chosen with spark-submit --class
assembly / assemblyJarName := "OncologyPipeline.jar"
assembly / test := {}
assembly / assemblyMergeStrategy := {
  case PathList("META-INF", xs @ _*) => MergeStrategy.discard
  case "application.conf"            => MergeStrategy.concat
  case x =>
    val oldStrategy = (assembly / assemblyMergeStrategy).value
    oldStrategy(x)
}
assembly / assemblyShadeRules := Seq(
  ShadeRule.rename("shapeless.**" -> "shadeshapeless.@1").inAll
)
