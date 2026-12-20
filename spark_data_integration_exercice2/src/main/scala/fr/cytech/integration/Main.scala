package fr.cytech.integration

// Fonctions spark : spark sessions, spark SQL
import org.apache.spark.sql.SparkSession
import org.apache.spark.sql.functions._
import org.apache.spark.sql.{DataFrame, SaveMode, SparkSession}
import org.apache.hadoop.fs.{FileSystem, Path}

import org.yaml.snakeyaml.Yaml // Bibliothèque pour lire un fichier yaml facilement

// Sert a la conversion vers des chaines de charactères
import java.io.FileInputStream
import java.util.{Map => JMap}

import scala.jdk.CollectionConverters._
import io.github.cdimascio.dotenv.Dotenv // équivalent de la bibliothèque Dotenv de python
import fr.cytech.integration.utils._
import scopt.OParser

import java.net.URI

import fr.cytech.integration.data_processing._
import fr.cytech.integration.insert_to_db._
import fr.cytech.integration.utils._

/** Structure recevant les arguments de la ligne de commande.
  */
case class CliArgs(
    configPath: String = "./src/main/resources/default_config.yaml",
    envPath: String = ".env",
    verbose: String = "M",
    branch: String = "1"
)

/** Classe principal. Elle est le point d'entrée de l'exercice sur le traitement
  * et la validation des données. Pour changer sa configuration, il faut changer
  * le default_config.yaml ou lui donnée une configuration personalisé en lui
  * donnant un config.yaml
  */
object Main extends AppLogger {

  /** Point d'entrée du programme
    *
    * @param args
    */
  def main(args: Array[String]): Unit = {
    val builder = OParser.builder[CliArgs]
    val parser = {
      import builder._
      OParser.sequence(
        programName("nettoyage-validation-exo2"),
        head("Nettoyage et Validation des données", "1.0"),

        opt[String]('c', "config")
          .valueName("<fichier>")
          .action((x, c) => c.copy(configPath = x))
          .text("Chemin vers le fichier YAML (défaut: config.yaml)"),

        opt[String]('e', "env")
          .valueName("<fichier>")
          .action((x, c) => c.copy(envPath = x))
          .text("Chemin vers le fichier .env (défaut: .env local)"),

        opt[String]('v', "verbose")
          .action((x, c) => c.copy(verbose = x))
          .text(
            "Active les logs de débogage (peut mener a des performances dégradées en raison des prints incessants"
          ),

        opt[String]('b', "branch")
          .action((x, c) => c.copy(branch = x))
          .text(
            "Lance les différentes branches : \n\t\t\t\t\t\t1 => Branche normalisation et validation des données (RustFS) \n\t\t\t\t2 => Branche intégration à PostgresSQL (RustFS, PostgresSQL) \n\t\t\t\t3 => branche 1 et 2 d'affilé"
          ),

        help("help").text("Montre l'aide")
      )
    }
    // Exécution du parsing
    OParser.parse(parser, args, CliArgs()) match {
      case Some(cli) =>

        require(
          Set("1", "2", "3").contains(cli.branch),
          s"Donnée invalide : $cli.branch"
        )

        Config.init(cli.configPath) // initialisation de Config

        val credentials = DotenvController.readDotEnv(cli.envPath)
        val spark = createSparkSession(credentials)

        LogConfig.setVerbosity(cli.verbose)

        cli.branch match {
          case "1" =>

            log(LogLevel.Info, LogScope.Lifecycle)(
              "Validation et normalisation des données"
            )

            log(LogLevel.Warn, LogScope.Lifecycle)(
              "Assurez vous d'avoir lancer RustFS"
            )
            MainProcessing.ready(spark)
            spark.stop()

          case "2" =>
            log(LogLevel.Info, LogScope.Lifecycle)(
              "Insertion dans la BDD"
            )

            log(LogLevel.Warn, LogScope.Lifecycle)(
              "Assurez vous d'avoir lancer RustFS et PostgresSQL"
            )
            InsertToDB.ready(spark, credentials)
            spark.stop()

          case "3" =>
            log(LogLevel.Info, LogScope.Lifecycle)(
              "Exécution des deux branches"
            )
            log(LogLevel.Warn, LogScope.Lifecycle)(
              "Assurez vous d'avoir lancer RustFS et PostgresSQL"
            )
            MainProcessing.ready(spark)
            InsertToDB.ready(spark, credentials)
            spark.stop()
          case _ =>
            sys.exit(1)
        }
      case _ =>
        sys.exit(1)
    }
  }

  /** Créer la session spark unique à tout le programme.
    *
    * @param credentials
    *   les identifiants de connexion à RustFS
    */
  def createSparkSession(credentials: Map[String, String]): SparkSession = {
    val spark = SparkSession
      .builder()
      .appName("nyc-taxi-integration")
      .master(Config.getSetting("master").asString)
      .config(
        "spark.hadoop.fs.s3a.endpoint",
        Config.getSetting("endpoint").asString
      )
      .config(
        "spark.hadoop.fs.s3a.access.key",
        credentials("accessKey")
      )
      .config(
        "spark.hadoop.fs.s3a.secret.key",
        credentials("secretKey")
      )
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.sql.debug.maxToStringFields", "200")
      .getOrCreate()
    spark
  }
}
