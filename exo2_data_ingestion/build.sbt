// Lancer sbt depuis le dossier de l'exercice.
val configProjet = {
  val p = new java.util.Properties()
  val in = new java.io.FileInputStream(file("../.env"))
  try p.load(in) finally in.close()
  p
}

ThisBuild / version := configProjet.getProperty("APP_VERSION")
ThisBuild / scalaVersion := configProjet.getProperty("SCALA_VERSION")

Compile / unmanagedSourceDirectories += baseDirectory.value.getParentFile / "config"

lazy val root = (project in file("."))
  .settings(
    name := "exo2_data_ingestion"
  )

// https://mvnrepository.com/artifact/org.apache.spark/spark-core
libraryDependencies += "org.apache.spark" %% "spark-core" % configProjet.getProperty("SPARK_VERSION")
// https://mvnrepository.com/artifact/org.apache.spark/spark-sql
libraryDependencies += "org.apache.spark" %% "spark-sql" % configProjet.getProperty("SPARK_VERSION")
// Source: https://mvnrepository.com/artifact/org.apache.spark/spark-hadoop-cloud
libraryDependencies += "org.apache.spark" %% "spark-hadoop-cloud" % configProjet.getProperty("SPARK_VERSION")
// https://mvnrepository.com/artifact/org.postgresql/postgresql
libraryDependencies += "org.postgresql" % "postgresql" % configProjet.getProperty("POSTGRES_JDBC_VERSION")
// https://mvnrepository.com/artifact/org.scalatest/scalatest
libraryDependencies += "org.scalatest" %% "scalatest" % configProjet.getProperty("SCALATEST_VERSION") % Test

val ouverturesJava = Seq(
  "--add-opens=java.base/java.lang=ALL-UNNAMED",
  "--add-opens=java.base/java.nio=ALL-UNNAMED",
  "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/java.util=ALL-UNNAMED",
  "--add-opens=java.base/java.lang.invoke=ALL-UNNAMED",
  // Conversion des dates Spark en java.sql.Date (écriture de dim_date par JDBC)
  "--add-opens=java.base/sun.util.calendar=ALL-UNNAMED"
)
run / fork := true
run / javaOptions ++= ouverturesJava
Test / fork := true
Test / javaOptions ++= ouverturesJava
