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
// Driver JDBC pour le Data Warehouse PostgreSQL (branche 2)
libraryDependencies += "org.postgresql" % "postgresql" % "42.7.8"
// Tests unitaires
libraryDependencies += "org.scalatest" %% "scalatest" % "3.2.19" % Test

// Spark sur Java 17+ : ouvre les modules internes du JDK (équivalent du --add-exports demandé dans le sujet)
fork := true
run / javaOptions ++= Seq(
  "-Xmx4g",
  "-Duser.timezone=UTC",
  "--add-exports=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/java.nio=ALL-UNNAMED",
  "--add-opens=java.base/java.lang=ALL-UNNAMED",
  "--add-opens=java.base/java.lang.invoke=ALL-UNNAMED",
  "--add-opens=java.base/java.util=ALL-UNNAMED"
)
Test / javaOptions ++= (run / javaOptions).value
Test / parallelExecution := false
