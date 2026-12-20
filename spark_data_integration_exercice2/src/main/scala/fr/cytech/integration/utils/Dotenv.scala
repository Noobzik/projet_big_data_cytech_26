package fr.cytech.integration.utils

import io.github.cdimascio.dotenv.Dotenv // équivalent de la bibliothèque Dotenv de python
import java.nio.file.{Paths}

/** Classe utilitaire qui contrôle le dotenv
  */
object DotenvController extends AppLogger {
  var dotenvMap: Map[String, String] = Map(
    "accessKey" -> "",
    "secretKey" -> "",
    "jdbcUsername" -> "",
    "jdbcPassword" -> ""
  )

  /** Lecture du fichier .env et redirection vers les valeurs par défaut si les
    * clés ne sont pas trouvées.
    *
    * @param dotenv_path
    *   Chemin vers le .env
    * @return
    *   clés d'accès
    */
  def readDotEnv(dotenv_path: String): Map[String, String] = {
    val path = Paths.get(dotenv_path)

    // Si l'utilisateur passe juste ".env" sans dossier, getParent() renvoie null -> on utilise "."
    val dir = Option(path.getParent).map(_.toString).getOrElse(".")
    val file = path.getFileName.toString

    val dotenv: Dotenv = Dotenv
      .configure()
      .directory(dir)
      .filename(file)
      .ignoreIfMissing()
      .load()

    // Cherche d'abord dans le .env, puis dans les variables système (sys.env)
    val accessKey = Option(dotenv.get("S3_ACCESS_KEY"))
      .getOrElse(throw new RuntimeException("Variable S3_ACCESS_KEY manquante"))

    val secretKey = Option(dotenv.get("S3_SECRET_KEY"))
      .getOrElse(throw new RuntimeException("Variable S3_SECRET_KEY manquante"))

    val jdbcUsername = Option(dotenv.get("POSTGRES_USERNAME"))
      .getOrElse(
        throw new RuntimeException("Variable POSTGRES_USERNAME manquante")
      )

    val jdbcPassword = Option(dotenv.get("POSTGRES_PASSWORD"))
      .getOrElse(
        throw new RuntimeException("Variable POSTGRES_PASSWORD manquante")
      )

    dotenvMap = Map(
      "accessKey" -> accessKey,
      "secretKey" -> secretKey,
      "jdbcUsername" -> jdbcUsername,
      "jdbcPassword" -> jdbcPassword
    )
    dotenvMap
  }
}
