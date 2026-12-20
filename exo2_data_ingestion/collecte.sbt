// Réutiliser la connexion RustFS, le nom de fichier et le préfixe de l’exercice 1.
Compile / unmanagedSources += {
  baseDirectory.value.getParentFile / "exo1_data_retrieval" / "src" / "main" / "scala" / "Main.scala"
}

Compile / run / fork := true
Compile / run / javaOptions ++= Seq(
  "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
  "--add-opens=java.base/java.nio=ALL-UNNAMED",
  "--add-opens=java.base/sun.util.calendar=ALL-UNNAMED"
)
