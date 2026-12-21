ThisBuild / scalaVersion := "2.12.18"
ThisBuild / version      := "0.1.0"

lazy val root = (project in file("."))
  .settings(
    name := "spark_data_integration_exercice2",
    libraryDependencies ++= Seq(
      "org.apache.spark"  %% "spark-sql"           % "3.5.1" % "provided",
      "org.apache.hadoop"  % "hadoop-aws"          % "3.3.4",
      "com.amazonaws"      % "aws-java-sdk-bundle" % "1.12.262",
      "org.postgresql"     % "postgresql"          % "42.7.3",
      "org.scalatest"     %% "scalatest"           % "3.2.18" % Test
    ),
    // Nécessaire avec Java 17 pour Spark (équivalent de l'option VM d'IntelliJ)
    run / fork  := true,
    Test / fork := true,
    javaOptions += "--add-exports=java.base/sun.nio.ch=ALL-UNNAMED",
    // Permet `sbt run` malgré le scope "provided" de Spark
    Compile / run := Defaults.runTask(
      Compile / fullClasspath,
      Compile / run / mainClass,
      Compile / run / runner
    ).evaluated
  )