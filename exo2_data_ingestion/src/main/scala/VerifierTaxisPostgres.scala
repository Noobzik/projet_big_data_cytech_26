import java.nio.file.{Files, Paths}
import java.time.Instant
import java.util.UUID

import org.apache.spark.sql.{DataFrame, Row}
import org.apache.spark.sql.functions._

import scala.util.Using

/** Compare toutes les valeurs métier du Parquet nettoyé avec les faits SQL d'un mois. */
object VerifierTaxisPostgres {
  private val mesures = Seq("montant_compteur", "montant_total", "distance_miles", "duree_secondes")

  private def profil(df: DataFrame): Row = {
    val compteurs = Seq(count(lit(1)).as("courses"),
      sum(xxhash64(df.columns.toIndexedSeq.map(col): _*).cast("decimal(38,0)")).as("empreinte"))
    val sommes = mesures.map(nom => sum(col(nom)).as(nom))
    df.agg((compteurs ++ sommes).head, (compteurs ++ sommes).tail: _*).first()
  }

  def main(args: Array[String]): Unit = {
    require(args.length == 1, "Usage : runMain VerifierTaxisPostgres AAAA-MM")
    val mois = Main.validerMois(args(0))
    val config = ConfigurationPostgres.depuisEnvironnement()
    val source = s"s3a://${Main.Bucket}/nyc_clean/${Main.nomFichier(mois)}"
    val filtre = s"mois_source = DATE '$mois-01'"
    val spark = Main.creerSpark()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    try {
      val (minimum, maximum, nombreSql, versionSql) = Using.resource(config.ouvrir()) { c =>
        Using.resource(c.createStatement()) { s =>
          Using.resource(s.executeQuery(s"SELECT MIN(course_id), MAX(course_id), COUNT(*) FROM taxi.fait_course WHERE $filtre")) { r =>
            r.next()
            require(r.getLong(3) > 0, s"Aucune course chargée pour $mois")
            (r.getLong(1), r.getLong(2), r.getLong(3), c.getMetaData.getDatabaseProductVersion)
          }
        }
      }
      val attendu = EntrepotPostgres.transformer(spark.read.parquet(source), mois, UUID.randomUUID().toString)
        .drop("lot_id", "ligne_source", "mois_source")
      val lecteur = spark.read.format("jdbc")
        .option("url", config.url).option("user", config.utilisateur).option("password", config.motDePasse)
        .option("driver", "org.postgresql.Driver").option("preferTimestampNTZ", "true")
        .option("dbtable", s"(SELECT * FROM taxi.fait_course WHERE $filtre) AS courses_du_mois")
        .option("partitionColumn", "course_id").option("lowerBound", minimum.toString)
        .option("upperBound", (maximum + 1).toString).option("numPartitions", "2").option("fetchsize", "5000")
      // L'ordre et les types sont identiques avant de calculer les empreintes.
      val charge = lecteur.load().select(attendu.schema.fields.map(f => col(f.name).cast(f.dataType).as(f.name)): _*)
      val avant = profil(attendu)
      val apres = profil(charge)
      val noms = Seq("courses", "empreinte") ++ mesures
      noms.foreach { nom =>
        require(avant.getAs[Any](nom) == apres.getAs[Any](nom),
          s"Contrôle $nom en échec : Parquet=${avant.getAs[Any](nom)}, PostgreSQL=${apres.getAs[Any](nom)}")
      }
      require(apres.getAs[Long]("courses") == nombreSql, "L'effectif SQL a changé pendant la vérification")
      val tableau = noms.map(nom => s"| `$nom` | ${avant.getAs[Any](nom)} | ${apres.getAs[Any](nom)} |")
      val texte = Seq(s"# Contrôle Parquet nettoyé → PostgreSQL — $mois", "",
        s"Exécuté le ${Instant.now()}. Spark ${spark.version}, PostgreSQL $versionSql.", "",
        s"Source : `$source`.", "", s"Destination : `taxi.fait_course`, filtre `$filtre`.", "",
        s"Les ${attendu.columns.length} colonnes métier sont comparées avec le même ordre et les mêmes types.",
        "Les identifiants techniques de chargement sont exclus. Les courses identiques restent comptées.", "",
        "| Contrôle | Parquet transformé | PostgreSQL |", "|---|---:|---:|") ++ tableau ++ Seq("",
        "L'empreinte est la somme décimale des XXH64 de chaque ligne : c'est un contrôle agrégé, non une preuve cryptographique.",
        "Les effectifs, sommes de mesures et empreintes concordent.", "", "Reproduction depuis `exo2_data_ingestion` :", "",
        "```bash", s"sbt \"runMain VerifierTaxisPostgres $mois\"", "```", "")
      val rapport = Paths.get("..", "docs", s"controle_postgres_$mois.md")
      Files.writeString(rapport, texte.mkString("\n"))
      println(s"[CONTROLE_POSTGRES_OK] mois=$mois courses=$nombreSql colonnes=${attendu.columns.length} rapport=$rapport")
    } finally spark.stop()
  }
}
