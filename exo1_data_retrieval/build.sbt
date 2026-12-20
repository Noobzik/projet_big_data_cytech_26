ThisBuild / version := "0.1.0-SNAPSHOT"

ThisBuild / scalaVersion := "2.13.18"

lazy val root = (project in file("."))
  .settings(
    name := "ex01_data_retrieval"
  )

// https://mvnrepository.com/artifact/org.apache.spark/spark-core
libraryDependencies += "org.apache.spark" %% "spark-core" % "4.2.0"
// https://mvnrepository.com/artifact/org.apache.spark/spark-sql
libraryDependencies += "org.apache.spark" %% "spark-sql" % "4.2.0"
// https://mvnrepository.com/artifact/org.apache.spark/spark-hadoop-cloud
libraryDependencies += "org.apache.spark" %% "spark-hadoop-cloud" % "4.2.0"

// Tests unitaires (sbt test)
libraryDependencies += "org.scalatest" %% "scalatest" % "3.2.19" % Test

// Avertissements du compilateur (code déprécié, fonctionnalités avancées, motifs non vérifiés)
scalacOptions ++= Seq("-deprecation", "-feature", "-unchecked")

// Refuse de démarrer si sbt ne tourne pas sous Java 17, seule version acceptée par le sujet et par Spark 4.2
initialize := {
  initialize.value
  val v = sys.props("java.specification.version")
  if (v != "17") sys.error(s"Java 17 attendu, mais sbt tourne avec Java $v. Avec SDKMAN : sdk use java <identifiant d'un Temurin 17> (voir sdk list java).")
}

// sbt run lance le programme dans une JVM séparée, sinon javaOptions serait ignoré
fork := true
// Option de JVM demandée par le sujet (Projet p. 1) contre les IllegalAccessError de Spark
javaOptions ++= Seq("--add-exports=java.base/sun.nio.ch=ALL-UNNAMED")
// Affiche la sortie du programme telle quelle, sans que sbt marque les logs de Spark en [error]
outputStrategy := Some(StdoutOutput)
