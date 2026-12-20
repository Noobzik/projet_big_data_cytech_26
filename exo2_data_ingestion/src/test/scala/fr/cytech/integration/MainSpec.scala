package fr.cytech.integration

import java.io.FileNotFoundException
import java.nio.file.{Files, Path => JPath}
import java.time.{LocalDateTime, YearMonth}

import org.apache.commons.io.FileUtils
import org.apache.spark.sql.DataFrame
import org.scalatest.funsuite.AnyFunSuite

class MainSpec extends AnyFunSuite with TestTrips {

  private val contract = Contract.load().fold(e => throw new IllegalStateException(e), identity)
  private val jan2025 = YearMonth.of(2025, 1)
  private val feb2025 = YearMonth.of(2025, 2)

  private val technicalColumns = Seq("source_file", "ingested_at", "year", "month")

  /** Un faux Data Lake sur le disque local : mêmes préfixes que dans RustFS. */
  private final class LocalLake(root: JPath) {
    val clean: String = root.resolve(Lake.CleanPrefix).toString
    val quarantine: String = root.resolve(Lake.QuarantinePrefix).toString
    def raw(month: YearMonth): String = root.resolve(Lake.RawPrefix).resolve(Lake.fileName(month)).toString

    def put(month: YearMonth, rows: Seq[Map[String, Any]]): Unit = rawDf(rows).write.mode("overwrite").parquet(raw(month))

    def ingest(month: YearMonth, sinks: Seq[ValidatedSink] = Nil): IngestionReport =
      Main.ingest(spark, contract, month, raw(month), clean, quarantine, sinks)

    def read(path: String): DataFrame = spark.read.parquet(path)
    def count(path: String, month: YearMonth): Long =
      read(path).filter(s"year = ${month.getYear} AND month = ${month.getMonthValue}").count()
  }

  private def withLake(body: LocalLake => Unit): Unit = {
    val dir = Files.createTempDirectory("exo2-lake-")
    try body(new LocalLake(dir))
    finally FileUtils.deleteDirectory(dir.toFile)
  }

  private def febTrip(overrides: (String, Any)*): Map[String, Any] =
    trip(Seq[(String, Any)](
      "tpep_pickup_datetime" -> LocalDateTime.of(2025, 2, 10, 9, 0),
      "tpep_dropoff_datetime" -> LocalDateTime.of(2025, 2, 10, 9, 15)) ++ overrides: _*)

  private val janRows = Seq(validTrip, trip("trip_distance" -> 4.0), trip("VendorID" -> 3))

  test("l'argument est un mois AAAA-MM, validé comme dans l'exo 1") {
    assert(Main.parseArgs(Array("2025-01")) == Right(jan2025))
    assert(Main.parseArgs(Array("2025-13")).isLeft)
    assert(Main.parseArgs(Array()).left.exists(_.startsWith("Usage")))
    assert(Main.parseArgs(Array("direct", "2025-01")).left.exists(_.startsWith("Usage")))
  }

  test("les chemins du Data Lake suivent les conventions du groupe") {
    assert(Lake.rawPath("datalake", jan2025) == "s3a://datalake/nyc_raw/yellow_tripdata_2025-01.parquet")
    assert(Lake.cleanPath("datalake") == "s3a://datalake/nyc_clean")
    assert(Lake.quarantinePath("datalake") == "s3a://datalake/quarantine")
    assert(Lake.partitionPath("s3a://datalake/nyc_clean", jan2025) == "s3a://datalake/nyc_clean/year=2025/month=1")
  }

  test("la configuration exige les identifiants S3") {
    assert(Config.fromEnv(Map.empty).isLeft)
    val ok = Config.fromEnv(Map("S3_ENDPOINT" -> "http://localhost:9000", "S3_ACCESS_KEY" -> "a", "S3_SECRET_KEY" -> "b"))
    assert(ok.map(_.bucket) == Right("datalake"))
  }

  test("un mois absent de nyc_raw donne un message clair") {
    withLake { lake =>
      val error = intercept[FileNotFoundException](lake.ingest(jan2025))
      assert(error.getMessage.contains("Fichier introuvable"))
      assert(error.getMessage.contains("Lancer d'abord l'exo 1"))
      assert(error.getMessage.contains("run direct 2025-01"))
    }
  }

  test("l'ingestion écrit nyc_clean et la quarantaine, partitionnés par year et month") {
    withLake { lake =>
      lake.put(jan2025, janRows)
      val report = lake.ingest(jan2025)

      assert((report.read, report.valid, report.rejected) == (3L, 2L, 1L))
      assert(report.rejectsByReason.map(_._1) == contract.rules.map(_.name))
      assert(report.rejectsByReason.toMap.apply("vendor_valide") == 1L)

      assert(Files.isDirectory(JPath.of(Lake.partitionPath(lake.clean, jan2025))))
      val clean = lake.read(lake.clean)
      assert(clean.columns.toSeq == contract.outputSchema.map(_.name) ++ technicalColumns)
      assert(clean.count() == 2)
      val row = clean.collect().head
      assert(row.getAs[String]("source_file") == lake.raw(jan2025))
      assert(row.getAs[Int]("year") == 2025 && row.getAs[Int]("month") == 1)

      val quarantine = lake.read(lake.quarantine)
      assert(reasons(quarantine) == List(List("vendor_valide")))
    }
  }

  test("relancer un mois le remplace sans doublons et sans toucher aux autres mois") {
    withLake { lake =>
      lake.put(jan2025, janRows)
      lake.put(feb2025, Seq(febTrip(), febTrip("trip_distance" -> 0.0)))
      lake.ingest(jan2025)
      lake.ingest(feb2025)
      lake.ingest(jan2025)

      assert(lake.count(lake.clean, jan2025) == 2)
      assert(lake.count(lake.quarantine, jan2025) == 1)
      assert(lake.count(lake.clean, feb2025) == 1)
      assert(lake.count(lake.quarantine, feb2025) == 1)
    }
  }

  test("une partition qui n'a plus de lignes au nouveau passage est supprimée") {
    withLake { lake =>
      lake.put(jan2025, janRows)
      lake.ingest(jan2025)
      lake.put(jan2025, Seq(validTrip))
      val report = lake.ingest(jan2025)

      assert(report.rejected == 0)
      assert(!Files.exists(JPath.of(Lake.partitionPath(lake.quarantine, jan2025))))
      assert(lake.count(lake.clean, jan2025) == 1)
    }
  }

  test("les destinations supplémentaires reçoivent les lignes valides du mois") {
    withLake { lake =>
      var received = Option.empty[(Long, YearMonth, Seq[String])]
      val sink = new ValidatedSink {
        def write(valid: DataFrame, month: YearMonth): Unit = received = Some((valid.count(), month, valid.columns.toSeq))
      }
      lake.put(jan2025, janRows)
      lake.ingest(jan2025, Seq(sink))
      assert(received.contains((2L, jan2025, contract.outputSchema.map(_.name) ++ technicalColumns)))
    }
  }
}
