package fr.cytech.integration

import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.functions.{col, lit}
import org.apache.spark.sql.types._

/** Schéma d'une course selon le contrat (dictionnaire de données des taxis jaunes de la TLC).
  *
  * Les fichiers mensuels varient. `request_source` n'existe qu'à partir de juin 2026 et `airport_fee` s'écrit
  * `Airport_fee` dans les fichiers. On ramène donc chaque mois au même schéma avant de le valider, avec les noms du
  * dictionnaire, les mêmes types, et null pour les colonnes absentes.
  */
object TripSchema {

  /** Colonnes du contrat, dans l'ordre du dictionnaire, avec le type retenu. */
  val Columns: Seq[(String, DataType)] = Seq(
    "VendorID" -> IntegerType,
    "tpep_pickup_datetime" -> TimestampNTZType, // date et heure locales de New York, sans fuseau horaire
    "tpep_dropoff_datetime" -> TimestampNTZType,
    "passenger_count" -> IntegerType,
    "trip_distance" -> DoubleType,
    "RatecodeID" -> IntegerType,
    "store_and_fwd_flag" -> StringType,
    "PULocationID" -> IntegerType,
    "DOLocationID" -> IntegerType,
    "payment_type" -> IntegerType,
    "fare_amount" -> DoubleType,
    "extra" -> DoubleType,
    "mta_tax" -> DoubleType,
    "tip_amount" -> DoubleType,
    "tolls_amount" -> DoubleType,
    "improvement_surcharge" -> DoubleType,
    "total_amount" -> DoubleType,
    "congestion_surcharge" -> DoubleType,
    "airport_fee" -> DoubleType,
    "cbd_congestion_fee" -> DoubleType,
    "request_source" -> StringType
  )

  val ColumnNames: Seq[String] = Columns.map(_._1)

  /** Ramène un mois brut au schéma du contrat. Les noms sont comparés sans tenir compte de la casse. */
  def normalize(raw: DataFrame): DataFrame = {
    val available = raw.columns.map(name => name.toLowerCase -> name).toMap
    val columns = Columns.map { case (name, dataType) =>
      available.get(name.toLowerCase) match {
        case Some(actual) => col(s"`$actual`").cast(dataType).as(name)
        case None => lit(null).cast(dataType).as(name)
      }
    }
    raw.select(columns: _*)
  }

  /** Colonnes du contrat absentes d'un fichier brut (pour le signaler dans les logs). */
  def missingColumns(raw: DataFrame): Seq[String] = {
    val available = raw.columns.map(_.toLowerCase).toSet
    ColumnNames.filterNot(name => available.contains(name.toLowerCase))
  }
}
