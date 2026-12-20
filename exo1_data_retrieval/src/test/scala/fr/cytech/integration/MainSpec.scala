package fr.cytech.integration

import org.scalatest.flatspec.AnyFlatSpec
import org.scalatest.matchers.should.Matchers

class MainSpec extends AnyFlatSpec with Matchers {

  "buildFileName" should "donner le nom du fichier de janvier 2025" in {
    Main.buildFileName(2025, 1) shouldBe "yellow_tripdata_2025-01.parquet"
  }

  it should "ajouter un zéro devant un mois à un chiffre" in {
    Main.buildFileName(2024, 3) shouldBe "yellow_tripdata_2024-03.parquet"
  }

  it should "garder un mois à deux chiffres" in {
    Main.buildFileName(2024, 12) shouldBe "yellow_tripdata_2024-12.parquet"
  }

  "buildUrl" should "donner l'URL du fichier sur le site de NYC" in {
    Main.buildUrl(2025, 1) shouldBe "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-01.parquet"
  }
}
