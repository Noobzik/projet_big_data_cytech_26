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
    name := "ex01_data_retrieval"
  )

// https://mvnrepository.com/artifact/org.apache.spark/spark-core
libraryDependencies += "org.apache.spark" %% "spark-core" % configProjet.getProperty("SPARK_VERSION")
// https://mvnrepository.com/artifact/org.apache.spark/spark-sql
libraryDependencies += "org.apache.spark" %% "spark-sql" % configProjet.getProperty("SPARK_VERSION")
// Source: https://mvnrepository.com/artifact/org.apache.spark/spark-hadoop-cloud
libraryDependencies += "org.apache.spark" %% "spark-hadoop-cloud" % configProjet.getProperty("SPARK_VERSION")
run / fork := true
run / javaOptions ++= Seq(
  "--add-opens=java.base/java.lang=ALL-UNNAMED",
  "--add-opens=java.base/java.nio=ALL-UNNAMED",
  "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/java.util=ALL-UNNAMED",
  "--add-opens=java.base/java.lang.invoke=ALL-UNNAMED"
)
