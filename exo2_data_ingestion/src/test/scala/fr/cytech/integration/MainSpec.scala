package fr.cytech.integration

import org.apache.spark.sql.functions.lit
import org.apache.spark.sql.types.{DecimalType, DoubleType, IntegerType, TimestampType}
import org.apache.spark.sql.{DataFrame, SparkSession}
import org.scalatest.BeforeAndAfterAll
import org.scalatest.funsuite.AnyFunSuite

import java.sql.Timestamp
import java.util.TimeZone

/**
 * Schéma brut simulant un fichier Parquet NYC TLC Yellow Taxi
 * (casse mixte et entiers Long pour vérifier les casts dans cleanYellowTaxiData).
 */
case class RawTrip(
                    VendorID: Option[Int],
                    tpep_pickup_datetime: Timestamp,
                    tpep_dropoff_datetime: Timestamp,
                    passenger_count: Option[Long],
                    trip_distance: Option[Double],
                    RatecodeID: Option[Long],
                    store_and_fwd_flag: String,
                    PULocationID: Option[Int],
                    DOLocationID: Option[Int],
                    payment_type: Option[Long],
                    fare_amount: Option[Double],
                    extra: Option[Double],
                    mta_tax: Option[Double],
                    tip_amount: Option[Double],
                    tolls_amount: Option[Double],
                    improvement_surcharge: Option[Double],
                    congestion_surcharge: Option[Double],
                    Airport_fee: Option[Double],
                    cbd_congestion_fee: Option[Double],
                    total_amount: Option[Double]
                  )

class MainSpec extends AnyFunSuite with BeforeAndAfterAll {

  private var spark: SparkSession        = _
  private var previousTimeZone: TimeZone = _

  override protected def beforeAll(): Unit = {
    previousTimeZone = TimeZone.getDefault
    // Aligne la JVM sur UTC comme dans Main.main pour éviter tout décalage de Timestamp.valueOf
    TimeZone.setDefault(TimeZone.getTimeZone("UTC"))

    spark = SparkSession.builder()
      .appName("NYC Taxi - Exercice 2 Unit Tests")
      .master("local[1]")
      .config("spark.ui.enabled", "false")
      .config("spark.sql.session.timeZone", "UTC")
      .config("spark.sql.shuffle.partitions", "2")
      .config("spark.sql.ansi.enabled", "false")
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
  }

  override protected def afterAll(): Unit = {
    if (spark != null) spark.stop()
    if (previousTimeZone != null) TimeZone.setDefault(previousTimeZone)
  }

  private def ts(value: String): Timestamp = Timestamp.valueOf(value)

  private def bd(value: String): java.math.BigDecimal = new java.math.BigDecimal(value)

  private def createRawDf(rows: Seq[RawTrip]): DataFrame = {
    val localSpark = spark
    import localSpark.implicits._
    localSpark.createDataFrame(rows)
  }

  private def baseTrip(
                        pickup: String = "2026-08-15 10:00:00",
                        dropoff: String = "2026-08-15 10:15:30"
                      ): RawTrip =
    RawTrip(
      VendorID = Some(2),
      tpep_pickup_datetime = ts(pickup),
      tpep_dropoff_datetime = ts(dropoff),
      passenger_count = Some(2L),
      trip_distance = Some(3.5),
      RatecodeID = Some(1L),
      store_and_fwd_flag = "N",
      PULocationID = Some(161),
      DOLocationID = Some(236),
      payment_type = Some(1L),
      fare_amount = Some(15.5),
      extra = Some(1.0),
      mta_tax = Some(0.5),
      tip_amount = Some(3.0),
      tolls_amount = Some(0.0),
      improvement_surcharge = Some(1.0),
      congestion_surcharge = Some(2.5),
      Airport_fee = Some(0.0),
      cbd_congestion_fee = Some(0.75),
      total_amount = Some(24.25)
    )

  // --- 1. Validation CLI dans Main.main ---

  test("main rejette les arguments ne contenant que des espaces et virgules") {
    assertThrows[IllegalArgumentException] {
      Main.main(Array("   ,  "))
    }
  }

  // --- 2. Normalisation, enrichissement et filtrage (cleanYellowTaxiData) ---

  test("cleanYellowTaxiData normalise les colonnes, store_and_fwd_flag et calcule les colonnes derivees") {
    val rawDf = createRawDf(
      Seq(
        baseTrip("2026-08-15 10:00:00", "2026-08-15 10:15:30").copy(store_and_fwd_flag = " n "),
        baseTrip("2026-08-15 12:00:00", "2026-08-15 12:01:00").copy(store_and_fwd_flag = "y")
      )
    )
      .withColumnRenamed("VendorID", "  VendorID  ")
      .withColumnRenamed("Airport_fee", " Airport_fee ")

    val cleaned = Main.cleanYellowTaxiData(rawDf, maxValidYear = 2026)

    val expectedCols = Seq(
      "vendor_id",
      "tpep_pickup_datetime",
      "tpep_dropoff_datetime",
      "passenger_count",
      "trip_distance",
      "ratecode_id",
      "store_and_fwd_flag",
      "pu_location_id",
      "do_location_id",
      "payment_type",
      "fare_amount",
      "extra",
      "mta_tax",
      "tip_amount",
      "tolls_amount",
      "improvement_surcharge",
      "congestion_surcharge",
      "airport_fee",
      "cbd_congestion_fee",
      "total_amount",
      "trip_duration_minutes",
      "pickup_year",
      "pickup_month"
    )
    assert(cleaned.columns.toSeq == expectedCols)

    assert(cleaned.schema("vendor_id").dataType == IntegerType)
    assert(cleaned.schema("passenger_count").dataType == IntegerType)
    assert(cleaned.schema("ratecode_id").dataType == IntegerType)
    assert(cleaned.schema("pu_location_id").dataType == IntegerType)
    assert(cleaned.schema("do_location_id").dataType == IntegerType)
    assert(cleaned.schema("payment_type").dataType == IntegerType)
    assert(cleaned.schema("pickup_year").dataType == IntegerType)
    assert(cleaned.schema("pickup_month").dataType == IntegerType)
    assert(cleaned.schema("tpep_pickup_datetime").dataType == TimestampType)
    assert(cleaned.schema("trip_distance").dataType == DoubleType)
    assert(cleaned.schema("trip_duration_minutes").dataType == DoubleType)
    assert(cleaned.schema("airport_fee").dataType == DoubleType)

    val rows = cleaned.collect().sortBy(_.getAs[Timestamp]("tpep_pickup_datetime").getTime)
    assert(rows.length == 2)

    assert(rows(0).getAs[String]("store_and_fwd_flag") == "N")
    assert(rows(0).getAs[Double]("trip_duration_minutes") == 15.5)
    assert(rows(0).getAs[Int]("pickup_year") == 2026)
    assert(rows(0).getAs[Int]("pickup_month") == 8)

    assert(rows(1).getAs[String]("store_and_fwd_flag") == "Y")
    assert(rows(1).getAs[Double]("trip_duration_minutes") == 1.0)
  }

  test("cleanYellowTaxiData remplace les colonnes optionnelles absentes ou nulles par 0.0") {
    val withNulls = createRawDf(
      Seq(
        baseTrip().copy(
          congestion_surcharge = None,
          Airport_fee = None,
          cbd_congestion_fee = None
        )
      )
    )
    val rowFromNulls = Main.cleanYellowTaxiData(withNulls, maxValidYear = 2026).head()
    assert(rowFromNulls.getAs[Double]("congestion_surcharge") == 0.0)
    assert(rowFromNulls.getAs[Double]("airport_fee") == 0.0)
    assert(rowFromNulls.getAs[Double]("cbd_congestion_fee") == 0.0)

    val withDroppedCols = createRawDf(Seq(baseTrip()))
      .drop("congestion_surcharge", "Airport_fee", "cbd_congestion_fee")
    val rowFromDropped = Main.cleanYellowTaxiData(withDroppedCols, maxValidYear = 2026).head()
    assert(rowFromDropped.getAs[Double]("congestion_surcharge") == 0.0)
    assert(rowFromDropped.getAs[Double]("airport_fee") == 0.0)
    assert(rowFromDropped.getAs[Double]("cbd_congestion_fee") == 0.0)
  }

  test("cleanYellowTaxiData conserve les bornes valides et les codes TLC etendus") {
    val boundaryRows = Seq(
      baseTrip("2026-08-15 00:00:00", "2026-08-16 00:00:00").copy(
        VendorID = Some(6),
        RatecodeID = Some(99),
        payment_type = Some(0),
        passenger_count = Some(1L),
        trip_distance = Some(0.01),
        PULocationID = Some(1),
        DOLocationID = Some(265),
        extra = Some(0.0),
        mta_tax = Some(0.0),
        tip_amount = Some(0.0),
        tolls_amount = Some(0.0),
        improvement_surcharge = Some(0.0),
        congestion_surcharge = Some(0.0),
        Airport_fee = Some(0.0),
        cbd_congestion_fee = Some(0.0),
        total_amount = Some(0.01)
      ),
      baseTrip("2026-08-15 01:00:00", "2026-08-15 01:10:00").copy(
        VendorID = Some(7),
        RatecodeID = Some(6),
        payment_type = Some(5),
        passenger_count = Some(6L),
        trip_distance = Some(200.0),
        store_and_fwd_flag = "y"
      ),
      baseTrip("2009-01-01 00:00:00", "2009-01-01 00:05:00").copy(
        VendorID = Some(1),
        RatecodeID = Some(1),
        payment_type = Some(6)
      )
    )

    val cleaned = Main.cleanYellowTaxiData(createRawDf(boundaryRows), maxValidYear = 2026)
    assert(cleaned.count() == 3)
  }

  test("cleanYellowTaxiData rejette chaque anomalie du contrat NYC TLC") {
    val valid = baseTrip("2026-08-15 10:00:00", "2026-08-15 10:15:30")

    val invalids = Seq(
      baseTrip("2026-08-15 11:01:00", "2026-08-15 11:10:00").copy(VendorID = Some(3)),
      baseTrip("2026-08-15 11:02:00", "2026-08-15 11:10:00").copy(VendorID = None),
      baseTrip("2026-08-15 11:03:00", "2026-08-15 11:10:00").copy(tpep_pickup_datetime = null),
      baseTrip("2026-08-15 11:04:00", "2026-08-15 11:10:00").copy(tpep_dropoff_datetime = null),
      baseTrip("2026-08-15 11:05:00", "2026-08-15 11:05:00"),
      baseTrip("2026-08-15 11:06:00", "2026-08-15 11:05:00"),
      baseTrip("2026-08-15 11:07:00.000", "2026-08-15 11:07:00.200"),
      baseTrip("2026-08-15 11:08:00", "2026-08-16 11:09:00"),
      baseTrip("2008-12-31 23:00:00", "2008-12-31 23:10:00"),
      baseTrip("2027-01-01 00:00:00", "2027-01-01 00:10:00"),
      baseTrip("2026-08-15 11:11:00", "2026-08-15 11:20:00").copy(passenger_count = Some(0L)),
      baseTrip("2026-08-15 11:12:00", "2026-08-15 11:20:00").copy(passenger_count = Some(7L)),
      baseTrip("2026-08-15 11:13:00", "2026-08-15 11:20:00").copy(trip_distance = Some(0.0)),
      baseTrip("2026-08-15 11:14:00", "2026-08-15 11:20:00").copy(trip_distance = Some(200.01)),
      baseTrip("2026-08-15 11:15:00", "2026-08-15 11:20:00").copy(RatecodeID = Some(7L)),
      baseTrip("2026-08-15 11:16:00", "2026-08-15 11:20:00").copy(store_and_fwd_flag = "X"),
      baseTrip("2026-08-15 11:17:00", "2026-08-15 11:20:00").copy(store_and_fwd_flag = null),
      baseTrip("2026-08-15 11:18:00", "2026-08-15 11:20:00").copy(PULocationID = Some(0)),
      baseTrip("2026-08-15 11:19:00", "2026-08-15 11:20:00").copy(DOLocationID = Some(266)),
      baseTrip("2026-08-15 11:20:00", "2026-08-15 11:25:00").copy(payment_type = Some(7L)),
      baseTrip("2026-08-15 11:21:00", "2026-08-15 11:25:00").copy(fare_amount = Some(0.0)),
      baseTrip("2026-08-15 11:22:00", "2026-08-15 11:25:00").copy(extra = Some(-0.01)),
      baseTrip("2026-08-15 11:23:00", "2026-08-15 11:25:00").copy(mta_tax = Some(-0.5)),
      baseTrip("2026-08-15 11:24:00", "2026-08-15 11:25:00").copy(tip_amount = Some(-1.0)),
      baseTrip("2026-08-15 11:25:00", "2026-08-15 11:30:00").copy(tolls_amount = Some(-0.5)),
      baseTrip("2026-08-15 11:26:00", "2026-08-15 11:30:00").copy(improvement_surcharge = Some(-0.3)),
      baseTrip("2026-08-15 11:27:00", "2026-08-15 11:30:00").copy(congestion_surcharge = Some(-2.5)),
      baseTrip("2026-08-15 11:28:00", "2026-08-15 11:30:00").copy(Airport_fee = Some(-1.25)),
      baseTrip("2026-08-15 11:29:00", "2026-08-15 11:30:00").copy(cbd_congestion_fee = Some(-0.75)),
      baseTrip("2026-08-15 11:30:00", "2026-08-15 11:35:00").copy(total_amount = Some(0.0))
    )

    val cleaned = Main.cleanYellowTaxiData(createRawDf(valid +: invalids), maxValidYear = 2026)
    val survivingPickups = cleaned.collect().map(_.getAs[Timestamp]("tpep_pickup_datetime")).toSeq
    assert(survivingPickups == Seq(ts("2026-08-15 10:00:00")))
  }

  test("cleanYellowTaxiData supprime les doublons exacts") {
    val duplicated = baseTrip("2026-08-15 10:00:00", "2026-08-15 10:15:30")
    val distinct   = duplicated.copy(trip_distance = Some(5.0))

    val cleaned = Main.cleanYellowTaxiData(
      createRawDf(Seq(duplicated, duplicated, distinct)),
      maxValidYear = 2026
    )
    assert(cleaned.count() == 2)
  }

  // --- 3. Alignement schéma Data Warehouse (prepareForDataWarehouse) ---

  test("prepareForDataWarehouse aligne les 25 colonnes, cles et Decimal(10, 2) sur fact_trip") {
    val cleanedDf = Main.cleanYellowTaxiData(
      createRawDf(
        Seq(
          baseTrip("2026-08-15 08:05:00", "2026-08-15 09:30:30").copy(
            trip_distance = Some(3.456),
            fare_amount = Some(12.346),
            total_amount = Some(20.126)
          ),
          baseTrip("2026-08-15 23:50:00", "2026-08-16 00:07:00")
        )
      ),
      maxValidYear = 2026
    )

    val dwDf = Main.prepareForDataWarehouse(cleanedDf)

    val expectedCols = Seq(
      "vendor_id",
      "ratecode_id",
      "payment_type_id",
      "store_and_fwd_flag",
      "pu_location_id",
      "do_location_id",
      "pickup_date_key",
      "dropoff_date_key",
      "pickup_time_key",
      "dropoff_time_key",
      "tpep_pickup_datetime",
      "tpep_dropoff_datetime",
      "passenger_count",
      "trip_distance",
      "trip_duration_minutes",
      "fare_amount",
      "extra",
      "mta_tax",
      "tip_amount",
      "tolls_amount",
      "improvement_surcharge",
      "congestion_surcharge",
      "airport_fee",
      "cbd_congestion_fee",
      "total_amount"
    )
    assert(dwDf.columns.toSeq == expectedCols)

    val decimalCols = Seq(
      "trip_distance",
      "trip_duration_minutes",
      "fare_amount",
      "extra",
      "mta_tax",
      "tip_amount",
      "tolls_amount",
      "improvement_surcharge",
      "congestion_surcharge",
      "airport_fee",
      "cbd_congestion_fee",
      "total_amount"
    )
    decimalCols.foreach { colName =>
      assert(dwDf.schema(colName).dataType == DecimalType(10, 2), s"$colName doit etre Decimal(10, 2)")
    }

    val rows = dwDf.collect().sortBy(_.getAs[Timestamp]("tpep_pickup_datetime").getTime)
    assert(rows.length == 2)

    assert(rows(0).getAs[Int]("payment_type_id") == 1)
    assert(rows(0).getAs[Int]("pickup_date_key") == 20260815)
    assert(rows(0).getAs[Int]("dropoff_date_key") == 20260815)
    assert(rows(0).getAs[Int]("pickup_time_key") == 805)
    assert(rows(0).getAs[Int]("dropoff_time_key") == 930)
    assert(rows(0).getAs[java.math.BigDecimal]("trip_distance") == bd("3.46"))
    assert(rows(0).getAs[java.math.BigDecimal]("trip_duration_minutes") == bd("85.50"))
    assert(rows(0).getAs[java.math.BigDecimal]("fare_amount") == bd("12.35"))
    assert(rows(0).getAs[java.math.BigDecimal]("total_amount") == bd("20.13"))

    // Course à cheval sur minuit
    assert(rows(1).getAs[Int]("pickup_date_key") == 20260815)
    assert(rows(1).getAs[Int]("dropoff_date_key") == 20260816)
    assert(rows(1).getAs[Int]("pickup_time_key") == 2350)
    assert(rows(1).getAs[Int]("dropoff_time_key") == 7)
  }

  test("prepareForDataWarehouse exclut les courses hors plage dim_date") {
    val cleanedCustom = Main.cleanYellowTaxiData(
      createRawDf(
        Seq(
          baseTrip("2026-08-15 10:00:00", "2026-08-15 10:15:00"),
          baseTrip("2026-04-30 23:55:00", "2026-05-01 00:05:00"),
          baseTrip("2026-08-31 23:55:00", "2026-09-01 00:05:00")
        )
      ),
      maxValidYear = 2026
    )
    val customRes = Main.prepareForDataWarehouse(
      cleanedCustom,
      minDimDateKey = 20260501,
      maxDimDateKey = 20260831
    )
    assert(
      customRes.collect().map(_.getAs[Timestamp]("tpep_pickup_datetime")).toSeq ==
        Seq(ts("2026-08-15 10:00:00"))
    )

    // Plage par défaut (20090101..20271231) : dropoff le 01/01/2028 rejeté
    val cleanedDefault = Main.cleanYellowTaxiData(
      createRawDf(Seq(baseTrip("2027-12-31 23:50:00", "2028-01-01 00:05:00"))),
      maxValidYear = 2027
    )
    assert(Main.prepareForDataWarehouse(cleanedDefault).isEmpty)
  }

  test("prepareForDataWarehouse rejette les montants arrondis a 0.00, negatifs ou en depassement Decimal(10, 2)") {
    val validRow = Main.cleanYellowTaxiData(
      createRawDf(Seq(baseTrip("2026-08-15 10:00:00", "2026-08-15 10:15:00"))),
      maxValidYear = 2026
    )

    val combined = Seq(
      validRow,
      validRow
        .withColumn("tpep_pickup_datetime", lit(ts("2026-08-15 11:01:00")))
        .withColumn("tpep_dropoff_datetime", lit(ts("2026-08-15 11:10:00")))
        .withColumn("trip_distance", lit(0.004)),
      validRow
        .withColumn("tpep_pickup_datetime", lit(ts("2026-08-15 11:02:00")))
        .withColumn("tpep_dropoff_datetime", lit(ts("2026-08-15 11:10:00")))
        .withColumn("trip_duration_minutes", lit(0.004)),
      validRow
        .withColumn("tpep_pickup_datetime", lit(ts("2026-08-15 11:03:00")))
        .withColumn("tpep_dropoff_datetime", lit(ts("2026-08-15 11:10:00")))
        .withColumn("fare_amount", lit(0.004)),
      validRow
        .withColumn("tpep_pickup_datetime", lit(ts("2026-08-15 11:04:00")))
        .withColumn("tpep_dropoff_datetime", lit(ts("2026-08-15 11:10:00")))
        .withColumn("total_amount", lit(0.004)),
      validRow
        .withColumn("tpep_pickup_datetime", lit(ts("2026-08-15 11:05:00")))
        .withColumn("tpep_dropoff_datetime", lit(ts("2026-08-15 11:10:00")))
        .withColumn("fare_amount", lit(100000000.0)),
      validRow
        .withColumn("tpep_pickup_datetime", lit(ts("2026-08-15 11:06:00")))
        .withColumn("tpep_dropoff_datetime", lit(ts("2026-08-15 11:10:00")))
        .withColumn("tip_amount", lit(-0.01))
    ).reduce(_.unionByName(_))

    val dwDf = Main.prepareForDataWarehouse(combined)
    val survivingPickups = dwDf.collect().map(_.getAs[Timestamp]("tpep_pickup_datetime")).toSeq
    assert(survivingPickups == Seq(ts("2026-08-15 10:00:00")))
  }
}