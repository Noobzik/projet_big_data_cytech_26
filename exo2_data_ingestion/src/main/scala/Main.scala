import org.apache.spark.sql.{DataFrame, SparkSession}
import org.apache.spark.sql.functions._
import org.apache.spark.storage.StorageLevel

object Main {

  def main(args: Array[String]): Unit = {

    val spark = SparkSession.builder()
        .appName("NYC Taxi - Exercise 2 - Branch 1")
        .master("local[*]")
        .config("spark.hadoop.fs.s3a.access.key", "rustfsadmin")
        .config("spark.hadoop.fs.s3a.secret.key", "rustfsadmin")
        .config("spark.hadoop.fs.s3a.endpoint", "http://localhost:9000")
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
        .config(
          "spark.hadoop.fs.s3a.impl",
          "org.apache.hadoop.fs.s3a.S3AFileSystem"
        )
        .getOrCreate()

    spark.sparkContext.setLogLevel("WARN")

    var cachedChecked: DataFrame = null

    try {

      // 1. Lecture des données brutes depuis RustFS

      val inputPath = "s3a://nyc-raw/"

      val outputValid =
        "s3a://nyc-raw/cleaned/branch1/valid/"

      val outputRejected =
        "s3a://nyc-raw/cleaned/branch1/rejected/"

      println("\n========== LECTURE DES DONNEES ==========\n")

      val raw = spark.read
        .format("parquet")
        .load(inputPath)

      println(s"Nombre de colonnes : ${raw.columns.length}")

      // Vérification des colonnes indispensables

      val requiredColumns = Seq(
        "VendorID",
        "payment_type",
        "RatecodeID",
        "store_and_fwd_flag",
        "tpep_pickup_datetime",
        "tpep_dropoff_datetime",
        "trip_distance",
        "PULocationID",
        "DOLocationID",
        "fare_amount",
        "total_amount",
        "passenger_count"
      )

      val missingColumns =
        requiredColumns.filterNot(raw.columns.contains)

      if (missingColumns.nonEmpty) {
        throw new IllegalArgumentException(
          "Colonnes manquantes : " + missingColumns.mkString(", ")
        )
      }

      // 2. Définition des règles de validation

      val validVendor =
        col("VendorID").isNotNull &&
            col("VendorID").isin(1, 2, 6, 7)

      val validPayment =
        col("payment_type").isNotNull &&
            col("payment_type").isin(0, 1, 2, 3, 4, 5, 6)

      val validRatecode =
        col("RatecodeID").isNull ||
            col("RatecodeID").isin(1, 2, 3, 4, 5, 6, 99)

      val validStoreFlag =
        col("store_and_fwd_flag").isNull ||
            col("store_and_fwd_flag").isin("Y", "N")

      val validDates =
        col("tpep_pickup_datetime").isNotNull &&
            col("tpep_dropoff_datetime").isNotNull &&
            col("tpep_dropoff_datetime") >=
                col("tpep_pickup_datetime")

      val validDistance =
        col("trip_distance").isNotNull &&
            col("trip_distance") >= 0

      val validLocations =
        col("PULocationID").isNotNull &&
            col("DOLocationID").isNotNull

      // 3. Construction des motifs de rejet

      val checked = raw.withColumn(
        "_validation_errors",
        concat_ws(
          "; ",
          when(!validVendor, lit("VendorID invalide")),
          when(!validPayment, lit("payment_type invalide")),
          when(!validRatecode, lit("RatecodeID invalide")),
          when(!validStoreFlag, lit("store_and_fwd_flag invalide")),
          when(!validDates, lit("Dates invalides")),
          when(!validDistance, lit("Distance invalide")),
          when(!validLocations, lit("Localisation manquante"))
        )
      ).persist(StorageLevel.MEMORY_AND_DISK)

      cachedChecked = checked

      // 4. Séparation des données valides et rejetées

      val valid =
        checked.filter(col("_validation_errors") === "")

      val rejected =
        checked.filter(col("_validation_errors") =!= "")

      val initialCount = checked.count()
      val validCount = valid.count()
      val rejectedCount = rejected.count()

      println("\n========== RESULTATS DE VALIDATION ==========\n")

      println(s"Lignes initiales : $initialCount")
      println(s"Lignes valides : $validCount")
      println(s"Lignes rejetées : $rejectedCount")

      val conservationRate =
        if (initialCount == 0) 0.0
        else validCount.toDouble / initialCount * 100

      println(f"Taux de conservation : $conservationRate%.2f%%")

      // 5. Analyse des anomalies conservées

      val duration =
        unix_timestamp(col("tpep_dropoff_datetime")) -
            unix_timestamp(col("tpep_pickup_datetime"))

      println("\n========== ANOMALIES SIGNALEES ==========\n")

      valid.select(
        sum(
          when(col("trip_distance") > 100, 1L).otherwise(0L)
        ).alias("distances_superieures_100_miles"),

        sum(
          when(duration === 0, 1L).otherwise(0L)
        ).alias("durees_nulles"),

        sum(
          when(col("fare_amount") < 0, 1L).otherwise(0L)
        ).alias("tarifs_negatifs"),

        sum(
          when(col("total_amount") < 0, 1L).otherwise(0L)
        ).alias("totaux_negatifs"),

        sum(
          when(col("passenger_count").isNull, 1L).otherwise(0L)
        ).alias("passagers_manquants")
      ).show(false)

      // 6. Écriture des résultats dans RustFS

      println("\n========== ECRITURE DANS RUSTFS ==========\n")

      valid
          .drop("_validation_errors")
          .write
          .mode("overwrite")
          .parquet(outputValid)

      rejected
          .write
          .mode("overwrite")
          .parquet(outputRejected)

      println("Données valides : " + outputValid)
      println("Données rejetées : " + outputRejected)

      // 7. Motifs de rejet

      println("\n========== MOTIFS DE REJET ==========\n")

      rejected
          .groupBy("_validation_errors")
          .count()
          .orderBy(desc("count"))
          .show(false)

      // 8. Vérification des fichiers produits

      println("\n========== VERIFICATION FINALE ==========\n")

      val savedValid = spark.read.parquet(outputValid)
      val savedRejected = spark.read.parquet(outputRejected)

      val finalValidCount = savedValid.count()
      val finalRejectedCount = savedRejected.count()

      println(s"Lignes relues (valides) : $finalValidCount")
      println(s"Lignes relues (rejetées) : $finalRejectedCount")

      if (
        finalValidCount != validCount ||
            finalRejectedCount != rejectedCount
      ) {
        throw new RuntimeException(
          "Les comptages après écriture ne correspondent pas."
        )
      }

      println("\nBranche 1 terminée avec succès.")

    } finally {

      if (cachedChecked != null) {
        cachedChecked.unpersist()
      }

      spark.stop()
    }
  }
}
