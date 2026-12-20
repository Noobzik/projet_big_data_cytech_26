package fr.cytech.integration

import scala.collection.immutable.ListMap
import scala.io.Source
import scala.jdk.CollectionConverters._
import scala.util.{Try, Using}

import org.apache.spark.sql.types.{DataType, StructType}
import org.yaml.snakeyaml.{LoaderOptions, Yaml}
import org.yaml.snakeyaml.constructor.SafeConstructor

final case class ColumnSpec(name: String, dataType: DataType)

/** Une règle de validation : une expression Spark SQL qui doit être vraie pour garder la ligne. */
final case class Rule(name: String, description: String, condition: String)

/**
 * Contrat de données lu dans le YAML embarqué. Les tables gardent l'ordre du fichier.
 * Les valeurs par défaut sont des scalaires (Int, Long, Double, String ou Boolean).
 */
final case class Contract(
    version: Int,
    source: String,
    rename: ListMap[String, String],
    missingColumns: ListMap[String, Any],
    fillNulls: ListMap[String, Any],
    outputSchema: Seq[ColumnSpec],
    rules: Seq[Rule]
)

object Contract {

  val DefaultResource = "contract/yellow_tripdata.yaml"

  /** snake_case : garantit qu'un nom de règle ne se confond pas avec une raison ajoutée par le job (« type_invalide:<colonne> »). */
  private val RuleNamePattern = "[a-z][a-z0-9_]*"

  def load(resource: String = DefaultResource): Either[String, Contract] =
    Option(getClass.getClassLoader.getResourceAsStream(resource))
      .toRight(s"Contrat introuvable dans les ressources : $resource")
      .flatMap(in => Using(Source.fromInputStream(in, "UTF-8"))(_.mkString).toEither.left.map(_.getMessage))
      .flatMap(parse)
      .left.map(error => s"Contrat $resource invalide : $error")

  def parse(text: String): Either[String, Contract] =
    for {
      root <- loadYaml(text)
      version <- required(root, "version").flatMap(asInt(_, "version"))
      source <- required(root, "source").flatMap(asString(_, "source"))
      rename <- optionalMap(root, "rename").flatMap(traverseMap(_, "rename")(asString))
      missing <- optionalMap(root, "missing_columns").flatMap(traverseMap(_, "missing_columns")(asScalar))
      fills <- optionalMap(root, "fill_nulls").flatMap(traverseMap(_, "fill_nulls")(asScalar))
      schema <- required(root, "output_schema").flatMap(asList(_, "output_schema")).flatMap(columns)
      rules <- required(root, "rules").flatMap(asList(_, "rules")).flatMap(parseRules)
      contract = Contract(version, source, rename, missing, fills, schema, rules)
      _ <- check(contract)
    } yield contract

  private def loadYaml(text: String): Either[String, ListMap[String, Any]] = {
    val options = new LoaderOptions()
    options.setAllowDuplicateKeys(false)
    Try(new Yaml(new SafeConstructor(options)).load[AnyRef](text)).toEither.left
      .map(e => s"YAML mal formé : ${e.getMessage}")
      .flatMap(asMap(_, "racine du contrat"))
  }

  private def columns(items: List[Any]): Either[String, List[ColumnSpec]] =
    traverse(items.zipWithIndex) { case (item, i) =>
      val where = s"output_schema[$i]"
      for {
        fields <- asMap(item, where)
        name <- required(fields, "name", where).flatMap(asString(_, s"$where.name"))
        typeName <- required(fields, "type", where).flatMap(asString(_, s"$where.type"))
        dataType <- parseType(typeName, s"output_schema.$name")
      } yield ColumnSpec(name, dataType)
    }

  private def parseRules(items: List[Any]): Either[String, List[Rule]] =
    traverse(items.zipWithIndex) { case (item, i) =>
      val where = s"rules[$i]"
      for {
        fields <- asMap(item, where)
        name <- required(fields, "name", where).flatMap(asString(_, s"$where.name"))
        condition <- required(fields, "condition", where).flatMap(asString(_, s"rules.$name.condition"))
        description <- fields.get("description").map(asString(_, s"rules.$name.description")).getOrElse(Right(""))
      } yield Rule(name, description, condition)
    }

  /** DataType.fromDDL accepte aussi « a int, b string » (un schéma) : on n'accepte qu'un type simple. */
  private def parseType(typeName: String, where: String): Either[String, DataType] =
    Try(DataType.fromDDL(typeName)).toOption
      .filterNot(_.isInstanceOf[StructType])
      .toRight(s"$where : type Spark inconnu « $typeName »")

  private def check(c: Contract): Either[String, Unit] = {
    val columnNames = c.outputSchema.map(_.name)
    val unknownDefaults = (c.missingColumns.keys ++ c.fillNulls.keys).filterNot(columnNames.contains)
    val badRuleName = c.rules.map(_.name).find(!_.matches(RuleNamePattern))
    if (columnNames.isEmpty) Left("output_schema est vide")
    else if (duplicates(columnNames).nonEmpty) Left(s"output_schema : colonnes en double ${duplicates(columnNames).mkString(", ")}")
    else if (unknownDefaults.nonEmpty) Left(s"colonnes absentes de output_schema : ${unknownDefaults.mkString(", ")}")
    else if (duplicates(c.rules.map(_.name)).nonEmpty) Left(s"rules : noms en double ${duplicates(c.rules.map(_.name)).mkString(", ")}")
    else if (badRuleName.isDefined) Left(s"rules : nom « ${badRuleName.get} » invalide, attendu en snake_case")
    else c.rules.find(_.condition.trim.isEmpty).map(r => s"rules.${r.name} : condition vide").toLeft(())
  }

  private def duplicates(names: Seq[String]): Seq[String] =
    names.groupBy(identity).collect { case (name, occurrences) if occurrences.size > 1 => name }.toSeq.sorted

  private def required(fields: ListMap[String, Any], key: String, where: String = "contrat"): Either[String, Any] =
    fields.get(key).filter(_ != null).toRight(s"$where : clé « $key » manquante")

  /** Une section présente mais vide (« fill_nulls: ») vaut une table vide. */
  private def optionalMap(root: ListMap[String, Any], key: String): Either[String, ListMap[String, Any]] =
    root.get(key).filter(_ != null).map(asMap(_, key)).getOrElse(Right(ListMap.empty))

  private def asMap(value: Any, where: String): Either[String, ListMap[String, Any]] = value match {
    case m: java.util.Map[_, _] => Right(ListMap.from(m.asScala.iterator.map { case (k, v) => String.valueOf(k) -> v }))
    case _ => Left(s"$where : table attendue")
  }

  private def asList(value: Any, where: String): Either[String, List[Any]] = value match {
    case l: java.util.List[_] => Right(l.asScala.toList)
    case _ => Left(s"$where : liste attendue")
  }

  private def asString(value: Any, where: String): Either[String, String] = value match {
    case s: String => Right(s)
    case _ => Left(s"$where : texte attendu")
  }

  private def asInt(value: Any, where: String): Either[String, Int] = value match {
    case i: java.lang.Integer => Right(i.intValue)
    case _ => Left(s"$where : entier attendu")
  }

  private def asScalar(value: Any, where: String): Either[String, Any] = value match {
    case i: java.lang.Integer => Right(i.intValue)
    case l: java.lang.Long => Right(l.longValue)
    case d: java.lang.Double => Right(d.doubleValue)
    case b: java.lang.Boolean => Right(b.booleanValue)
    case s: String => Right(s)
    case _ => Left(s"$where : valeur scalaire attendue (nombre, texte ou booléen)")
  }

  private def traverseMap[B](fields: ListMap[String, Any], section: String)(
      f: (Any, String) => Either[String, B]): Either[String, ListMap[String, B]] =
    traverse(fields.toList) { case (k, v) => f(v, s"$section.$k").map(k -> _) }.map(ListMap.from)

  /** Première erreur dans l'ordre du fichier, sinon tous les résultats. */
  private def traverse[A, B](items: List[A])(f: A => Either[String, B]): Either[String, List[B]] =
    items.foldRight[Either[String, List[B]]](Right(Nil))((a, acc) => for { b <- f(a); bs <- acc } yield b :: bs)
}
