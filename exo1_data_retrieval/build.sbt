    ThisBuild / version := "0.1.0-SNAPSHOT"

ThisBuild / scalaVersion := "2.13.18"

lazy val root = (project in file("."))
    .settings(
        name := "ex01_data_retrieval",
        libraryDependencies +=
            "software.amazon.awssdk" % "s3" % "2.31.54",
        libraryDependencies +=
            "org.slf4j" % "slf4j-simple" % "1.7.36"
    )
