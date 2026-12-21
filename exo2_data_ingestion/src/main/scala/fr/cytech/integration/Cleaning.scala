package fr.cytech.integration

import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.functions._

object Cleaning {

  /** Garde uniquement les courses conformes au contrat de données TLC. */
  def validate(df: DataFrame, y: Int, m: Int): DataFrame = {
    val pickup  = col("tpep_pickup_datetime")
    val dropoff = col("tpep_dropoff_datetime")

    df
      .filter(pickup.isNotNull && dropoff.isNotNull)
      .filter(dropoff >= pickup)
      // le fichier contient parfois des dates hors du mois annoncé
      .filter(year(pickup) === y && month(pickup) === m)
      .filter(col("trip_distance") > 0)
      .filter(col("passenger_count").between(1, 9))
      .filter(col("fare_amount") >= 0 && col("total_amount") > 0)
      // valeurs absentes du référentiel : exclues (isin renvoie null si la valeur est null)
      .filter(col("VendorID").isin(1, 2, 6, 7))
      .filter(col("RatecodeID").isin(1, 2, 3, 4, 5, 6, 99))
      .filter(col("payment_type").isin(0, 1, 2, 3, 4, 5, 6))
      .filter(col("PULocationID").between(1, 265))
      .filter(col("DOLocationID").between(1, 265))
  }
}