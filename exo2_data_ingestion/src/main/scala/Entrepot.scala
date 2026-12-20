import java.sql.{DriverManager, PreparedStatement}
import org.apache.spark.sql.{Column, DataFrame, SparkSession}
import org.apache.spark.sql.functions._

/** Branche 2 : chargement des courses conformes dans le Data Warehouse
  * (tables créées par exo3_sql_olap/creation.sql). Le job remplit dim_date puis fait_course ;
  * les autres dimensions viennent de exo3_sql_olap/insertion.sql.
  */
object Entrepot {
  val TableFaits = "fait_course"
  val TableDates = "dim_date"

  private def jdbc: Map[String, String] = Map(
    "url" -> Config.JdbcUrl,
    "user" -> Config.JdbcUser,
    "password" -> Config.JdbcPassword,
    "driver" -> "org.postgresql.Driver"
  )

  /** Dimension temps : une ligne par jour où commence au moins une course,
    * avec les colonnes de dim_date. jour_semaine vaut 1 le lundi et 7 le dimanche.
    */
  def dimDate(courses: DataFrame): DataFrame = {
    val jour = col("date_complete")
    val jourSemaine = expr("weekday(date_complete)") + 1 // weekday : 0 = lundi
    courses
      .select(to_date(col("tpep_pickup_datetime")).as("date_complete"))
      .distinct()
      .select(
        date_format(jour, "yyyyMMdd").cast("int").as("date_id"),
        jour,
        year(jour).cast("smallint").as("annee"),
        quarter(jour).cast("smallint").as("trimestre"),
        month(jour).cast("smallint").as("mois"),
        dayofmonth(jour).cast("smallint").as("jour"),
        jourSemaine.cast("smallint").as("jour_semaine"),
        (jourSemaine >= 6).as("est_weekend")
      )
  }

  /** Ajoute à dim_date les dates du mois qui n'y sont pas encore et rend leur nombre.
    * Les dates déjà présentes sont gardées : relancer le job ne crée pas de doublons, et
    * les courses déjà chargées gardent leur date.
    */
  def chargerDates(spark: SparkSession, dates: DataFrame, mois: String): Long = {
    val (debut, fin) = bornesDuMois(mois)
    val presentes = spark.read.format("jdbc").options(jdbc)
      .option("query", s"SELECT date_id FROM $TableDates WHERE date_id BETWEEN $debut AND $fin")
      .load()
    val nouvelles = dates.join(presentes, Seq("date_id"), "left_anti").cache()
    val n = nouvelles.count()
    nouvelles.write.mode("append").format("jdbc").options(jdbc)
      .option("dbtable", TableDates)
      .save()
    nouvelles.unpersist()
    n
  }

  private def montant(c: String): Column = col(c).cast("decimal(10,2)").as(c)

  /** Transforme les courses conformes au format de la table fait_course. */
  def versModele(conformes: DataFrame): DataFrame = {
    val cbd =
      if (conformes.columns.exists(_.equalsIgnoreCase("cbd_congestion_fee"))) montant("cbd_congestion_fee")
      else lit(0).cast("decimal(10,2)").as("cbd_congestion_fee")
    val dureeSecondes = expr("timestampdiff(SECOND, tpep_pickup_datetime, tpep_dropoff_datetime)")

    conformes.select(
      col("VendorID").cast("smallint").as("vendor_id"),
      date_format(col("tpep_pickup_datetime"), "yyyyMMdd").cast("int").as("date_id"),
      col("PULocationID").cast("smallint").as("pu_location_id"),
      col("DOLocationID").cast("smallint").as("do_location_id"),
      col("RatecodeID").cast("smallint").as("rate_code_id"),
      col("payment_type").cast("smallint").as("payment_type_id"),
      col("tpep_pickup_datetime").as("pickup_datetime"),
      col("tpep_dropoff_datetime").as("dropoff_datetime"),
      (col("store_and_fwd_flag") === "Y").as("store_and_fwd"),
      col("passenger_count").cast("smallint").as("passenger_count"),
      montant("trip_distance"),
      (dureeSecondes / 60).cast("decimal(10,2)").as("duree_minutes"),
      montant("fare_amount"),
      montant("extra"),
      montant("mta_tax"),
      montant("tip_amount"),
      montant("tolls_amount"),
      montant("improvement_surcharge"),
      montant("congestion_surcharge"),
      montant("airport_fee"),
      cbd,
      montant("total_amount")
    )
  }

  /** Charge les courses d'un mois dans fait_course. Les courses de ce mois déjà présentes
    * sont d'abord supprimées : relancer le job pour un mois ne crée pas de doublons.
    */
  def charger(modele: DataFrame, mois: String): Unit = {
    // Échoue aussi si la table n'existe pas, ce qui évite que Spark la crée sans contraintes
    val supprimees = requeteSurLeMois(s"DELETE FROM $TableFaits WHERE date_id BETWEEN ? AND ?", mois)(_.executeUpdate())
    println(s"Courses de $mois déjà présentes et supprimées : $supprimees")

    modele.write.mode("append").format("jdbc").options(jdbc)
      .option("dbtable", TableFaits)
      .option("batchsize", "10000")
      .save()
  }

  /** Nombre de lignes d'un mois dans une table qui a une colonne date_id. */
  def compter(table: String, mois: String): Long =
    requeteSurLeMois(s"SELECT count(*) FROM $table WHERE date_id BETWEEN ? AND ?", mois) { st =>
      val rs = st.executeQuery()
      rs.next()
      rs.getLong(1)
    }

  /** "2024-01" donne (20240101, 20240131) au format de dim_date.date_id. */
  def bornesDuMois(mois: String): (Int, Int) = {
    val base = mois.replace("-", "").toInt * 100
    (base + 1, base + 31)
  }

  /** Exécute une requête dont les deux paramètres sont les bornes du mois. */
  private def requeteSurLeMois[T](sql: String, mois: String)(f: PreparedStatement => T): T = {
    val (debut, fin) = bornesDuMois(mois)
    val conn = DriverManager.getConnection(Config.JdbcUrl, Config.JdbcUser, Config.JdbcPassword)
    try {
      val st = conn.prepareStatement(sql)
      st.setInt(1, debut)
      st.setInt(2, fin)
      f(st)
    } finally conn.close()
  }
}
