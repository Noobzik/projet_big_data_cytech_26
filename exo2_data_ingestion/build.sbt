ThisBuild / version := "0.1.0-SNAPSHOT"

ThisBuild / scalaVersion := "2.13.18"

// Options Java nécessaires à Spark (accès internes), fuseau UTC pour que
// les horaires des courses ne soient pas décalés à l'écriture dans Postgres
val sparkJavaOptions = Seq(
  "-Duser.timezone=UTC",
  "-XX:+IgnoreUnrecognizedVMOptions",
  "--add-exports=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/java.lang=ALL-UNNAMED",
  "--add-opens=java.base/java.lang.invoke=ALL-UNNAMED",
  "--add-opens=java.base/java.lang.reflect=ALL-UNNAMED",
  "--add-opens=java.base/java.io=ALL-UNNAMED",
  "--add-opens=java.base/java.net=ALL-UNNAMED",
  "--add-opens=java.base/java.nio=ALL-UNNAMED",
  "--add-opens=java.base/java.util=ALL-UNNAMED",
  "--add-opens=java.base/java.util.concurrent=ALL-UNNAMED",
  "--add-opens=java.base/java.util.concurrent.atomic=ALL-UNNAMED",
  "--add-opens=java.base/jdk.internal.ref=ALL-UNNAMED",
  "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/sun.nio.cs=ALL-UNNAMED",
  "--add-opens=java.base/sun.security.action=ALL-UNNAMED",
  "--add-opens=java.base/sun.util.calendar=ALL-UNNAMED"
)

lazy val root = (project in file("."))
  .settings(
    name := "exo2_data_ingestion",
    run / fork := true,
    run / javaOptions ++= sparkJavaOptions,
    Test / fork := true,
    Test / javaOptions ++= sparkJavaOptions
  )

libraryDependencies += "org.apache.spark" %% "spark-core" % "4.2.0"
libraryDependencies += "org.apache.spark" %% "spark-sql" % "4.2.0"
libraryDependencies += "org.apache.spark" %% "spark-hadoop-cloud" % "4.2.0"
// Pilote JDBC pour écrire dans PostgreSQL
libraryDependencies += "org.postgresql" % "postgresql" % "42.7.4"
// Tests unitaires
libraryDependencies += "org.scalatest" %% "scalatest" % "3.2.19" % Test
