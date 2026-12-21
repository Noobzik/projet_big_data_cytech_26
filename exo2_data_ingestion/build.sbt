ThisBuild / version := "0.1.0-SNAPSHOT"

ThisBuild / scalaVersion := "2.13.18"

lazy val root = (project in file("."))
    .settings(
        name := "exo2_data_ingestion"
    )

libraryDependencies ++= Seq(
    "org.apache.spark" %% "spark-core" % "4.2.0",
    "org.apache.spark" %% "spark-sql" % "4.2.0",
    "org.apache.spark" %% "spark-hadoop-cloud" % "4.2.0",
    "org.postgresql" % "postgresql" % "42.7.8",
    "org.slf4j" % "slf4j-simple" % "1.7.36"
)
