ThisBuild / version := "0.1.0-SNAPSHOT"

ThisBuild / scalaVersion := "2.13.17"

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
