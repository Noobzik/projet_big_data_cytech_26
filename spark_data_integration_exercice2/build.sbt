ThisBuild / scalaVersion := "2.13.12"
ThisBuild / organization := "fr.cytech"
ThisBuild / version      := "0.1.0"

val sparkVersion = "3.5.8"

lazy val root = (project in file("."))
  .settings(
    name := "spark-data-integration-exercice2",
    libraryDependencies ++= Seq(
      "org.apache.spark"  %% "spark-sql"  % sparkVersion,
      "org.apache.hadoop" %  "hadoop-aws" % "3.3.4",
      "org.postgresql"    %  "postgresql" % "42.7.4",
      "org.scalatest"     %% "scalatest"  % "3.2.19" % Test
    ),
    // Spark tourne dans une JVM séparée, avec les options nécessaires pour Java 17
    fork := true,
    outputStrategy := Some(StdoutOutput),
    javaOptions ++= Seq(
      "-Xmx2g",
      "-Duser.timezone=UTC",
      "-XX:+IgnoreUnrecognizedVMOptions",
      "--add-opens=java.base/java.lang=ALL-UNNAMED",
      "--add-opens=java.base/java.lang.invoke=ALL-UNNAMED",
      "--add-opens=java.base/java.lang.reflect=ALL-UNNAMED",
      "--add-opens=java.base/java.io=ALL-UNNAMED",
      "--add-opens=java.base/java.net=ALL-UNNAMED",
      "--add-opens=java.base/java.nio=ALL-UNNAMED",
      "--add-opens=java.base/java.util=ALL-UNNAMED",
      "--add-opens=java.base/java.util.concurrent=ALL-UNNAMED",
      "--add-opens=java.base/java.util.concurrent.atomic=ALL-UNNAMED",
      "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
      "--add-opens=java.base/sun.nio.cs=ALL-UNNAMED",
      "--add-opens=java.base/sun.security.action=ALL-UNNAMED",
      "--add-opens=java.base/sun.util.calendar=ALL-UNNAMED"
    )
  )
