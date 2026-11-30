package fr.cytech.integration

import java.time.{Instant, YearMonth}

import scala.collection.immutable.ListMap
import scala.util.{Failure, Success, Try}

import org.apache.spark.sql.{Column, DataFrame}
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types.{BooleanType, NumericType}

final case class ValidationResult(valid: DataFrame, rejected: DataFrame)

/**
 * Branche 1 : validation des courses selon le contrat. Fonctions pures sur des DataFrames, sans I/O.
 * Ordre : rename -> missing_columns -> fill_nulls -> cast vers output_schema -> rules.
 */
object Validation {

  val RejectReasons = "reject_reasons"

  /** Raison ajoutée par le job quand une valeur source non nulle ne se convertit pas dans le type du contrat. */
  val TypeErrorPrefix = "type_invalide:"

  private val Placeholder = """\$\{[^}]*\}""".r

  def validate(raw: DataFrame, contract: Contract, month: YearMonth): ValidationResult =
    split(annotate(raw, contract, month))

  /** Toutes les étapes du contrat : colonnes de output_schema + reject_reasons (vide si la ligne est valide). */
  def annotate(raw: DataFrame, contract: Contract, month: YearMonth): DataFrame = {
    val prepared = fillNulls(addMissingColumns(rename(raw, contract), contract), contract)
    applyRules(castToSchema(prepared, contract), contract.rules, month)
  }

  /** Renommage insensible à la casse ; une colonne absente est ignorée. */
  def rename(df: DataFrame, contract: Contract): DataFrame =
    df.withColumnsRenamed(contract.rename.flatMap { case (from, to) =>
      findColumn(df, from).filter(_ != to).map(_ -> to)
    })

  def addMissingColumns(df: DataFrame, contract: Contract): DataFrame =
    contract.missingColumns.foldLeft(df) { case (acc, (name, default)) =>
      if (findColumn(acc, name).isDefined) acc else acc.withColumn(name, lit(default))
    }

  def fillNulls(df: DataFrame, contract: Contract): DataFrame =
    df.withColumns(contract.fillNulls.flatMap { case (name, default) =>
      findColumn(df, name).map(c => c -> coalesce(col(c), lit(default)))
    })

  /**
   * Garde les colonnes de output_schema, dans l'ordre et avec leur type (try_cast : null si la conversion échoue).
   * Crée reject_reasons avec une raison « type_invalide:<colonne> » par valeur non nulle que la conversion perd :
   * devenue null, ou modifiée entre deux types numériques (aller-retour différent, par exemple 1.5 -> 1).
   */
  def castToSchema(df: DataFrame, contract: Contract): DataFrame = {
    val sources = contract.outputSchema.map(spec => spec -> findColumn(df, spec.name))
    val missing = sources.collect { case (spec, None) => spec.name }
    if (missing.nonEmpty)
      throw new IllegalArgumentException(
        s"Colonnes absentes après renommage et ajout des colonnes manquantes : ${missing.mkString(", ")}")
    val columns = sources.collect { case (spec, Some(name)) => (spec, col(name), col(name).try_cast(spec.dataType)) }
    val typeErrors = columns.map { case (spec, source, cast) =>
      val sourceType = df.schema(findColumn(df, spec.name).get).dataType
      val lossy = (sourceType, spec.dataType) match {
        case (from: NumericType, to: NumericType) if from != to => cast.isNull || cast.cast(from) =!= source
        case _ => cast.isNull
      }
      when(source.isNotNull && lossy, lit(TypeErrorPrefix + spec.name))
    }
    df.select(columns.map { case (spec, _, cast) => cast.as(spec.name) } :+ array_compact(array(typeErrors: _*)).as(RejectReasons): _*)
  }

  /** Ajoute à reject_reasons le nom de chaque règle dont la condition n'est pas vraie (null compte comme un échec). */
  def applyRules(df: DataFrame, rules: Seq[Rule], month: YearMonth): DataFrame = {
    val previous = if (findColumn(df, RejectReasons).isDefined) col(RejectReasons) else typedLit(Seq.empty[String])
    val failures = rules.map(rule => when(!coalesce(condition(df, rule, month), lit(false)), lit(rule.name)))
    if (failures.isEmpty) df.withColumn(RejectReasons, previous)
    else df.withColumn(RejectReasons, concat(previous, array_compact(array(failures: _*))))
  }

  def resolveCondition(condition: String, month: YearMonth): String = {
    val resolved = condition.replace("${year}", month.getYear.toString).replace("${month}", month.getMonthValue.toString)
    Placeholder.findFirstIn(resolved).foreach { unknown =>
      throw new IllegalArgumentException(s"Variable inconnue $unknown (seules $${year} et $${month} sont remplacées)")
    }
    resolved
  }

  def split(annotated: DataFrame): ValidationResult = ValidationResult(
    valid = annotated.filter(size(col(RejectReasons)) === 0).drop(RejectReasons),
    rejected = annotated.filter(size(col(RejectReasons)) > 0)
  )

  /** year et month sont ceux du fichier traité (colonnes de partition), pas ceux de la course. */
  def withTechnicalColumns(df: DataFrame, sourceFile: String, ingestedAt: Instant, month: YearMonth): DataFrame =
    df.withColumns(ListMap(
      "source_file" -> lit(sourceFile),
      "ingested_at" -> lit(ingestedAt),
      "year" -> lit(month.getYear),
      "month" -> lit(month.getMonthValue)
    ))

  /** Nombre de lignes rejetées par raison (une ligne peut compter pour plusieurs raisons). */
  def rejectsByRule(rejected: DataFrame): Map[String, Long] =
    rejected.select(explode(col(RejectReasons)).as("reason")).groupBy("reason").count()
      .collect().map(row => row.getString(0) -> row.getLong(1)).toMap

  /** Condition résolue et vérifiée tout de suite (analyse sans exécution) : une erreur nomme la règle en cause. */
  private def condition(df: DataFrame, rule: Rule, month: YearMonth): Column = {
    val parsed = Try(expr(resolveCondition(rule.condition, month)))
    parsed.flatMap(c => Try(df.select(c).schema.head.dataType)) match {
      case Success(BooleanType) => parsed.get
      case Success(other) =>
        throw new IllegalArgumentException(s"Règle ${rule.name} : la condition doit être booléenne, elle est de type ${other.simpleString}")
      case Failure(e) =>
        throw new IllegalArgumentException(s"Règle ${rule.name} : condition invalide « ${rule.condition} » : ${e.getMessage}", e)
    }
  }

  /** Nom exact s'il existe, sinon le même nom à la casse près. */
  private def findColumn(df: DataFrame, name: String): Option[String] =
    df.columns.find(_ == name).orElse(df.columns.find(_.equalsIgnoreCase(name)))
}
