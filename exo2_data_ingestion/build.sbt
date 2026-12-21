
ThisBuild / version := "0.1.0-SNAPSHOT"
ThisBuild / scalaVersion := "2.13.18"

val sparkVersion = "3.5.4"
val hadoopVersion = "3.3.4"

lazy val root = (project in file("."))
  .settings(
    name := "spark_data_integration",
    libraryDependencies ++= Seq(
      "org.apache.spark" %% "spark-core" % sparkVersion % "provided",
      "org.apache.spark" %% "spark-sql"  % sparkVersion % "provided",

      "org.apache.hadoop" % "hadoop-aws" % hadoopVersion,

      "org.postgresql" % "postgresql" % "42.7.4",

      "org.scalatest" %% "scalatest" % "3.2.19" % Test
    ),
    Test / fork := true,
    Test / javaOptions ++= Seq(
      "--add-exports=java.base/sun.nio.ch=ALL-UNNAMED",
      "-Xmx1g"
    )
  )