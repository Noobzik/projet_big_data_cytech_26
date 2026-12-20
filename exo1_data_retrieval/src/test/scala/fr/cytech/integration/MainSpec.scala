package fr.cytech.integration

import java.io.{ByteArrayInputStream, ByteArrayOutputStream}
import java.nio.file.Paths
import java.time.YearMonth

import org.scalatest.flatspec.AnyFlatSpec
import org.scalatest.matchers.should.Matchers

/** Tests unitaires de l'Ex 1, sans réseau ni RustFS. */
class MainSpec extends AnyFlatSpec with Matchers {

  private val current = YearMonth.of(2026, 12)

  private def ym(text: String): YearMonth = YearMonth.parse(text)

  "Months.parse" should "lire un mois au format AAAA-MM" in {
    Months.parse("2026-10", current) shouldBe Right(Seq(ym("2026-10")))
  }

  it should "lire une plage qui change d'année, bornes incluses" in {
    Months.parse("2025-11:2026-02", current) shouldBe Right(Seq("2025-11", "2025-12", "2026-01", "2026-02").map(ym))
  }

  it should "refuser un format invalide" in {
    Seq("2026-13", "202610", "2026/10", "", "oct-2026", "2026-01:2026-02:2026-03").foreach { text =>
      withClue(s"« $text » : ")(Months.parse(text, current).isLeft shouldBe true)
    }
  }

  it should "refuser une plage à l'envers" in {
    Months.parse("2026-10:2026-01", current).isLeft shouldBe true
  }

  it should "refuser le mois en cours et les mois futurs, jamais publiés" in {
    Months.parse("2026-12", current).isLeft shouldBe true
    Months.parse("2027-01", current).isLeft shouldBe true
    Months.parse("2026-11", current) shouldBe Right(Seq(ym("2026-11")))
  }

  it should "refuser un mois antérieur aux premières publications (2009-01)" in {
    Months.parse("2008-12", current).isLeft shouldBe true
    Months.parse("2009-01", current).isRight shouldBe true
  }

  "Months.latestCandidates" should "proposer les mois précédents, du plus récent au plus ancien" in {
    Months.latestCandidates(current, depth = 3) shouldBe Seq(ym("2026-11"), ym("2026-10"), ym("2026-09"))
  }

  "TaxiFiles" should "construire le nom du fichier publié par la TLC" in {
    TaxiFiles.fileName(ym("2026-01")) shouldBe "yellow_tripdata_2026-01.parquet"
  }

  it should "construire l'adresse de téléchargement sans double barre oblique" in {
    TaxiFiles.sourceUrl("https://d37ci6vzurychx.cloudfront.net/trip-data/", ym("2026-10")) shouldBe
      "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2026-10.parquet"
  }

  it should "ranger l'objet sous le préfixe nyc_raw du bucket" in {
    TaxiFiles.objectKey("/nyc_raw/", ym("2026-10")) shouldBe "nyc_raw/yellow_tripdata_2026-10.parquet"
    TaxiFiles.objectKey("", ym("2026-10")) shouldBe "yellow_tripdata_2026-10.parquet"
    TaxiFiles.s3aUri("nyc-datalake", "nyc_raw/yellow_tripdata_2026-10.parquet") shouldBe
      "s3a://nyc-datalake/nyc_raw/yellow_tripdata_2026-10.parquet"
  }

  "AppConfig.fromEnv" should "prendre les valeurs de la stack locale quand rien n'est défini" in {
    val config = AppConfig.fromEnv(Map.empty).toOption.get
    config.s3Endpoint shouldBe "http://localhost:9000"
    config.bucket shouldBe "nyc-datalake"
    config.rawPrefix shouldBe "nyc_raw"
    config.localRawDir shouldBe Paths.get("../data/raw").toAbsolutePath.normalize()
  }

  it should "lire les variables d'environnement et ignorer les valeurs vides" in {
    val env = Map("S3_ENDPOINT" -> "http://rustfs:9000", "S3_BUCKET" -> "mon-lac", "S3_RAW_PREFIX" -> "  ")
    val config = AppConfig.fromEnv(env).toOption.get
    config.s3Endpoint shouldBe "http://rustfs:9000"
    config.bucket shouldBe "mon-lac"
    config.rawPrefix shouldBe "nyc_raw"
  }

  it should "refuser un nom de bucket invalide (nyc_raw est un préfixe, pas un bucket)" in {
    AppConfig.fromEnv(Map("S3_BUCKET" -> "nyc_raw")).isLeft shouldBe true
    Seq("ab", "Majuscule", "-tiret", "a..b").foreach(name => AppConfig.isValidBucketName(name) shouldBe false)
    AppConfig.isValidBucketName("nyc-datalake") shouldBe true
  }

  it should "ne jamais afficher la clé secrète dans les logs" in {
    val config = AppConfig.fromEnv(Map("S3_SECRET_KEY" -> "tres-secret")).toOption.get
    config.describe should not include "tres-secret"
  }

  "CliOptions.parse" should "utiliser le mode direct et la vérification Spark par défaut" in {
    CliOptions.parse(Nil, current) shouldBe Right(CliOptions())
    CliOptions().mode shouldBe Mode.Direct
    CliOptions().verify shouldBe true
  }

  it should "lire le mode, les options et plusieurs mois, triés et sans doublon" in {
    val parsed = CliOptions.parse(Seq("--mode", "local", "2026-10", "--force", "2026-08:2026-10", "--no-verify"), current)
    parsed shouldBe Right(
      CliOptions(
        months = Seq(ym("2026-08"), ym("2026-09"), ym("2026-10")),
        mode = Mode.Local,
        force = true,
        verify = false
      )
    )
  }

  it should "refuser une option inconnue, un mode inconnu ou un --mode sans valeur" in {
    CliOptions.parse(Seq("--vite"), current).isLeft shouldBe true
    CliOptions.parse(Seq("--mode", "ftp"), current).isLeft shouldBe true
    CliOptions.parse(Seq("--mode"), current).isLeft shouldBe true
  }

  it should "refuser un mois invalide parmi les arguments" in {
    CliOptions.parse(Seq("2026-10", "2026-14"), current).isLeft shouldBe true
  }

  "DataLake.s3aOptions" should "configurer S3A pour RustFS : endpoint, adresse en chemin, sans SSL" in {
    val options = DataLake.s3aOptions(AppConfig.fromEnv(Map.empty).toOption.get)
    options("fs.s3a.endpoint") shouldBe "http://localhost:9000"
    options("fs.s3a.path.style.access") shouldBe "true"
    options("fs.s3a.connection.ssl.enabled") shouldBe "false"
    options should not contain key("fs.s3a.fast.upload.buffer")
  }

  it should "garder les morceaux en mémoire en mode direct (rien sur le disque local)" in {
    val options = DataLake.s3aOptions(AppConfig.fromEnv(Map.empty).toOption.get, streamingUpload = true)
    options("fs.s3a.fast.upload.buffer") shouldBe "bytebuffer"
  }

  "Streams.copy" should "copier tout le flux et signaler l'avancement par quarts" in {
    val data = Array.tabulate[Byte](3 * 1024 * 1024)(i => (i % 127).toByte)
    val out = new ByteArrayOutputStream()
    val steps = scala.collection.mutable.ArrayBuffer.empty[Int]
    val copied = Streams.copy(new ByteArrayInputStream(data), out, data.length.toLong, steps += _)
    copied shouldBe data.length
    out.toByteArray shouldBe data
    steps.toSeq shouldBe Seq(25, 50, 75, 100)
  }
}
