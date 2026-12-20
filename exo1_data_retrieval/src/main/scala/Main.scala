import org.apache.spark.sql.SparkSession
import org.apache.hadoop.fs.{Path => HPath}
import java.net.URI
import java.nio.file.{Files, Path, Paths, StandardCopyOption}

object Main {

  // Adresse de base des fichiers NYC TLC
  val BaseUrl = "https://d37ci6vzurychx.cloudfront.net/trip-data"
  // Dossier local : ".." car le programme tourne depuis exo1_data_retrieval/
  val RawDir = "../data/raw/nyc_raw"
  val Bucket = "taxi-datalake"
  val Prefix = "nyc_raw"

  /** Vérifie que le mois est au format AAAA-MM (mois de 01 à 12), sinon lève une erreur */
  def validerMois(mois: String): String = {
    val format = """\d{4}-(0[1-9]|1[0-2])""".r   // expression régulière
    if (format.matches(mois)) mois
    else throw new IllegalArgumentException(s"Mois invalide : '$mois' (format attendu AAAA-MM, ex. 2026-09)")
  }

  /** Chemin du fichier dans RustFS, ex. s3a://taxi-datalake/nyc_raw/yellow_tripdata_2026-09.parquet */
  def cheminLac(mois: String): String = s"s3a://$Bucket/$Prefix/${nomFichier(mois)}"

  /** Nom du fichier pour un mois donné, ex. "2026-09" -> yellow_tripdata_2026-09.parquet */
  def nomFichier(mois: String): String = s"yellow_tripdata_$mois.parquet"

  /** URL complète du fichier sur le site NYC */
  def urlSource(mois: String): String = s"$BaseUrl/${nomFichier(mois)}"

  /** Q1 : télécharge le parquet du mois dans data/raw/nyc_raw et renvoie son chemin local */
  def telechargerLocal(mois: String): Path = {
    val cible = Paths.get(RawDir, nomFichier(mois)).toAbsolutePath.normalize()

    // Si le fichier est déjà là, on ne le retélécharge pas
    if (Files.exists(cible)) {
      println(s"[Q1] Déjà présent : $cible")
      return cible
    }

    Files.createDirectories(cible.getParent)      // crée data/raw/nyc_raw si besoin

    val url = urlSource(mois)
    println(s"[Q1] Téléchargement de $url ...")
    val in = URI.create(url).toURL.openStream()   // flux de lecture vers le fichier distant
    try {
      Files.copy(in, cible, StandardCopyOption.REPLACE_EXISTING)  // écrit le flux sur le disque
    } finally {
      in.close()                                  // on ferme le flux même en cas d'erreur
    }

    println(f"[Q1] OK : $cible (${Files.size(cible) / 1e6}%.1f Mo)")
    cible
  }

  /** Session Spark configurée pour RustFS (servira aux étapes suivantes) */
  def creerSpark(): SparkSession = {
    val spark = SparkSession.builder()
      .appName("Exo1-Collecte")
      .master("local[*]")
      .config("spark.hadoop.fs.s3a.access.key", "rustfsadmin")
      .config("spark.hadoop.fs.s3a.secret.key", "rustfsadmin")
      .config("spark.hadoop.fs.s3a.endpoint", "http://localhost:9000/")
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.attempts.maximum", "1")
      .config("spark.hadoop.fs.s3a.connection.establish.timeout", "15000")
      .config("spark.hadoop.fs.s3a.connection.timeout", "5000")
      .config("spark.driver.host", "127.0.0.1")         // adresse que les executors utilisent pour joindre le driver
      .config("spark.driver.bindAddress", "127.0.0.1")  // adresse sur laquelle le driver écoute
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    spark
  }

  def main(args: Array[String]): Unit = {
    // Usage : <mode> <mois>   mode = "local" (Q1+Q2) ou "direct" (Q3)
    val mois = validerMois(if (args.length > 1) args(1) else "2026-09")
    val mode = if (args.length > 0) args(0) else "direct"
    val spark = creerSpark()
    try {
      val dest = mode match {
        case "local" =>
          val local = telechargerLocal(mois)          // Q1
          envoyerVersRustfs(spark, local, mois)       // Q2
        case "direct" =>
          telechargerDirect(spark, mois)              // Q3
        case autre =>
          throw new IllegalArgumentException(s"Mode inconnu : $autre (attendu : local ou direct)")
      }

      // Vérification : on relit le fichier depuis RustFS avec Spark
      val nb = spark.read.parquet(dest.toString).count()
      println(s"[Vérif] $nb courses lues depuis $dest")
    } finally {
      spark.stop()
    }
  }
    /** Q2 : copie le fichier local vers RustFS (fichier identique, pas de réécriture Spark) */
    def envoyerVersRustfs(spark: SparkSession, local: Path, mois: String): HPath = {
      val dest = new HPath(cheminLac(mois))
      // Le "système de fichiers" S3A, configuré avec les spark.hadoop.fs.s3a.* de la session
      val fs = dest.getFileSystem(spark.sparkContext.hadoopConfiguration)

      println(s"[Q2] Envoi de $local vers $dest ...")
      // copyFromLocalFile(supprimerSource, ecraser, source, destination)
      fs.copyFromLocalFile(false, true, new HPath(local.toUri), dest)

      println(f"[Q2] OK : ${fs.getFileStatus(dest).getLen / 1e6}%.1f Mo dans RustFS")
      dest
    }
  /** Q3 : streaming direct site NYC -> RustFS, sans fichier intermédiaire sur le disque */
  def telechargerDirect(spark: SparkSession, mois: String): HPath = {
    val dest = new HPath(cheminLac(mois))
    val fs = dest.getFileSystem(spark.sparkContext.hadoopConfiguration)

    val url = urlSource(mois)
    println(s"[Q3] Streaming de $url vers $dest ...")

    val in  = URI.create(url).toURL.openStream()   // flux d'entrée : le site NYC
    val out = fs.create(dest, true)                // flux de sortie : un fichier dans RustFS (true = écraser)
    try {
      in.transferTo(out)                           // copie le flux d'entrée dans le flux de sortie, morceau par morceau
    } finally {
      in.close()
      out.close()                                  // c'est à la fermeture que l'envoi vers RustFS se termine
    }

    println(f"[Q3] OK : ${fs.getFileStatus(dest).getLen / 1e6}%.1f Mo dans RustFS")
    dest
  }
}
