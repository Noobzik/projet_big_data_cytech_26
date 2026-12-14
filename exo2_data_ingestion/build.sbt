ThisBuild / version      := "0.1.0-SNAPSHOT"
ThisBuild / scalaVersion := "2.13.17"
ThisBuild / organization := "fr.cytech"

val sparkVersion  = "4.2.0"
val hadoopVersion = "3.4.1"   // the Hadoop version shipped with Spark 4.2

lazy val root = (project in file("."))
  .settings(
    name := "exo2_data_ingestion",

    libraryDependencies ++= Seq(
      "org.apache.spark"  %% "spark-core" % sparkVersion  % "provided",
      "org.apache.spark"  %% "spark-sql"  % sparkVersion  % "provided",
      "org.apache.hadoop" %  "hadoop-aws" % hadoopVersion,               // S3A, to reach RustFS
      "org.postgresql"    %  "postgresql" % "42.7.4",                    // JDBC, to reach the warehouse
      "org.scalatest"     %% "scalatest"  % "3.2.19"      % Test
    ),

    // `sbt run` with the "provided" Spark jars on the classpath
    Compile / run := Defaults.runTask(
      Compile / fullClasspath, Compile / run / mainClass, Compile / run / runner
    ).evaluated,

    // Spark needs its own JVM with these flags on Java 17 (for run and test).
    // UTC: trip times have no time zone, a local one would shift them at daylight saving changes.
    fork := true,
    javaOptions ++= Seq(
      "-Duser.timezone=UTC",
      "--add-exports=java.base/sun.nio.ch=ALL-UNNAMED",
      "--add-opens=java.base/java.nio=ALL-UNNAMED",
      "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
      "--add-opens=java.base/java.lang=ALL-UNNAMED",
      "--add-opens=java.base/java.util=ALL-UNNAMED"
    )
  )
