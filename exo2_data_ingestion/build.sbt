ThisBuild / version := "0.1.0-SNAPSHOT"

ThisBuild / scalaVersion := "2.13.17"

lazy val root = (project in file("."))
  .settings(
    name := "exo2_data_ingestion"
  )

// https://mvnrepository.com/artifact/org.apache.spark/spark-core
libraryDependencies += "org.apache.spark" %% "spark-core" % "4.2.0" % "provided"
// https://mvnrepository.com/artifact/org.apache.spark/spark-sql
libraryDependencies += "org.apache.spark" %% "spark-sql" % "4.2.0" % "provided"
// Source: https://mvnrepository.com/artifact/org.apache.spark/spark-hadoop-cloud
libraryDependencies += "org.apache.spark" %% "spark-hadoop-cloud" % "4.2.0" % "provided"

// Lecture du contrat de données (branche 1). Même version que celle tirée par Spark, déclarée explicitement.
libraryDependencies += "org.yaml" % "snakeyaml" % "2.5"

// Branche 2 : écriture JDBC des courses validées dans le data warehouse PostgreSQL (exo 3).
// Source: https://mvnrepository.com/artifact/org.postgresql/postgresql
libraryDependencies += "org.postgresql" % "postgresql" % "42.7.7"

libraryDependencies += "org.scalatest" %% "scalatest" % "3.2.19" % Test

// Spark sur Java 17 a besoin de ces ouvertures de modules, pour `sbt run` comme pour les tests
// (qui lancent une SparkSession locale) : les deux tournent dans une JVM séparée.
val sparkJavaOptions = Seq(
  "--add-exports=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/java.lang=ALL-UNNAMED",
  "--add-opens=java.base/java.nio=ALL-UNNAMED",
  "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/java.util=ALL-UNNAMED",
  "--add-opens=java.base/sun.util.calendar=ALL-UNNAMED"
)

run / fork := true
run / connectInput := true
// Un mois complet (environ 3,5 millions de lignes) est mis en cache par le job.
run / javaOptions ++= sparkJavaOptions :+ "-Xmx4g"

Test / fork := true
Test / javaOptions ++= sparkJavaOptions

// Spark 4.2.0 tire scala-library 2.13.18 : on garde le Scala 2.13.17 imposé par le dépôt du prof.
// Alternative plus propre, à décider en groupe : passer scalaVersion à 2.13.18.
ThisBuild / allowUnsafeScalaLibUpgrade := true

// --- Jar pour spark-submit (sbt assembly) ---
// Spark est déjà sur le cluster : « provided », donc hors du jar. spark-hadoop-cloud aussi : le connecteur S3A
// (hadoop-aws et SDK AWS, 654 Mo) est dans l'image du cluster (spark_cluster/Dockerfile).
// sbt run garde tout le classpath, provided compris, pour lancer le job en local comme avant.
Compile / run := Defaults.runTask(Compile / fullClasspath, Compile / run / mainClass, Compile / run / runner).evaluated

assembly / mainClass := Some("fr.cytech.integration.Main")
assembly / assemblyJarName := "exo2_data_ingestion.jar"
// Scala 2.13 est déjà sur le cluster (jars de Spark) : on ne l'embarque pas.
assemblyPackageScala / assembleArtifact := false
assembly / test := {}
assembly / assemblyMergeStrategy := {
  case PathList("META-INF", "versions", _, "module-info.class") => MergeStrategy.discard
  case "module-info.class" => MergeStrategy.discard
  case PathList("META-INF", "services", _*) => MergeStrategy.concat
  case PathList("META-INF", _*) => MergeStrategy.discard
  case _ => MergeStrategy.first
}
