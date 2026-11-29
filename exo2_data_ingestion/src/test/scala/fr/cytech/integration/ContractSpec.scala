package fr.cytech.integration

import org.apache.spark.sql.types.{DoubleType, IntegerType, StringType, TimestampNTZType}
import org.scalatest.funsuite.AnyFunSuite

class ContractSpec extends AnyFunSuite {

  private val minimal =
    """version: 1
      |source: test
      |rename:
      |  VendorID: vendor_id
      |fill_nulls:
      |  vendor_id: 1
      |output_schema:
      |  - { name: vendor_id, type: int }
      |rules:
      |  - name: vendor_valide
      |    condition: "vendor_id IN (1, 2)"
      |""".stripMargin

  private def assertRejected(text: String, expected: String): Unit = {
    val result = Contract.parse(text)
    assert(result.isLeft, s"le contrat aurait dû être refusé : $result")
    assert(result.left.exists(_.contains(expected)), s"message inattendu : $result")
  }

  test("le contrat embarqué se charge") {
    val contract = Contract.load().fold(e => fail(e), identity)
    assert(contract.version == 1)
    assert(contract.source == "yellow_tripdata")
    assert(contract.rename.head == ("VendorID" -> "vendor_id"))
    assert(contract.rename("Airport_fee") == "airport_fee")
    assert(contract.missingColumns == Map("cbd_congestion_fee" -> 0.0))
    assert(contract.fillNulls("ratecode_id") == 99)
    assert(contract.outputSchema.size == 20)
    assert(contract.outputSchema.head == ColumnSpec("vendor_id", IntegerType))
    assert(contract.outputSchema(1) == ColumnSpec("pickup_datetime", TimestampNTZType))
    assert(contract.outputSchema.last == ColumnSpec("cbd_congestion_fee", DoubleType))
    assert(contract.rules.map(_.name).contains("distance_positive"))
  }

  test("un contrat minimal valide est accepté") {
    val contract = Contract.parse(minimal).fold(e => fail(e), identity)
    assert(contract.missingColumns.isEmpty)
    assert(contract.rules == Seq(Rule("vendor_valide", "", "vendor_id IN (1, 2)")))
  }

  test("une ressource absente est signalée") {
    val result = Contract.load("contract/absent.yaml")
    assert(result.left.exists(_.contains("contract/absent.yaml")))
  }

  test("un YAML mal formé est refusé avec un message clair") {
    assertRejected("version: 1\nrules: [ { name: a", "YAML mal formé")
    assertRejected("", "racine du contrat")
  }

  test("une section obligatoire absente est signalée") {
    assertRejected(minimal.replace("source: test\n", ""), "« source » manquante")
    assertRejected(minimal.replace("version: 1", "version: un"), "version : entier attendu")
  }

  test("une clé en double est refusée") {
    assertRejected(minimal.replace("  VendorID: vendor_id", "  VendorID: vendor_id\n  VendorID: autre"), "VendorID")
  }

  test("un type Spark inconnu est refusé") {
    assertRejected(minimal.replace("type: int", "type: entier"), "output_schema.vendor_id : type Spark inconnu « entier »")
    assertRejected(minimal.replace("type: int", "type: \"a int, b string\""), "type Spark inconnu")
  }

  test("une colonne en double dans output_schema est refusée") {
    assertRejected(minimal.replace("type: int }", "type: int }\n  - { name: vendor_id, type: string }"), "colonnes en double vendor_id")
  }

  test("une valeur par défaut doit viser une colonne du schéma et être scalaire") {
    assertRejected(minimal.replace("  vendor_id: 1", "  inconnue: 1"), "absentes de output_schema : inconnue")
    assertRejected(minimal.replace("  vendor_id: 1", "  vendor_id: [1, 2]"), "fill_nulls.vendor_id : valeur scalaire attendue")
  }

  test("les noms de règles sont uniques et en snake_case") {
    val doubled = minimal + "  - name: vendor_valide\n    condition: \"true\"\n"
    assertRejected(doubled, "noms en double vendor_valide")
    assertRejected(minimal.replace("name: vendor_valide", "name: \"type_invalide:vendor_id\""), "attendu en snake_case")
  }

  test("une règle sans condition est refusée") {
    assertRejected(minimal.replace("    condition: \"vendor_id IN (1, 2)\"\n", ""), "rules[0] : clé « condition » manquante")
    assertRejected(minimal.replace("\"vendor_id IN (1, 2)\"", "\"  \""), "condition vide")
  }

  test("les types simples du contrat sont reconnus") {
    val contract = Contract.parse(minimal.replace("type: int", "type: string")).fold(e => fail(e), identity)
    assert(contract.outputSchema.head.dataType == StringType)
  }
}
