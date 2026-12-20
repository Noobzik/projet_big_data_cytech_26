package fr.cytech.testUtils

import java.time.LocalDateTime

/**
 * Représente une ligne du dataframe attendu.
 * Est utilisé lors des tests de fonctions de validation
 * @param VendorID
 * @param tpep_pickup_datetime
 * @param tpep_dropoff_datetime
 * @param passenger_count
 * @param trip_distance
 * @param RatecodeID
 * @param store_and_fwd_flag
 * @param PULocationID
 * @param DOLocationID
 * @param payment_type
 * @param fare_amount
 * @param extra
 * @param mta_tax
 * @param tip_amount
 * @param tolls_amount
 * @param improvement_surcharge
 * @param total_amount
 * @param congestion_surcharge
 * @param airport_fee
 * @param cbd_congestion_fee
 */
case class TaxiTrip(
                     VendorID: Option[Int],
                     tpep_pickup_datetime: Option[LocalDateTime],
                     tpep_dropoff_datetime: Option[LocalDateTime],
                     passenger_count: Option[Long],
                     trip_distance: Option[Double],
                     RatecodeID: Option[Long],
                     store_and_fwd_flag: Option[String],
                     PULocationID: Option[Int],
                     DOLocationID: Option[Int],
                     payment_type: Option[Long],
                     fare_amount: Option[Double],
                     extra: Option[Double],
                     mta_tax: Option[Double],
                     tip_amount: Option[Double],
                     tolls_amount: Option[Double],
                     improvement_surcharge: Option[Double],
                     total_amount: Option[Double],                     // ne doit pas être null => Machine learning !
                     congestion_surcharge: Option[Double],
                     airport_fee: Option[Double],
                     cbd_congestion_fee: Option[Double],
                     source_month: Option[String]
)