ThisBuild / version := "0.1.0-SNAPSHOT"

ThisBuild / scalaVersion := "2.13.17"

lazy val root = (project in file("."))
  .settings(
    name := "ex01_data_retrieval"
  )

// https://mvnrepository.com/artifact/org.apache.spark/spark-core
libraryDependencies += "org.apache.spark" %% "spark-core" % "4.2.0" % "provided"
// https://mvnrepository.com/artifact/org.apache.spark/spark-sql
libraryDependencies += "org.apache.spark" %% "spark-sql" % "4.2.0" % "provided"
// Source: https://mvnrepository.com/artifact/org.apache.spark/spark-hadoop-cloud
libraryDependencies += "org.apache.spark" %% "spark-hadoop-cloud" % "4.2.0" % "provided"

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

// --- Jar pour spark-submit (sbt assembly) ---
// Spark est déjà sur le cluster : « provided », donc hors du jar. spark-hadoop-cloud aussi : le connecteur S3A
// (hadoop-aws et SDK AWS, 654 Mo) est dans l'image du cluster (spark_cluster/Dockerfile).
// sbt run garde tout le classpath, provided compris, pour lancer le job en local comme avant.
Compile / run := Defaults.runTask(Compile / fullClasspath, Compile / run / mainClass, Compile / run / runner).evaluated

assembly / mainClass := Some("fr.cytech.integration.Main")
assembly / assemblyJarName := "exo1_data_retrieval.jar"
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
