ThisBuild / version := "0.1.0-SNAPSHOT"

ThisBuild / scalaVersion := "2.13.18"

lazy val root = (project in file("."))
  .settings(
    name := "exo2_data_ingestion"
  )

// https://mvnrepository.com/artifact/org.apache.spark/spark-core
libraryDependencies += "org.apache.spark" %% "spark-core" % "4.2.0"
// https://mvnrepository.com/artifact/org.apache.spark/spark-sql
libraryDependencies += "org.apache.spark" %% "spark-sql" % "4.2.0"
// Source: https://mvnrepository.com/artifact/org.apache.spark/spark-hadoop-cloud
libraryDependencies += "org.apache.spark" %% "spark-hadoop-cloud" % "4.2.0"

libraryDependencies += "org.postgresql" % "postgresql" % "42.7.14"
libraryDependencies += "org.scalatest" %% "scalatest" % "3.2.19" % Test

Test / fork := true
Test / parallelExecution := false
Test / javaOptions ++= (Compile / run / javaOptions).value
// Tester aussi le JDBC avec un fuseau JVM différent du fuseau technique Spark (UTC).
Test / javaOptions += "-Duser.timezone=Europe/Paris"
