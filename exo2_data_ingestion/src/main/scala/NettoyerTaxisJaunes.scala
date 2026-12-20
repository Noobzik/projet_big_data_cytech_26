import java.nio.charset.StandardCharsets
import java.nio.file.{Files, Path, Paths, StandardCopyOption}
import java.util.UUID

import org.apache.hadoop.fs.{Path => CheminLac}
import org.apache.spark.sql.{Column, DataFrame, SparkSession}
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types.NumericType
import org.apache.spark.storage.StorageLevel

/** Exercice 2 : validation commune, branche RustFS et branche PostgreSQL facultative. */
object NettoyerTaxisJaunes {
  private val montants = Seq("fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount",
    "improvement_surcharge", "total_amount")
  private val supplements = Seq("congestion_surcharge", "Airport_fee", "cbd_congestion_fee")
  private val entiers = Seq("VendorID", "RatecodeID", "payment_type", "passenger_count",
    "PULocationID", "DOLocationID")
  private val horaires = Seq("tpep_pickup_datetime", "tpep_dropoff_datetime")
  private val colonneQualite = "indicateurs_qualite"

  private def verifierSchema(brut: DataFrame): Unit = {
    val attendues = entiers ++ horaires ++ montants ++ Seq("trip_distance", "store_and_fwd_flag")
    val manquantes = attendues.diff(brut.columns.toSeq)
    require(manquantes.isEmpty, s"Colonnes absentes : ${manquantes.mkString(", ")}")
    val numeriques = entiers ++ montants ++ Seq("trip_distance") ++ supplements.filter(brut.columns.contains(_))
    numeriques.foreach { nom =>
      require(brut.schema(nom).dataType.isInstanceOf[NumericType], s"Type numérique attendu pour $nom")
    }
    horaires.foreach { nom =>
      require(Set("timestamp", "timestamp_ntz")(brut.schema(nom).dataType.typeName), s"Horodatage attendu pour $nom")
    }
    Seq("store_and_fwd_flag", "request_source").filter(brut.columns.contains(_)).foreach { nom =>
      require(brut.schema(nom).dataType.typeName == "string", s"Chaîne attendue pour $nom")
    }
    require(!brut.columns.contains(colonneQualite), "Le fichier source contient déjà des indicateurs de qualité")
  }

  private def controlesBloquants(brut: DataFrame): Seq[(String, String)] = {
    val reels = montants ++ Seq("trip_distance") ++ supplements.filter(brut.columns.contains(_))
    val nonFini = reels.map(n => s"(isnan($n) OR abs(CAST($n AS DOUBLE)) = CAST('Infinity' AS DOUBLE))")
    Seq(
      "fournisseur_invalide" -> "VendorID IS NULL OR VendorID NOT IN (1,2,6,7)",
      "paiement_invalide" -> "payment_type IS NULL OR payment_type NOT IN (0,1,2,3,4,5,6)",
      "tarif_hors_liste" -> "RatecodeID NOT IN (1,2,3,4,5,6,99)",
      "transmission_hors_liste" -> "store_and_fwd_flag NOT IN ('Y','N')",
      "horaires_invalides" -> ("tpep_pickup_datetime IS NULL OR tpep_dropoff_datetime IS NULL " +
        "OR tpep_dropoff_datetime < tpep_pickup_datetime"),
      "passagers_invalides" -> "passenger_count < 0 OR passenger_count <> floor(passenger_count)",
      "distance_invalide" -> "trip_distance IS NULL OR trip_distance < 0",
      "montant_principal_absent" -> "fare_amount IS NULL OR total_amount IS NULL",
      "valeur_non_finie" -> nonFini.mkString(" OR ")
    )
  }

  private def signalements(brut: DataFrame, mois: String): Seq[(String, String)] = {
    val accessoires = (montants ++ supplements).filterNot(Set("fare_amount", "total_amount")).filter(brut.columns.contains(_))
    val regles = Seq(
      "tarif_absent" -> "RatecodeID IS NULL",
      "tarif_code_99" -> "RatecodeID = 99",
      "transmission_absente" -> "store_and_fwd_flag IS NULL",
      "passagers_absents" -> "passenger_count IS NULL",
      "passagers_zero" -> "passenger_count = 0",
      "distance_zero" -> "trip_distance = 0",
      "tarif_compteur_negatif" -> "fare_amount < 0",
      "total_negatif" -> "total_amount < 0",
      "zone_depart_a_verifier" -> "PULocationID IS NULL OR PULocationID NOT BETWEEN 1 AND 265 OR PULocationID <> floor(PULocationID)",
      "zone_arrivee_a_verifier" -> "DOLocationID IS NULL OR DOLocationID NOT BETWEEN 1 AND 265 OR DOLocationID <> floor(DOLocationID)",
      "depart_hors_mois" -> s"date_format(tpep_pickup_datetime, 'yyyy-MM') <> '$mois'",
      "composante_tarifaire_absente" -> accessoires.map(n => s"$n IS NULL").mkString(" OR "),
      "composante_tarifaire_negative" -> accessoires.map(n => s"$n < 0").mkString(" OR ")
    )
    if (brut.columns.contains("request_source"))
      regles :+ ("source_demande_absente" -> "request_source IS NULL OR trim(request_source) = ''")
    else regles
  }

  private def nombreSi(condition: Column): Column = count(when(condition, lit(1)))
  private def champs(df: DataFrame) = df.schema.fields.toVector.map(f => (f.name, f.dataType.simpleString))
  private def empreinte(df: DataFrame): Column =
    sum(xxhash64(df.columns.toIndexedSeq.map(col): _*).cast("decimal(38,0)")).as("empreinte")

  private def verifierCopie(spark: SparkSession, chemin: String, attendu: DataFrame,
                           lignes: Long, somme: java.math.BigDecimal): Unit = {
    val relu = spark.read.parquet(chemin)
    require(champs(relu) == champs(attendu), s"Schéma différent à la relecture de $chemin")
    val bilan = relu.agg(count(lit(1)), empreinte(relu)).first()
    require(bilan.getLong(0) == lignes && somme.compareTo(bilan.getDecimal(1)) == 0,
      s"Contenu différent à la relecture de $chemin")
  }

  private def publier(spark: SparkSession, propre: DataFrame, dest: CheminLac, lignes: Long,
                      somme: java.math.BigDecimal): Unit = {
    val fs = dest.getFileSystem(spark.sparkContext.hadoopConfiguration)
    if (!fs.exists(dest)) {
      val temporaire = new CheminLac(s"s3a://${Main.Bucket}/_tmp_exo2/${UUID.randomUUID()}")
      try {
        // Un mois de taxis jaunes tient dans un fichier. La copie finale publie un seul objet S3.
        propre.coalesce(1).write.parquet(temporaire.toString)
        val parties = fs.listStatus(temporaire).filter(s => s.isFile && s.getPath.getName.endsWith(".parquet"))
        require(parties.length == 1, "Un fichier Parquet temporaire était attendu")
        verifierCopie(spark, parties.head.getPath.toString, propre, lignes, somme)
        fs.mkdirs(dest.getParent)
        require(fs.rename(parties.head.getPath, dest) || fs.exists(dest), s"Publication impossible vers $dest")
      } finally {
        fs.delete(temporaire, true)
      }
    }
    // Une relance contrôle aussi un résultat déjà publié. Les autres mois sont indépendants.
    verifierCopie(spark, dest.toString, propre, lignes, somme)
  }

  private def enregistrerBilan(chemin: Path, lignes: Seq[String]): Unit = {
    Files.createDirectories(chemin.getParent)
    val brouillon = Files.createTempFile(chemin.getParent, ".bilan-", ".tmp")
    try {
      Files.write(brouillon, (lignes.mkString("\n") + "\n").getBytes(StandardCharsets.UTF_8))
      Files.move(brouillon, chemin, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
    } finally Files.deleteIfExists(brouillon)
  }

  def main(args: Array[String]): Unit = {
    require(args.length == 1 || (args.length == 2 && args(1) == "--postgres"),
      "Usage : runMain NettoyerTaxisJaunes AAAA-MM [--postgres]")
    val versPostgres = args.length == 2
    val mois = Main.validerMois(args(0))
    val source = Main.cheminLac(mois)
    val dest = new CheminLac(s"s3a://${Main.Bucket}/nyc_clean/${Main.nomFichier(mois)}")
    val spark = Main.creerSpark()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    try {
      val brut = spark.read.parquet(source)
      verifierSchema(brut)
      val blocages = controlesBloquants(brut)
      val alertes = signalements(brut, mois)
      val etiquettes = alertes.map { case (nom, condition) => when(expr(condition), lit(nom)) }
      val propre = brut.withColumn(colonneQualite, array_compact(array(etiquettes: _*)))
        .persist(StorageLevel.MEMORY_AND_DISK)
      val bilanSeulement = Seq("tarif_et_transmission_absents" -> "RatecodeID IS NULL AND store_and_fwd_flag IS NULL")
      val regles = blocages ++ alertes ++ bilanSeulement
      val agregats = Seq(count(lit(1)).as("courses"), empreinte(propre)) ++
        regles.map { case (nom, condition) => nombreSi(expr(condition)).as(nom) }
      val bilan = propre.agg(agregats.head, agregats.tail: _*).first()
      val lignes = bilan.getAs[Long]("courses")
      require(lignes > 0, s"Parquet vide : $source")
      val erreurs = blocages.map(_._1).filter(n => bilan.getAs[Long](n) > 0)
      require(erreurs.isEmpty, erreurs.map(n => s"$n=${bilan.getAs[Long](n)}").mkString("Contrôles en échec : ", ", ", ""))
      val somme = bilan.getAs[java.math.BigDecimal]("empreinte")
      publier(spark, propre, dest, lignes, somme)

      val details = regles.map { case (nom, condition) =>
        val typeRegle = if (blocages.exists(_._1 == nom)) "Bloquante" else if (nom == "tarif_et_transmission_absents") "Bilan" else "Indicateur"
        s"| $typeRegle | `$nom` | `$condition` | ${bilan.getAs[Long](nom)} |"
      }
      val texte = Seq(s"# Taxis jaunes — branche RustFS — $mois", "",
        s"Source `$source`", "", s"Parquet nettoyé et relu `$dest`", "",
        s"**$lignes courses** à l’entrée et à la relecture. Les ${brut.columns.length} colonnes d’origine sont conservées.",
        s"Le schéma et la somme des empreintes XXH64 de toutes les lignes et colonnes relues concordent (`$somme`).", "",
        "Chaque contrôle bloquant doit compter zéro course avant publication. Les autres cas sont conservés dans l’historique.",
        "La colonne `indicateurs_qualite` énumère les observations par course. Une liste vide signifie que les contrôles de signalement sont passés.",
        "Un tarif absent reste NULL. Le code 99 reste identifiable. Les effectifs passagers et les distances à zéro sont signalés. Les montants négatifs conservent leur signe.",
        "Les règles par code reprennent le dictionnaire TLC. Les contrôles de complétude, de cohérence, de valeurs finies et de mois sont les choix de l’équipe.",
        "La source de réservation est conservée en texte. Le dictionnaire TLC de mars 2025 ne précise pas de liste de valeurs pour ce champ.", "",
        "| Type | Contrôle | Condition Spark SQL | Courses |", "|---|---|---|---:|") ++ details ++ Seq("",
        "## Reproduire le résultat", "", "Depuis le dossier de l’exercice 2 avec le Parquet brut du mois dans RustFS,", "",
        "```bash", "docker compose up -d rustfs", "sbt \"runMain NettoyerTaxisJaunes " + mois + "\"", "```", "",
        "Le compartiment RustFS de chaque ordinateur est local. Le collègue peut y charger le fichier brut avec l’exercice 1. Une relance sur le même mois vérifie l’objet existant.",
        "", "[Dictionnaire des taxis jaunes](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) · [Référentiel des zones](https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv)")
      enregistrerBilan(Paths.get("..", "docs", s"bilan_rustfs_$mois.md"), texte)
      println(s"[RUSTFS_OK] mois=$mois brut=$lignes relu=$lignes sortie=$dest")
      if (versPostgres) EntrepotPostgres.charger(propre, mois, lignes)
      propre.unpersist()
    } finally spark.stop()
  }
}
