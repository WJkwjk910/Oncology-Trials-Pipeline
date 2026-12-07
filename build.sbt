ThisBuild / organization := "org.cscie88c"
ThisBuild / scalaVersion := "2.13.16"
ThisBuild / version := "0.1.0-SNAPSHOT"

val circeVersion = "0.13.0"
val catsVersion = "2.2.0"

lazy val scalaTest = Seq(
  "org.scalatest" %% "scalatest" % "3.2.19" % Test,
  "org.scalatestplus" %% "scalacheck-1-18" % "3.2.19.0" % Test
)

lazy val commonDependencies = Seq(
  "org.typelevel" %% "cats-core" % catsVersion,
  // JSON, used to build Claude API requests and read its answers
  "io.circe" %% "circe-core" % circeVersion,
  "io.circe" %% "circe-generic" % circeVersion,
  "io.circe" %% "circe-parser" % circeVersion,
  "com.typesafe.scala-logging" %% "scala-logging" % "3.9.2",
  "ch.qos.logback" % "logback-classic" % "1.2.3"
)

lazy val commonSettings = Seq(
  scalaVersion := "2.13.16",
  semanticdbEnabled := true,
  semanticdbVersion := scalafixSemanticdb.revision,
  scalacOptions ++= Seq("-feature", "-deprecation", "-unchecked", "-Wunused", "-Wunused:imports", "-Yrangepos"),
  Compile / run / fork := true,
  // needed to run Spark with Java 17
  run / javaOptions ++= Seq(
    "--add-exports=java.base/sun.nio.ch=ALL-UNNAMED",
    "--add-opens=java.base/java.util=ALL-UNNAMED",
    "--add-opens=java.base/java.lang=ALL-UNNAMED",
    "--add-opens=java.base/java.lang.invoke=ALL-UNNAMED"
  ),
  libraryDependencies ++= commonDependencies,
  libraryDependencies ++= scalaTest
)

// Pure Scala logic (parsing, filtering, checking), tested without Spark
lazy val core = project.in(file("core")).settings(commonSettings)

// Spark jobs: BronzeJob, SilverJob, GoldJob, IndexJob, DraftJob
lazy val spark = project.in(file("spark")).settings(commonSettings).dependsOn(core)

lazy val root = (project in file("."))
  .aggregate(core, spark)
  .settings(commonSettings, name := "oncology-protocol-assistant")

Test / parallelExecution := false
Test / logBuffered := true
