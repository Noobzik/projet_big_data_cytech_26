package fr.cytech.integration.data_processing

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

import fr.cytech.integration.data_processing.normalization._ // import des classes de traitement des données
import fr.cytech.integration.data_processing.validation._ // import des classes de traitement des données

object MainProcessing extends AppLogger {

  /** Fonction qui vérifie l'existence d'un certain bucket. Si il n'existe pas :
   * il est crée à la volé
    *
    * @param spark
    *   la session spark acutel
    * @param bucketName
    *   Nom du bucket
    */
  def ensureBucketExists(spark: SparkSession, bucketName: String): Unit = {
    val bucketUri = new URI(
      Config.getSetting("nyc_bucket").asString + bucketName
    )
    val hadoopConf = spark.sparkContext.hadoopConfiguration

    // Récupère l'implémentation S3AFileSystem configurée dans Spark
    val fs = FileSystem.get(bucketUri, hadoopConf)
    val bucketPath = new Path(bucketUri)

    if (!fs.exists(bucketPath)) {
      log(LogLevel.Info, LogScope.Detail)(
        s"Le bucket '$bucketName' n'existe pas. Création en cours..."
      )
      val created = fs.mkdirs(bucketPath)
      if (created) {
        log(LogLevel.Info, LogScope.Detail)(
          s"Bucket '$bucketName' créé avec succès."
        )
      } else {
        throw new RuntimeException(
          s"Échec de la création du bucket '$bucketName' sur RustFS."
        )
      }
    } else {
      log(LogLevel.Info, LogScope.Detail)(
        s"Le bucket '$bucketName' existe déjà."
      )
    }
  }

  /** Fonction utilitaire de validation des parquets. Cela permet d'éviter les
    * erreurs de type "File not exists"
    *
    * @param spark
    *   session spark
    * @param rawPath
    *   chemin vers les fichiers
    * @param fileNames
    *   nom des fichiers
    * @return
    *   la liste des URL entière des fichiers trouvés sur le bucket s3
    */
  def validateParquetFiles(
      spark: SparkSession,
      rawPath: String,
      fileNames: List[String]
  ): List[String] = {
    val hadoopConf = spark.sparkContext.hadoopConfiguration
    val baseUri = new URI(rawPath)
    val fs = FileSystem.get(baseUri, hadoopConf)

    // Nettoie le slash final éventuel sur rawPath (ex: "s3a://nyc-bucket/nyc_raw")
    val cleanBasePath = rawPath.stripSuffix("/")
    val dirPath = new Path(cleanBasePath)

    // vérification supplémentaire que le dossier "raw" existe sur RustFS
    if (!fs.exists(dirPath) || !fs.getFileStatus(dirPath).isDirectory) {
      throw new java.io.FileNotFoundException(
        s"Dossier Raw introuvable sur RustFS : '$cleanBasePath'"
      )
    }

    fileNames match { // Cas ou on prend tous les fichiers .parquet du dossier
      case List("*") =>
        val allParquets = fs
          .listStatus(dirPath)
          .filter(status => status.isFile && status.getPath.getName.endsWith(".parquet")) // ne prend en compte que les fichiers .parquet
          .map(_.getPath.toString)
          .toList
        if (allParquets.isEmpty) {
          throw new java.io.FileNotFoundException(
            s"Aucun fichier .parquet trouvé dans '$cleanBasePath'"
          )
        }

        log(LogLevel.Info, LogScope.Detail)(
          s"[*] ${allParquets.size} fichier(s) Parquet détecté(s) sur RustFS."
        )
        allParquets
      case explicitFiles => // Cas d'une liste de parquets explicite
        val (existing, missing) = fileNames.partition { fileName =>
          val fullPath = new Path(s"$cleanBasePath/$fileName")
          fs.exists(fullPath) && fs.getFileStatus(fullPath).isFile()
        }

        if (missing.nonEmpty) {
          log(LogLevel.Error, LogScope.Lifecycle)(
            s"Fichiers Parquet introuvables sur RustFS : ${missing.mkString(", ")}"
          )
          throw new java.io.FileNotFoundException(
            s"Fichiers manquants dans '$cleanBasePath' : ${missing.mkString(", ")}"
          )
        }

        log(LogLevel.Info, LogScope.Detail)(
          s"${existing.size} fichier(s) Parquet vérifié(s) avec succès sur RustFS."
        )
        existing.map(fileName => s"$cleanBasePath/$fileName")
    }
  }

  /** Mise en place des variables globales et démarrage du job spark
    *
    * @param spark_session Session spark acutelllement en cours d'utilisation
    */
  def ready(spark_session: SparkSession): Unit = {
    if (Config.getSetting("local_copy").asBoolean) {
      // Créer un dossier de quarantine si nécessaire
      if (Config.getSetting("quarantine").asBoolean) {
        val quarantine_path: String =
          Config.getSetting("quarantine_path").asString
        LocalFilesController.createFolder(
          LocalFilesController
            .resolvePath(Config.getSetting("quarantine_local_path").asString)
            .toString
        )
      }

      // Créer le dossier de stockage locale si nécessaire
      LocalFilesController.createFolder(
        LocalFilesController
          .resolvePath(Config.getSetting("processed_local_path").asString)
          .toString
      )
    }

    log(LogLevel.Info, LogScope.Step)("Démarrage de la session Spark")

    try {
      // s'assure que le bucket existe
      ensureBucketExists(spark_session, Config.getSetting("processed_path").asString)

      // Réccupère les parquets et les fusionne en un dataframe
      val parquets: List[String] = Config.getSetting("parquets").asStringList
      log(LogLevel.Info, LogScope.Detail)("Parquets : " + parquets)

      val valid_parquets = validateParquetFiles(
        spark_session,
        Config
          .getSetting("nyc_bucket")
          .asString + Config.getSetting("raw_path").asString,
        parquets
      )

      log(LogLevel.Info, LogScope.Lifecycle)(valid_parquets.toString())

      val raw = spark_session.read
        .parquet(valid_parquets: _*)
        .withColumn(
          "source_month",
          regexp_extract(
            col("_metadata.file_name"),
            "_(\\d{4}-\\d{2})\\.parquet",
            1
          )
        )

      log(LogLevel.Info, LogScope.Detail)(
        s"Dataframe chargé : contient ${raw.count()} lignes"
      )
      pipeline(spark_session, raw)
    } catch {
      case e: Exception =>
        log(LogLevel.Error, LogScope.Lifecycle)(
          s"Une erreur s'est produite : ${e}"
        )
    }
  }

  /** Pipeline complète de traitement des données : normalisation, validation,
    * enregistrement locaux et distant
    *
    * @param spark
    *   session spark actuel (une seul peux existé à la fois sur une machine)
    * @param raw_dataframe
    *   le dataframe de départ
    */
  def pipeline(spark: SparkSession, raw_dataframe: DataFrame): Unit = {
    log(LogLevel.Info, LogScope.Lifecycle)("Nettoyage des données")

    log(LogLevel.Info, LogScope.Step)("Normalisation des données")
    val normalized_df: DataFrame = Normalize.normalize(raw_dataframe)

    log(LogLevel.Info, LogScope.Step)("Validation des données")
    // sert au calcul du dataframe de quarantaine
    val identified_df: DataFrame = normalized_df
      .withColumn("row_id", monotonically_increasing_id())
      .persist() // évite que les ids changent si le plan est recalculé

    val validated_df: DataFrame = Validation.filters(identified_df)

    // Dataframe de quarantine
    if (Config.getSetting("quarantine").asBoolean) {
      log(LogLevel.Info, LogScope.Detail)(
        "Création du dataframe de quarantaine"
      )
      val quarantine_df: DataFrame = identified_df.join(
        validated_df.select("row_id"),
        Seq("row_id"),
        "left_anti"
      )
      val quarantine_count = quarantine_df.count().toDouble
      val raw_count = raw_dataframe.count().toDouble

      log(LogLevel.Info, LogScope.Detail)(
        s"Le dataframe de quarantaine contient ${quarantine_count} lignes, soit ${(quarantine_count / raw_count) * 100}% des données brutes"
      )
      LocalFilesController.saveParquet(
        quarantine_df,
        LocalFilesController
          .resolvePath(Config.getSetting("quarantine_local_path").asString)
          .toString
      )

      log(LogLevel.Info, LogScope.Step)(
        s"Enregistrement du dataframe quarantaine dans le stockage RustFS"
      )
      quarantine_df.write
        .mode(SaveMode.Overwrite)
        .parquet(
          Config.getSetting("nyc_bucket").asString + Config
            .getSetting("quarantine_path")
            .asString
        )
    }
    log(LogLevel.Info, LogScope.Step)(
      "Processus terminé : enregistrement des données"
    )
    log(LogLevel.Debug, LogScope.Detail)(
      s"Dataframe final : contient ${validated_df.count()} lignes"
    )

    // Copie locale des fichiers
    LocalFilesController.saveParquet(
      validated_df,
      LocalFilesController
        .resolvePath(Config.getSetting("processed_local_path").asString)
        .toString
    )

    log(LogLevel.Info, LogScope.Step)(
      s"Enregistrement du dataframe validé dans le stockage RustFS"
    )
    validated_df.write
      .mode(SaveMode.Overwrite)
      .parquet(
        Config.getSetting("nyc_bucket").asString + Config
          .getSetting("processed_path")
          .asString
      )

    log(LogLevel.Info, LogScope.Lifecycle)("Processus terminé")
  }
}
