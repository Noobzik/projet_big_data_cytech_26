import org.apache.spark.sql.{Column, DataFrame}
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types._

/** Contrat de données des courses Yellow Taxi, d'après le
  * "Data Dictionary – Yellow Taxi Trip Records" de la NYC TLC.
  * Le détail colonne par colonne est dans docs/contrat-donnees.md.
  */
object Contrat {
  /** Colonne ajoutée par le contrôle : noms des colonnes qui ne respectent pas le contrat. */
  val Motifs = "motifs_rejet"

  // Familles de types : le type exact d'une colonne change selon les années
  // (passenger_count est un entier en 2024, un décimal en 2023), on vérifie donc la famille.
  val Nombre = "nombre"
  val Horodatage = "horodatage"
  val Texte = "texte"

  /** Colonnes du contrat et famille de type attendue. */
  val Colonnes: Seq[(String, String)] = Seq(
    "VendorID" -> Nombre,
    "tpep_pickup_datetime" -> Horodatage,
    "tpep_dropoff_datetime" -> Horodatage,
    "passenger_count" -> Nombre,
    "trip_distance" -> Nombre,
    "RatecodeID" -> Nombre,
    "store_and_fwd_flag" -> Texte,
    "PULocationID" -> Nombre,
    "DOLocationID" -> Nombre,
    "payment_type" -> Nombre,
    "fare_amount" -> Nombre,
    "extra" -> Nombre,
    "mta_tax" -> Nombre,
    "tip_amount" -> Nombre,
    "tolls_amount" -> Nombre,
    "improvement_surcharge" -> Nombre,
    "total_amount" -> Nombre,
    "congestion_surcharge" -> Nombre,
    "airport_fee" -> Nombre,
    "cbd_congestion_fee" -> Nombre
  )

  /** Colonnes qui n'existent pas dans tous les fichiers : cbd_congestion_fee depuis janvier 2025. */
  val Facultatives: Set[String] = Set("cbd_congestion_fee")

  /** Règle 2.4 : colonnes et types. Rend le DataFrame tel quel s'il a toutes les colonnes
    * du contrat avec la bonne famille de type, sinon échoue en les listant.
    * Les noms sont comparés sans tenir compte de la casse (le fichier dit Airport_fee).
    */
  def verifierColonnes(df: DataFrame): DataFrame = {
    val types = df.schema.fields.map(f => f.name.toLowerCase -> f.dataType).toMap
    val erreurs = Colonnes.flatMap { case (colonne, attendue) =>
      types.get(colonne.toLowerCase) match {
        case None if Facultatives(colonne) => None
        case None => Some(s"$colonne : colonne absente")
        case Some(t) if famille(t) != attendue => Some(s"$colonne : type ${t.simpleString}, attendu : $attendue")
        case _ => None
      }
    }
    if (erreurs.nonEmpty) {
      throw new IllegalArgumentException(
        erreurs.mkString("Le fichier ne respecte pas le contrat de données :\n  ", "\n  ", ""))
    }
    df
  }

  private def famille(t: DataType): String = t match {
    case _: NumericType => Nombre
    case _: TimestampType | _: TimestampNTZType => Horodatage
    case _: StringType => Texte
    case autre => autre.simpleString
  }

  // Les règles suivantes donnent, pour une colonne, la condition qu'une ligne valide respecte.
  // Une valeur nulle est non conforme pour toutes les colonnes (voir controler).

  /** Règle 2.5 : nulls et montants. */
  val reglesNullsEtMontants: Seq[(String, Column)] = Seq(
    "passenger_count" -> (col("passenger_count") >= 1),
    "trip_distance" -> (col("trip_distance") > 0),
    "fare_amount" -> (col("fare_amount") >= 0),
    "extra" -> (col("extra") >= 0),
    "mta_tax" -> col("mta_tax").isin(0.0, 0.5),
    "tip_amount" -> (col("tip_amount") >= 0),
    "tolls_amount" -> (col("tolls_amount") >= 0),
    // 0,30 $ jusqu'à fin 2022, 1,00 $ depuis
    "improvement_surcharge" -> col("improvement_surcharge").isin(0.0, 0.3, 1.0),
    "total_amount" -> (col("total_amount") >= 0),
    "congestion_surcharge" -> (col("congestion_surcharge") >= 0),
    // 1,25 $ jusqu'à 2022, 1,75 $ depuis (prises en charge à JFK et LaGuardia)
    "airport_fee" -> col("airport_fee").isin(0.0, 1.25, 1.75),
    "cbd_congestion_fee" -> (col("cbd_congestion_fee") >= 0)
  )

  /** Règle 2.6 : dates cohérentes. Le fichier d'un mois ne doit contenir que les courses
    * de ce mois, et une course ne finit pas avant d'avoir commencé.
    */
  def reglesDates(mois: String): Seq[(String, Column)] = Seq(
    "tpep_pickup_datetime" -> (date_format(col("tpep_pickup_datetime"), "yyyy-MM") === mois),
    "tpep_dropoff_datetime" -> (col("tpep_dropoff_datetime") > col("tpep_pickup_datetime"))
  )

  /** Règle 2.7 : codes autorisés, listes fermées du dictionnaire de données. */
  val reglesCodes: Seq[(String, Column)] = Seq(
    // 1 = Creative Mobile Technologies, 2 = Curb Mobility, 6 = Myle Technologies, 7 = Helix
    "VendorID" -> col("VendorID").isin(1, 2, 6, 7),
    // 1 Standard, 2 JFK, 3 Newark, 4 Nassau/Westchester, 5 Négocié, 6 Groupe, 99 Inconnu
    "RatecodeID" -> col("RatecodeID").isin(1, 2, 3, 4, 5, 6, 99),
    "store_and_fwd_flag" -> col("store_and_fwd_flag").isin("Y", "N"),
    // Zones TLC : 1 à 263, plus 264 (Unknown) et 265 (Outside of NYC)
    "PULocationID" -> col("PULocationID").between(1, 265),
    "DOLocationID" -> col("DOLocationID").between(1, 265),
    // 0 Flex Fare, 1 Carte, 2 Espèces, 3 Gratuit, 4 Litige, 5 Inconnu, 6 Annulé
    "payment_type" -> col("payment_type").isin(0, 1, 2, 3, 4, 5, 6)
  )

  /** Les règles de ligne 2.5 à 2.7, dans l'ordre où les motifs de rejet sont listés. */
  def regles(mois: String): Seq[(String, Column)] =
    reglesCodes ++ reglesDates(mois) ++ reglesNullsEtMontants

  /** Ajoute la colonne motifs_rejet (vide si la ligne respecte tout le contrat).
    * Une valeur nulle est considérée comme non conforme. Une règle dont la colonne
    * est absente (colonne facultative) est ignorée.
    */
  def controler(df: DataFrame, mois: String): DataFrame = {
    val presentes = regles(mois).filter { case (c, _) => df.columns.exists(_.equalsIgnoreCase(c)) }
    val motifs = presentes.map { case (c, ok) => when(!coalesce(ok, lit(false)), lit(c)) }
    df.withColumn(Motifs, array_compact(array(motifs: _*)))
  }

  /** Nombre de lignes lues, valides et rejetées après le contrôle. */
  case class Bilan(total: Long, valides: Long, rejetees: Long)

  /** Compte les lignes valides et rejetées en une seule lecture, et vérifie que leur somme
    * est le total.
    */
  def bilan(controle: DataFrame): Bilan = {
    val rejetee = size(col(Motifs)) > 0
    val r = controle.agg(count(lit(1)), count(when(!rejetee, 1)), count(when(rejetee, 1))).head()
    val b = Bilan(r.getLong(0), r.getLong(1), r.getLong(2))
    require(b.valides + b.rejetees == b.total, s"valides + rejetées ne donnent pas le total : $b")
    b
  }
}
