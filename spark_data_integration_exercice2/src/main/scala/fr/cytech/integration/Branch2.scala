package fr.cytech.integration

import java.sql.DriverManager

import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.functions._

/** Exercice 2 - Branche 2 : transformation des données propres au format
  * du modèle en flocon et ingestion dans la table de faits PostgreSQL.
  */
object Branch2 {

  val JdbcUrl: String  = sys.env.getOrElse("POSTGRES_URL",
    "jdbc:postgresql://localhost:5432/nyc_dwh?reWriteBatchedInserts=true")
  val User: String     = sys.env.getOrElse("POSTGRES_USER", "bigdata")
  val Password: String = sys.env.getOrElse("POSTGRES_PASSWORD", "bigdata123")

  /** Transforme les colonnes TLC en colonnes de fact_trip. */
  def toFact(clean: DataFrame): DataFrame = {
    val pickup  = col("tpep_pickup_datetime").cast("timestamp")
    val dropoff = col("tpep_dropoff_datetime").cast("timestamp")
    clean
      .filter(round(col("trip_distance"), 2) > 0) // NUMERIC(8,2) : 0.004 deviendrait 0.00
      .select(
        col("VendorID").cast("short").as("vendor_id"),
        date_format(pickup, "yyyyMMdd").cast("int").as("pickup_date_id"),
        col("RatecodeID").cast("short").as("rate_code_id"),
        col("payment_type").cast("short").as("payment_type_id"),
        col("PULocationID").cast("short").as("pu_zone_id"),
        col("DOLocationID").cast("short").as("do_zone_id"),
        pickup.as("pickup_datetime"),
        dropoff.as("dropoff_datetime"),
        hour(pickup).cast("short").as("pickup_hour"),
        col("store_and_fwd_flag"),
        col("passenger_count").cast("short").as("passenger_count"),
        round(col("trip_distance"), 2).as("trip_distance"),
        round((unix_timestamp(dropoff) - unix_timestamp(pickup)) / 60.0, 2).as("trip_duration_min"),
        col("fare_amount"),
        col("extra"),
        col("mta_tax"),
        col("tip_amount"),
        col("tolls_amount"),
        col("improvement_surcharge"),
        col("congestion_surcharge"),
        col("Airport_fee").as("airport_fee"),
        col("cbd_congestion_fee"),
        col("total_amount")
      )
  }

  /** Bornes de clé date d'un mois AAAA-MM : (AAAAMM01, AAAAMM31). */
  def monthBounds(month: String): (Int, Int) = {
    val base = month.replace("-", "").toInt * 100
    (base + 1, base + 31)
  }

  /** Exécute une requête de mise à jour ou de comptage sur une plage de dates. */
  private def withRange[T](sql: String, month: String)(f: java.sql.PreparedStatement => T): T = {
    val (from, to) = monthBounds(month)
    val conn = DriverManager.getConnection(JdbcUrl, User, Password)
    try {
      val st = conn.prepareStatement(sql)
      st.setInt(1, from)
      st.setInt(2, to)
      f(st)
    } finally conn.close()
  }

  def run(clean: DataFrame, month: String): Unit = {
    val deleted = withRange("DELETE FROM fact_trip WHERE pickup_date_id BETWEEN ? AND ?", month)(_.executeUpdate())
    if (deleted > 0) println(f"[Branche 2] $deleted%,d anciennes lignes de $month supprimees (relance)")

    toFact(clean).write
      .mode("append")
      .format("jdbc")
      .option("url", JdbcUrl)
      .option("dbtable", "fact_trip")
      .option("user", User)
      .option("password", Password)
      .option("driver", "org.postgresql.Driver")
      .option("batchsize", "10000")
      .save()

    val inserted = withRange("SELECT COUNT(*) FROM fact_trip WHERE pickup_date_id BETWEEN ? AND ?", month) { st =>
      val rs = st.executeQuery(); rs.next(); rs.getLong(1)
    }
    println(f"[Branche 2] $inserted%,d courses de $month dans fact_trip")
  }
}
