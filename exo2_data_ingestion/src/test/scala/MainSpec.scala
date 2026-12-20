import java.time.LocalDateTime
import org.apache.spark.sql.{DataFrame, SparkSession}
import org.apache.spark.sql.functions._
import org.scalatest.BeforeAndAfterAll
import org.scalatest.funsuite.AnyFunSuite

/** Une course telle qu'elle arrive dans les fichiers parquet de la TLC (mêmes noms de colonnes). */
case class Course(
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
  total_amount: Option[Double],
  congestion_surcharge: Option[Double],
  Airport_fee: Option[Double]
)

class MainSpec extends AnyFunSuite with BeforeAndAfterAll {
  lazy val spark: SparkSession = SparkSession.builder()
    .master("local[1]")
    .appName("MainSpec")
    .config("spark.ui.enabled", "false")
    .getOrCreate()

  import spark.implicits._

  override def afterAll(): Unit = spark.stop()

  val conforme: Course = Course(
    VendorID = Some(2),
    tpep_pickup_datetime = Some(LocalDateTime.of(2024, 1, 15, 8, 0, 0)),
    tpep_dropoff_datetime = Some(LocalDateTime.of(2024, 1, 15, 8, 20, 30)),
    passenger_count = Some(1L),
    trip_distance = Some(3.5),
    RatecodeID = Some(1L),
    store_and_fwd_flag = Some("N"),
    PULocationID = Some(161),
    DOLocationID = Some(237),
    payment_type = Some(1L),
    fare_amount = Some(18.4),
    extra = Some(1.0),
    mta_tax = Some(0.5),
    tip_amount = Some(4.0),
    tolls_amount = Some(0.0),
    improvement_surcharge = Some(1.0),
    total_amount = Some(27.4),
    congestion_surcharge = Some(2.5),
    Airport_fee = Some(0.0)
  )

  def df(courses: Course*): DataFrame = courses.toDF()

  def motifs(data: DataFrame): Seq[String] =
    Contrat.controler(data, "2024-01").select(Contrat.Motifs).as[Seq[String]].head()

  test("une course conforme au contrat n'a aucun motif de rejet") {
    assert(motifs(df(conforme)).isEmpty)
  }

  // 2.4 · colonnes et types

  test("2.4 colonnes : un fichier conforme passe la vérification tel quel") {
    val data = df(conforme)
    assert(Contrat.verifierColonnes(data) eq data)
  }

  test("2.4 colonnes : une colonne manquante donne une erreur claire") {
    val erreur = intercept[IllegalArgumentException] {
      Contrat.verifierColonnes(df(conforme).drop("trip_distance", "payment_type"))
    }
    assert(erreur.getMessage.contains("trip_distance : colonne absente"))
    assert(erreur.getMessage.contains("payment_type : colonne absente"))
  }

  test("2.4 colonnes : un mauvais type donne une erreur claire") {
    val erreur = intercept[IllegalArgumentException] {
      Contrat.verifierColonnes(df(conforme).withColumn("fare_amount", lit("18.4")))
    }
    assert(erreur.getMessage.contains("fare_amount : type string, attendu : nombre"))
  }

  test("2.4 colonnes : cbd_congestion_fee est facultative (absente avant 2025)") {
    assert(!df(conforme).columns.contains("cbd_congestion_fee"))
    Contrat.verifierColonnes(df(conforme))
  }

  // Règles de ligne : (ticket, colonne attendue dans les motifs, valeur testée, course modifiée)
  Seq(
    ("2.5 nulls et montants", "passenger_count", "0", conforme.copy(passenger_count = Some(0L))),
    ("2.5 nulls et montants", "passenger_count", "nul", conforme.copy(passenger_count = None)),
    ("2.5 nulls et montants", "trip_distance", "0", conforme.copy(trip_distance = Some(0.0))),
    ("2.5 nulls et montants", "fare_amount", "-18.4", conforme.copy(fare_amount = Some(-18.4))),
    ("2.5 nulls et montants", "fare_amount", "nul", conforme.copy(fare_amount = None)),
    ("2.5 nulls et montants", "extra", "-1", conforme.copy(extra = Some(-1.0))),
    ("2.5 nulls et montants", "mta_tax", "-0.5", conforme.copy(mta_tax = Some(-0.5))),
    ("2.5 nulls et montants", "tip_amount", "-4", conforme.copy(tip_amount = Some(-4.0))),
    ("2.5 nulls et montants", "tolls_amount", "-6.94", conforme.copy(tolls_amount = Some(-6.94))),
    ("2.5 nulls et montants", "improvement_surcharge", "0.5", conforme.copy(improvement_surcharge = Some(0.5))),
    ("2.5 nulls et montants", "total_amount", "-27.4", conforme.copy(total_amount = Some(-27.4))),
    ("2.5 nulls et montants", "congestion_surcharge", "-2.5", conforme.copy(congestion_surcharge = Some(-2.5))),
    ("2.5 nulls et montants", "airport_fee", "nul", conforme.copy(Airport_fee = None)),
    ("2.6 dates", "tpep_pickup_datetime", "décembre 2023 (hors du mois)", conforme.copy(tpep_pickup_datetime = Some(LocalDateTime.of(2023, 12, 31, 23, 50)))),
    ("2.6 dates", "tpep_dropoff_datetime", "avant la prise en charge", conforme.copy(tpep_dropoff_datetime = Some(LocalDateTime.of(2024, 1, 15, 7, 59)))),
    ("2.6 dates", "tpep_dropoff_datetime", "nulle", conforme.copy(tpep_dropoff_datetime = None)),
    ("2.7 codes", "VendorID", "3", conforme.copy(VendorID = Some(3))),
    ("2.7 codes", "RatecodeID", "7", conforme.copy(RatecodeID = Some(7L))),
    ("2.7 codes", "store_and_fwd_flag", "X", conforme.copy(store_and_fwd_flag = Some("X"))),
    ("2.7 codes", "PULocationID", "266", conforme.copy(PULocationID = Some(266))),
    ("2.7 codes", "DOLocationID", "0", conforme.copy(DOLocationID = Some(0))),
    ("2.7 codes", "payment_type", "7", conforme.copy(payment_type = Some(7L)))
  ).foreach { case (ticket, colonne, valeur, course) =>
    test(s"$ticket : $colonne = $valeur est rejetée") {
      assert(motifs(df(course)) == Seq(colonne))
    }
  }

  test("tous les motifs d'une même course sont conservés") {
    val course = conforme.copy(VendorID = None, trip_distance = Some(-1.0), payment_type = Some(9L))
    assert(motifs(df(course)) == Seq("VendorID", "payment_type", "trip_distance"))
  }

  test("la règle cbd_congestion_fee ne s'applique qu'aux fichiers qui ont la colonne") {
    assert(motifs(df(conforme).withColumn("cbd_congestion_fee", lit(-0.75))) == Seq("cbd_congestion_fee"))
    assert(motifs(df(conforme).withColumn("cbd_congestion_fee", lit(0.75))).isEmpty)
  }

  // 2.8 · lignes valides et rejetées

  test("2.8 bilan : total, valides et rejetées, valides + rejetées = total") {
    val data = df(conforme, conforme.copy(VendorID = Some(3)), conforme.copy(trip_distance = None, extra = Some(-1.0)))
    assert(Contrat.bilan(Contrat.controler(data, "2024-01")) == Contrat.Bilan(total = 3, valides = 1, rejetees = 2))
  }

  // 2.10 · dimension temps

  test("2.10 dimDate : une ligne par jour, avec les colonnes de dim_date") {
    val lundi = conforme
    val lundiSoir = conforme.copy(
      tpep_pickup_datetime = Some(LocalDateTime.of(2024, 1, 15, 22, 0)),
      tpep_dropoff_datetime = Some(LocalDateTime.of(2024, 1, 15, 22, 30)))
    val samedi = conforme.copy(
      tpep_pickup_datetime = Some(LocalDateTime.of(2024, 1, 20, 23, 50)),
      tpep_dropoff_datetime = Some(LocalDateTime.of(2024, 1, 21, 0, 10)))
    val dates = Entrepot.dimDate(df(lundi, lundiSoir, samedi))

    assert(dates.columns.toSeq ==
      Seq("date_id", "date_complete", "annee", "trimestre", "mois", "jour", "jour_semaine", "est_weekend"))
    val lignes = dates.orderBy("date_id").collect()
    assert(lignes.map(_.getAs[Int]("date_id")).toSeq == Seq(20240115, 20240120))

    val l = lignes(0)
    assert(l.getAs[java.sql.Date]("date_complete") == java.sql.Date.valueOf("2024-01-15"))
    assert((l.getAs[Short]("annee"), l.getAs[Short]("trimestre"), l.getAs[Short]("mois"), l.getAs[Short]("jour")) ==
      (2024, 1, 1, 15))
    assert(l.getAs[Short]("jour_semaine") == 1)
    assert(!l.getAs[Boolean]("est_weekend"))

    val s = lignes(1)
    assert(s.getAs[Short]("jour_semaine") == 6)
    assert(s.getAs[Boolean]("est_weekend"))
  }

  // 2.11 · table de faits

  test("2.11 versModele produit exactement les colonnes de fait_course") {
    val colonnes = Seq(
      "vendor_id", "date_id", "pu_location_id", "do_location_id", "rate_code_id", "payment_type_id",
      "pickup_datetime", "dropoff_datetime", "store_and_fwd", "passenger_count", "trip_distance",
      "duree_minutes", "fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount",
      "improvement_surcharge", "congestion_surcharge", "airport_fee", "cbd_congestion_fee", "total_amount"
    )
    assert(Entrepot.versModele(df(conforme)).columns.toSeq == colonnes)
  }

  test("2.11 versModele sur 2 courses : clés des dimensions, durée et flag store_and_fwd") {
    val autre = conforme.copy(
      VendorID = Some(1),
      tpep_pickup_datetime = Some(LocalDateTime.of(2024, 1, 20, 23, 50)),
      tpep_dropoff_datetime = Some(LocalDateTime.of(2024, 1, 21, 0, 10)),
      PULocationID = Some(132),
      payment_type = Some(2L),
      store_and_fwd_flag = Some("Y"))
    val lignes = Entrepot.versModele(df(conforme, autre)).orderBy("date_id").collect()
    assert(lignes.length == 2)

    val a = lignes(0)
    assert(a.getAs[Int]("date_id") == 20240115)
    assert(a.getAs[Short]("vendor_id") == 2)
    assert(a.getAs[Short]("pu_location_id") == 161)
    assert(a.getAs[java.math.BigDecimal]("duree_minutes") == new java.math.BigDecimal("20.50"))
    assert(!a.getAs[Boolean]("store_and_fwd"))
    assert(a.getAs[java.math.BigDecimal]("cbd_congestion_fee") == new java.math.BigDecimal("0.00"))
    assert(a.getAs[java.math.BigDecimal]("total_amount") == new java.math.BigDecimal("27.40"))

    val b = lignes(1)
    assert(b.getAs[Int]("date_id") == 20240120)
    assert(b.getAs[Short]("vendor_id") == 1)
    assert(b.getAs[Short]("pu_location_id") == 132)
    assert(b.getAs[Short]("payment_type_id") == 2)
    assert(b.getAs[java.math.BigDecimal]("duree_minutes") == new java.math.BigDecimal("20.00"))
    assert(b.getAs[Boolean]("store_and_fwd"))
  }

  test("bornesDuMois donne le premier et le dernier date_id possibles du mois") {
    assert(Entrepot.bornesDuMois("2024-01") == (20240101, 20240131))
    assert(Entrepot.bornesDuMois("2024-12") == (20241201, 20241231))
  }
}
