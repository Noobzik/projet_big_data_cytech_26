package fr.cytech.integration

import java.io.{ByteArrayInputStream, ByteArrayOutputStream, IOException, InputStream}
import java.nio.file.Files

import org.apache.hadoop.conf.Configuration
import org.apache.hadoop.fs.{FileSystem, Path => FsPath}
import org.scalatest.funsuite.AnyFunSuite

class MainSpec extends AnyFunSuite {

  // ---------- TlcSource ----------

  test("url and file name follow the NYC TLC naming") {
    assert(TlcSource.fileName("2026-01") == "yellow_tripdata_2026-01.parquet")
    assert(TlcSource.url("2026-01") ==
      "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2026-01.parquet")
  }

  test("validateMonth accepts yyyy-MM only") {
    assert(TlcSource.validateMonth("2026-12") == Right("2026-12"))
    Seq("2026-13", "2026-00", "2026-1", "26-01", "january", "").foreach { m =>
      assert(TlcSource.validateMonth(m).isLeft, s"'$m' should be rejected")
    }
  }

  // ---------- Args ----------

  test("parse a valid command line") {
    assert(Args.parse(Seq("direct", "2026-01", "2026-02")) ==
      Right(Args(Mode.Direct, Seq("2026-01", "2026-02"), overwrite = false)))
    assert(Args.parse(Seq("LOCAL", "2026-01", "--overwrite")) ==
      Right(Args(Mode.Local, Seq("2026-01"), overwrite = true)))
  }

  test("duplicate months are downloaded once") {
    assert(Args.parse(Seq("upload", "2026-01", "2026-01")).map(_.months) == Right(Seq("2026-01")))
  }

  test("reject bad command lines") {
    Seq(
      Seq(),                            // nothing
      Seq("direct"),                    // no month
      Seq("fetch", "2026-01"),          // unknown mode
      Seq("direct", "2026-13"),         // bad month
      Seq("direct", "2026-01", "--force") // unknown option
    ).foreach(a => assert(Args.parse(a).isLeft, s"$a should be rejected"))
  }

  // ---------- Transfer ----------

  test("copy transfers every byte, across several buffers") {
    val data = Array.tabulate[Byte](3 * (1 << 20) + 17)(i => (i % 251).toByte)
    val out = new ByteArrayOutputStream()
    assert(Transfer.copy(new ByteArrayInputStream(data), out) == data.length)
    assert(out.toByteArray.sameElements(data))
  }

  private def withSourceFile(test: (java.nio.file.Path, Array[Byte]) => Unit): Unit = {
    val dir = Files.createTempDirectory("exo1-test")
    val data = "PAR1 fake parquet content".getBytes
    val src = dir.resolve("source.parquet")
    Files.write(src, data)
    test(src, data)
  }

  test("downloadToLocal writes the file and leaves no .part behind") {
    withSourceFile { (src, data) =>
      val target = src.getParent.resolve("raw").resolve("out.parquet")
      assert(Transfer.downloadToLocal(src.toUri.toString, target) == data.length)
      assert(Files.readAllBytes(target).sameElements(data))
      assert(!Files.exists(target.resolveSibling("out.parquet.part")))
    }
  }

  test("streamToFs and uploadFile write through a Hadoop FileSystem") {
    withSourceFile { (src, data) =>
      val fs = FileSystem.getLocal(new Configuration()).getRaw
      val streamed = new FsPath(src.getParent.resolve("streamed.parquet").toUri)
      val uploaded = new FsPath(src.getParent.resolve("uploaded.parquet").toUri)

      assert(Transfer.streamToFs(src.toUri.toString, fs, streamed, overwrite = false) == data.length)
      assert(Transfer.uploadFile(src, fs, uploaded, overwrite = false) == data.length)
      assert(fs.getFileStatus(streamed).getLen == data.length)
      assert(fs.getFileStatus(uploaded).getLen == data.length)
    }
  }

  test("a transfer that breaks mid-way leaves no truncated file behind") {
    val dir = Files.createTempDirectory("exo1-test")
    val fs = FileSystem.getLocal(new Configuration()).getRaw
    val target = new FsPath(dir.resolve("broken.parquet").toUri)
    val breaking = new InputStream {
      private var sent = 0
      override def read(): Int = { sent += 1; if (sent > 1000) throw new IOException("connection reset") else 1 }
    }
    assertThrows[IOException](Transfer.writeTo(breaking, fs, target, overwrite = false))
    assert(!fs.exists(target))
  }
}
