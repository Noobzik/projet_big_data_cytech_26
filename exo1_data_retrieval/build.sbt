ThisBuild / version := "0.1.0-SNAPSHOT"

ThisBuild / scalaVersion := "2.13.17"

lazy val root = (project in file("."))
  .settings(
    name := "ex01_data_retrieval"
  )

// https://mvnrepository.com/artifact/org.apache.spark/spark-core
libraryDependencies += "org.apache.spark" %% "spark-core" % "4.2.0"
// https://mvnrepository.com/artifact/org.apache.spark/spark-sql
libraryDependencies += "org.apache.spark" %% "spark-sql" % "4.2.0"
// Source: https://mvnrepository.com/artifact/org.apache.spark/spark-hadoop-cloud
libraryDependencies += "org.apache.spark" %% "spark-hadoop-cloud" % "4.2.0"

// Tests (exo 1, tâche 1.5)
libraryDependencies += "org.scalatest" %% "scalatest" % "3.2.19" % Test

// `sbt run` dans une JVM séparée : Spark sur Java 17 a besoin de ces ouvertures de modules
// (équivalent de l'option VM IntelliJ --add-exports java.base/sun.nio.ch=ALL-UNNAMED).
run / fork := true
run / connectInput := true
run / javaOptions ++= Seq(
  "--add-exports=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/java.lang=ALL-UNNAMED",
  "--add-opens=java.base/java.nio=ALL-UNNAMED",
  "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/java.util=ALL-UNNAMED"
)

// Spark 4.2.0 tire scala-library 2.13.18 : on garde le Scala 2.13.17 imposé par le dépôt du prof.
// Alternative plus propre, à décider en groupe : passer scalaVersion à 2.13.18.
ThisBuild / allowUnsafeScalaLibUpgrade := true
