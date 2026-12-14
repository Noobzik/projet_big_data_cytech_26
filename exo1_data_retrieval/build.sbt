// Spark 4.x => Scala 2.13 + Java 17 (JDK 17 LTS is the safe choice; do NOT use 8/11 with Spark 4)
ThisBuild / version := "0.1.0-SNAPSHOT"
ThisBuild / scalaVersion := "2.13.17"
ThisBuild / organization := "fr.cytech"

val sparkVersion  = "4.2.0"   // version used in the course (CM3)
val hadoopVersion = "3.4.1"   // must match the hadoop-client jars shipped with Spark

lazy val root = (project in file("."))
  .settings(
    name := "ex01_data_retrieval",
    libraryDependencies ++= Seq(
      "org.apache.spark" %% "spark-core" % sparkVersion % "provided",
      "org.apache.spark" %% "spark-sql"  % sparkVersion % "provided",
      // S3A connector to talk to RustFS
      "org.apache.hadoop" % "hadoop-aws" % hadoopVersion,
      // JDBC driver for the PostgreSQL Data Warehouse
      "org.postgresql" % "postgresql" % "42.7.4",
      "org.scalatest" %% "scalatest" % "3.2.19" % Test
    ),
    // "provided" deps must still be on the classpath for sbt run
    Compile / run := Defaults.runTask(
      Compile / fullClasspath, Compile / run / mainClass, Compile / run / runner
    ).evaluated,
    // Run in a separate JVM with the flags Spark needs on Java 17
    fork := true,
    javaOptions ++= Seq(
      "--add-exports=java.base/sun.nio.ch=ALL-UNNAMED",
      "--add-opens=java.base/java.nio=ALL-UNNAMED",
      "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
      "--add-opens=java.base/java.lang=ALL-UNNAMED",
      "--add-opens=java.base/java.util=ALL-UNNAMED"
    ),
    Test / fork := true
  )
