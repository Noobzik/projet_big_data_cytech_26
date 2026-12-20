import java.io.InputStream
import java.net.{HttpURLConnection, URI}
import java.nio.file.{Files, StandardCopyOption}
import org.apache.hadoop.fs.{FileSystem, Path}

object Main {
  /** Ouvre un flux de téléchargement vers le fichier du site NYC TLC. */
  def ouvrirFlux(fichier: String): InputStream = {
    val conn = new URI(Config.SourceUrl + fichier).toURL.openConnection().asInstanceOf[HttpURLConnection]
    conn.setRequestProperty("User-Agent", "Mozilla/5.0")
    conn.getInputStream
  }

  def main(args: Array[String]): Unit = {
    val mois = if (args.nonEmpty && !args(0).startsWith("--")) args(0) else Config.DefaultMonth
    val direct = args.contains("--direct")
    val fichier = Config.parquetName(mois)
    val spark = Config.sparkSession("Exo1 - NYC Data Retrieval")

    try {
      val fs = FileSystem.get(new URI(Config.RawBucket), spark.sparkContext.hadoopConfiguration)
      val destination = new Path(Config.RawBucket + fichier)

      if (direct) {
        // Q3 : du site NYC directement vers RustFS, sans passer par le disque
        val in = ouvrirFlux(fichier)
        try {
          val out = fs.create(destination, true)
          try in.transferTo(out) finally out.close()
        } finally in.close()
      } else {
        // Q1 : téléchargement dans data/raw (dossier monté si exécuté dans Docker)
        val local = Config.RawDir.resolve(fichier)
        Files.createDirectories(local.getParent)
        val in = ouvrirFlux(fichier)
        try Files.copy(in, local, StandardCopyOption.REPLACE_EXISTING) finally in.close()
        println(s"Téléchargé en local : $local")
        // Q2 : envoi du fichier local vers RustFS
        val out = fs.create(destination, true)
        try Files.copy(local, out) finally out.close()
      }

      // La relecture et le comptage sont distribués avec spark-submit.
      val n = spark.read.parquet(destination.toString).count()
      println(s"OK : $destination contient $n courses")
    } finally spark.stop()
  }
}
