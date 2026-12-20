import java.sql.{Connection, Date, DriverManager}
import java.util.{Properties, UUID}

import org.apache.spark.sql.{Column, DataFrame, SaveMode}
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types.DecimalType
import org.apache.spark.storage.StorageLevel

import scala.io.Source
import scala.util.Using
import scala.util.control.NonFatal

/** Paramètres partagés avec le service PostgreSQL de Docker Compose. */
final case class ConfigurationPostgres(url: String, utilisateur: String, motDePasse: String,
                                       partitions: Int = 2, tailleLot: Int = 1000) {
  require(partitions > 0 && tailleLot > 0, "Partitions et taille des lots JDBC doivent être positives")

  def proprietes: Properties = {
    val p = new Properties()
    p.setProperty("user", utilisateur)
    p.setProperty("password", motDePasse)
    p.setProperty("driver", "org.postgresql.Driver")
    p.setProperty("reWriteBatchedInserts", "true")
    p.setProperty("connectTimeout", "10")
    p.setProperty("socketTimeout", "300")
    p.setProperty("ApplicationName", "nyc-taxi-ingestion")
    p
  }

  def ouvrir(): Connection = DriverManager.getConnection(url, proprietes)

  override def toString: String = s"ConfigurationPostgres(utilisateur=$utilisateur, partitions=$partitions)"
}

object ConfigurationPostgres {
  def depuisEnvironnement(env: Map[String, String] = sys.env): ConfigurationPostgres = {
    val hote = env.getOrElse("POSTGRES_HOST", "localhost")
    val port = env.getOrElse("POSTGRES_PORT", "5432")
    val base = env.getOrElse("POSTGRES_DB", "taxi_dw")
    ConfigurationPostgres(
      env.getOrElse("POSTGRES_JDBC_URL", s"jdbc:postgresql://$hote:$port/$base"),
      env.getOrElse("POSTGRES_USER", "taxi"),
      env.getOrElse("POSTGRES_PASSWORD", "taxi_local"),
      env.getOrElse("POSTGRES_WRITE_PARTITIONS", "2").toInt,
      env.getOrElse("POSTGRES_BATCH_SIZE", "1000").toInt
    )
  }
}

/** Branche 2 : transformations Spark puis publication transactionnelle dans le flocon SQL. */
object EntrepotPostgres {
  private val montants = Seq(
    "fare_amount" -> "montant_compteur", "extra" -> "supplement", "mta_tax" -> "taxe_mta",
    "tip_amount" -> "pourboire", "tolls_amount" -> "peages",
    "improvement_surcharge" -> "supplement_amelioration", "total_amount" -> "montant_total",
    "congestion_surcharge" -> "supplement_congestion", "Airport_fee" -> "frais_aeroport",
    "cbd_congestion_fee" -> "frais_congestion_cbd"
  )

  /** Une ligne source reste une course, même si son contenu est identique à une autre. */
  def transformer(courses: DataFrame, mois: String, lotId: String): DataFrame = {
    Main.validerMois(mois)
    UUID.fromString(lotId)
    require(courses.columns.contains("indicateurs_qualite"), "La validation de la branche 1 doit précéder l'ingestion")

    def facultative(nom: String): Column =
      if (courses.columns.contains(nom)) col(nom) else lit(null)

    def zone(nom: String): Column =
      when(col(nom).between(1, 265) && col(nom) === floor(col(nom)), col(nom))
        .otherwise(lit(0)).cast("smallint")

    val horairesLocaux = courses
      .withColumn("_depart", col("tpep_pickup_datetime").cast("timestamp_ntz"))
      .withColumn("_arrivee", col("tpep_dropoff_datetime").cast("timestamp_ntz"))

    val dimensions = Seq(
      lit(lotId).as("lot_id"),
      lit(Date.valueOf(s"$mois-01")).as("mois_source"),
      // L'identifiant est conservé dans le cache du lot avant l'écriture JDBC.
      monotonically_increasing_id().as("ligne_source"),
      col("VendorID").cast("smallint").as("fournisseur_id"),
      coalesce(col("RatecodeID"), lit(0)).cast("smallint").as("tarif_id"),
      col("payment_type").cast("smallint").as("paiement_id"),
      col("store_and_fwd_flag").as("transmission"),
      zone("PULocationID").as("zone_depart_id"),
      zone("DOLocationID").as("zone_arrivee_id"),
      to_date(col("_depart")).as("date_depart"),
      to_date(col("_arrivee")).as("date_arrivee"),
      col("_depart").as("depart"), col("_arrivee").as("arrivee"),
      hour(col("_depart")).cast("smallint").as("heure_depart"),
      col("passenger_count").cast("int").as("nombre_passagers"),
      col("trip_distance").cast(DecimalType(18, 6)).as("distance_miles"),
      (expr("timestampdiff(MICROSECOND, _depart, _arrivee)") / lit(1000000))
        .cast(DecimalType(18, 6)).as("duree_secondes")
    )
    val mesures = montants.map { case (source, cible) =>
      facultative(source).cast(DecimalType(18, 2)).as(cible)
    }
    horairesLocaux.select((dimensions ++ mesures ++ Seq(
      facultative("request_source").cast("string").as("source_demande"),
      col("indicateurs_qualite")
    )): _*)
  }

  private def executer(connexion: Connection, sql: String): Unit =
    Using.resource(connexion.createStatement())(_.execute(sql))

  private def scalaire(connexion: Connection, sql: String): Long =
    Using.resource(connexion.createStatement()) { requete =>
      Using.resource(requete.executeQuery(sql)) { resultat =>
        resultat.next()
        resultat.getLong(1)
      }
    }

  /**
   * Ne publie que le lot terminé. Le verrou sérialise la mise à jour des dimensions
   * et des mois ; une erreur SQL restaure intégralement le chargement précédent.
   */
  def publierLot(connexion: Connection, lotId: String, mois: String,
                 lignesAttendues: Long, cheminSource: String): Unit = {
    require(lignesAttendues > 0, "Un lot vide ne doit pas remplacer un mois existant")
    connexion.setAutoCommit(false)
    try {
      executer(connexion, "SELECT pg_advisory_xact_lock(202612, 2)")
      Using.resource(connexion.prepareStatement(
        """CREATE TEMP TABLE lot_a_publier ON COMMIT DROP AS
          |SELECT DISTINCT ON (ligne_source) * FROM taxi.staging_course
          |WHERE lot_id = ? ORDER BY ligne_source""".stripMargin)) { requete =>
        requete.setString(1, lotId)
        requete.execute()
      }
      require(scalaire(connexion, "SELECT COUNT(*) FROM lot_a_publier") == lignesAttendues,
        "Le nombre de lignes du staging diffère de celui du Parquet validé")
      Using.resource(connexion.prepareStatement(
        "SELECT COUNT(*) FROM lot_a_publier WHERE mois_source <> ?")) { requete =>
        requete.setDate(1, Date.valueOf(s"$mois-01"))
        Using.resource(requete.executeQuery()) { resultat =>
          resultat.next()
          require(resultat.getLong(1) == 0, "Le lot contient un autre mois source")
        }
      }
      Using.resource(connexion.prepareStatement(
        """INSERT INTO taxi.chargement_mensuel (mois_source, lot_id, chemin_source, nombre_courses)
          |VALUES (?, ?, ?, ?) ON CONFLICT (mois_source) DO UPDATE SET
          |lot_id = EXCLUDED.lot_id, chemin_source = EXCLUDED.chemin_source,
          |nombre_courses = EXCLUDED.nombre_courses, charge_le = CURRENT_TIMESTAMP""".stripMargin)) { requete =>
        requete.setDate(1, Date.valueOf(s"$mois-01"))
        requete.setString(2, lotId)
        requete.setString(3, cheminSource)
        requete.setLong(4, lignesAttendues)
        requete.executeUpdate()
      }
      val sql = Using.resource(Source.fromResource("chargement.sql"))(_.mkString)
      executer(connexion, sql)
      Using.resource(connexion.prepareStatement("SELECT COUNT(*) FROM taxi.fait_course WHERE mois_source = ?")) { requete =>
        requete.setDate(1, Date.valueOf(s"$mois-01"))
        Using.resource(requete.executeQuery()) { resultat =>
          resultat.next()
          require(resultat.getLong(1) == lignesAttendues, "Nombre de faits incorrect après publication")
        }
      }
      connexion.commit()
    } catch {
      case NonFatal(erreur) =>
        connexion.rollback()
        throw erreur
    } finally connexion.setAutoCommit(true)
  }

  def charger(courses: DataFrame, mois: String, lignesAttendues: Long,
              config: ConfigurationPostgres = ConfigurationPostgres.depuisEnvironnement()): Unit = {
    val lotId = UUID.randomUUID().toString
    val staging = transformer(courses, mois, lotId).persist(StorageLevel.MEMORY_AND_DISK)
    try {
      Using.resource(config.ouvrir()) { connexion =>
        // Empêche Spark de créer lui-même une table dépourvue du contrat SQL de l'exercice 3.
        executer(connexion, "SELECT 1 FROM taxi.staging_course LIMIT 0")
        executer(connexion, "SELECT 1 FROM taxi.fait_course LIMIT 0")
        try {
          require(staging.count() == lignesAttendues, "Les transformations ont modifié le nombre de courses")
          staging.coalesce(config.partitions).write.mode(SaveMode.Append)
            .option("batchsize", config.tailleLot.toString)
            .option("numPartitions", config.partitions.toString)
            .option("isolationLevel", "READ_COMMITTED")
            .jdbc(config.url, "taxi.staging_course", config.proprietes)
          publierLot(connexion, lotId, mois, lignesAttendues, Main.cheminLac(mois))
          println(s"[POSTGRES_OK] mois=$mois courses=$lignesAttendues lot=$lotId")
        } finally {
          // En cas d'arrêt brutal du processus, un staging orphelin reste sans effet sur les faits.
          try {
            Using.resource(connexion.prepareStatement("DELETE FROM taxi.staging_course WHERE lot_id = ?")) { requete =>
              requete.setString(1, lotId)
              requete.executeUpdate()
            }
          } catch {
            case NonFatal(erreur) => System.err.println(s"Staging du lot $lotId à nettoyer : ${erreur.getMessage}")
          }
        }
      }
    } finally staging.unpersist()
  }
}
