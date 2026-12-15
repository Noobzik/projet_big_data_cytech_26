package fr.cytech.integration

import org.scalatest.funsuite.AnyFunSuite

class WarehouseConfigSpec extends AnyFunSuite {

  private val minimal = Map("POSTGRES_USER" -> "nyc_admin", "POSTGRES_PASSWORD" -> "secret")

  test("hôte, port et base ont les valeurs par défaut du .env.example") {
    val config = WarehouseConfig.fromEnv(minimal)
    assert(config == Right(WarehouseConfig("localhost", 5432, "nyc_dw", "nyc_admin", "secret")))
    assert(config.map(_.jdbcUrl) == Right("jdbc:postgresql://localhost:5432/nyc_dw?reWriteBatchedInserts=true"))
  }

  test("les valeurs du .env remplacent les valeurs par défaut") {
    val env = minimal ++ Map("POSTGRES_HOST" -> "postgres", "POSTGRES_PORT" -> "5433", "POSTGRES_DB" -> "dw")
    assert(WarehouseConfig.fromEnv(env).map(_.jdbcUrl) ==
      Right("jdbc:postgresql://postgres:5433/dw?reWriteBatchedInserts=true"))
  }

  test("utilisateur et mot de passe sont obligatoires") {
    assert(WarehouseConfig.fromEnv(Map("POSTGRES_USER" -> "nyc_admin")).left.exists(_.contains("POSTGRES_PASSWORD")))
    assert(WarehouseConfig.fromEnv(minimal + ("POSTGRES_USER" -> " ")).left.exists(_.contains("POSTGRES_USER")))
  }

  test("un port non numérique est refusé avec un message clair") {
    assert(WarehouseConfig.fromEnv(minimal + ("POSTGRES_PORT" -> "abc")).left.exists(_.contains("POSTGRES_PORT")))
  }

  test("le mot de passe n'apparaît pas dans les logs") {
    assert(!WarehouseConfig.fromEnv(minimal).toString.contains("secret"))
  }
}
