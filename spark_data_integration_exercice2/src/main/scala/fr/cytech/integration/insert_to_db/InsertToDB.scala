package fr.cytech.integration.insert_to_db

import java.util.Properties
import org.apache.spark.sql.{DataFrame, SaveMode, SparkSession}
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types._

import fr.cytech.integration.utils._

/** Branche 2 de l'exercice 2 : insertion dans la base de données PostgresSQL
  */
object InsertToDB extends AppLogger {

  /** Fonction d'itinitialisation de la classe d'insertion dans la base de
    * données.
    *
    * @param spark
    *   session spark acutel
   * @param credentials identifiants de connexion
    */
  def ready(spark: SparkSession, credentials: Map[String, String]): Unit = {
    log(LogLevel.Info, LogScope.Lifecycle)(
      "Insertion des données dans la base SQL"
    )
    val connectionProperties = new Properties()
    connectionProperties.put("user", credentials("jdbcUsername"))
    connectionProperties.put("password", credentials("jdbcPassword"))
    connectionProperties.put("driver", "org.postgresql.Driver")
    connectionProperties.put("reWriteBatchedInserts", "true")

    insert_to_db(spark, connectionProperties)
  }

  /** Convertit les données de types scala vers PostgresSQL (cast des Int en
    * ShortType) pour ensuite les ajouter a la BDD Postgres (en suivant le
    * modèle en flocon)
    *
    * @param spark
    *   session spark actuel
    * @param connectionProperties
    *   Propriétés de la connexion à postgresSQL
    */
  def insert_to_db(
      spark: SparkSession,
      connectionProperties: Properties
  ): Unit = {
    val jdbcUrl = Config.getSetting("postgres_url").asString

    log(LogLevel.Info, LogScope.Detail)(
      "Conversion des données de scala vers postgres"
    )
    // Lecture des données déjà nettoyées (Parquet) sur le bucket RustFS
    // Les différents parkets sont assemblés en un seul pour former un dataframe complet
    val rawDf = spark.read.parquet(Config.getSetting("nyc_bucket").asString + Config.getSetting("processed_path").asString)

    // Alignement des types Spark vers les types PostgreSQL
    val preparedDf = rawDf
      .withColumn(
        "pickup_ts",
        date_trunc("minute", col("tpep_pickup_datetime")).cast(TimestampType)
      )
      .withColumn(
        "dropoff_ts",
        date_trunc("minute", col("tpep_dropoff_datetime")).cast(TimestampType)
      )
      .withColumn("vendor_s", col("VendorID").cast(ShortType))
      .withColumn("rate_s", col("RatecodeID").cast(ShortType))
      .withColumn("pay_s", col("payment_type").cast(ShortType))
      .withColumn("pu_s", col("PULocationID").cast(ShortType))
      .withColumn("do_s", col("DOLocationID").cast(ShortType))

    preparedDf.cache() // Mise en cache pour évité de perdre le dataframe

    // Alimentation de dim_time (évite les violations de clé étrangère sur les timestamps)
    val existingTimes = spark.read
      .jdbc(jdbcUrl, "dim_time", connectionProperties)
      .select(col("time_id"))

    val distinctTimestamps = preparedDf
      .select(col("pickup_ts").as("time_id"))
      .union(preparedDf.select(col("dropoff_ts").as("time_id")))
      .distinct()

    val newDimTimeDf = distinctTimestamps
      .join(existingTimes, Seq("time_id"), "left_anti")
      .withColumn("year", year(col("time_id")).cast(ShortType))
      .withColumn(
        "hm_id",
        (hour(col("time_id")) * 100 + minute(col("time_id"))).cast(ShortType)
      )
      .withColumn(
        "md_id",
        (month(col("time_id")) * 100 + dayofmonth(col("time_id")))
          .cast(ShortType)
      )
      .select("time_id", "year", "hm_id", "md_id")

    if (!newDimTimeDf.isEmpty) {
      log(LogLevel.Info, LogScope.Step)(
        "Insertion des nouveaux créneaux dans dim_time"
      )
      newDimTimeDf.write
        .mode(SaveMode.Append)
        .option("batchsize", "10000")
        .jdbc(jdbcUrl, "dim_time", connectionProperties)
    }

    // Préparation et insertion directe dans fact_trip
    val factTripDf = preparedDf.select(
      col("vendor_s").as("vendorid"),
      col("pickup_ts").as("tpep_pickup_datetime"),
      col("dropoff_ts").as("tpep_dropoff_datetime"),
      col("passenger_count").as("passenger_count"),
      col("trip_distance").as("trip_distance"),
      col("rate_s").as("ratecodeid"),
      col("store_and_fwd_flag").as("store_and_fwd_flag"),
      col("pu_s").as("pulocationid"),
      col("do_s").as("dolocationid"),
      col("pay_s").as("payment_type"),
      col("fare_amount").cast(DecimalType(10, 2)),
      col("extra").cast(DecimalType(10, 2)),
      col("mta_tax").cast(DecimalType(10, 2)),
      col("tip_amount").cast(DecimalType(10, 2)),
      col("tolls_amount").cast(DecimalType(10, 2)),
      col("improvement_surcharge").cast(DecimalType(10, 2)),
      col("total_amount").cast(DecimalType(10, 2)),
      col("congestion_surcharge").cast(DecimalType(10, 2)),
      col("Airport_fee").cast(DecimalType(10, 2)).as("airport_fee"),
      col("cbd_congestion_fee").cast(DecimalType(10, 2))
    )

    log(LogLevel.Info, LogScope.Step)("Insertion des trajets dans fact_trip")
    factTripDf
      .coalesce(4)
      .write
      .mode(SaveMode.Append)
      .option("batchsize", "20000")
      .jdbc(jdbcUrl, "fact_trip", connectionProperties)

    val nb_lines: Long = factTripDf.count()
    log(LogLevel.Info, LogScope.Lifecycle)(
      s"Les données on bien été inséré : ${nb_lines} lignes on été inséré dans la base de données."
    )

    preparedDf.unpersist() // retire le dataframe du cache
  }
}
