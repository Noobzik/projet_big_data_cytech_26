package fr.cytech.integration

import org.apache.spark.sql.functions._

/** Exploration d'un fichier brut, pour définir les règles de nettoyage.
  * Usage : sbt "runMain fr.cytech.integration.Explore [chemin s3a]"
  */
object Explore {

  def main(args: Array[String]): Unit = {
    val path  = if (args.nonEmpty) args(0) else "s3a://datalake/nyc_raw/yellow_tripdata_2025-01.parquet"
    val spark = SparkSessionFactory.create("NYC Taxi - Exploration")
    val df    = spark.read.parquet(path)

    println(s"\n===== FICHIER : $path")
    println(s"===== NOMBRE DE LIGNES : ${df.count()}")

    println("\n===== SCHEMA")
    df.printSchema()

    println("===== VALEURS NULLES PAR COLONNE")
    df.select(df.columns.map(c => sum(col(c).isNull.cast("long")).alias(c)): _*).show(1, 0, vertical = true)

    println("===== VALEURS DES COLONNES CATEGORIELLES")
    Seq("VendorID", "RatecodeID", "store_and_fwd_flag", "payment_type", "passenger_count")
      .filter(df.columns.contains)
      .foreach(c => df.groupBy(c).count().orderBy(c).show(30, truncate = false))

    println("===== STATISTIQUES DES COLONNES NUMERIQUES")
    val numeric = Seq("trip_distance", "fare_amount", "tip_amount", "tolls_amount", "total_amount")
      .filter(df.columns.contains)
    df.select(numeric.map(col): _*)
      .summary("min", "1%", "25%", "50%", "75%", "99%", "max")
      .show(truncate = false)

    println("===== MOIS DES DATES DE PRISE EN CHARGE")
    df.groupBy(date_format(col("tpep_pickup_datetime"), "yyyy-MM").alias("mois"))
      .count().orderBy("mois").show(50, truncate = false)

    println("===== ANOMALIES")
    val checks = Seq(
      "distance <= 0"              -> (col("trip_distance") <= 0),
      "fare_amount < 0"            -> (col("fare_amount") < 0),
      "total_amount <= 0"          -> (col("total_amount") <= 0),
      "depose avant/egale prise"   -> (col("tpep_dropoff_datetime") <= col("tpep_pickup_datetime")),
      "duree > 24 h"               -> ((unix_timestamp(col("tpep_dropoff_datetime")) - unix_timestamp(col("tpep_pickup_datetime"))) > 86400),
      "passagers = 0"              -> (col("passenger_count") === 0)
    )
    checks.foreach { case (label, cond) => println(f"$label%-28s : ${df.filter(cond).count()}%,d") }

    spark.stop()
  }
}
