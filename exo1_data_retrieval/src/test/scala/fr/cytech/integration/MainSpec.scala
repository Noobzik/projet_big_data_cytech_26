package fr.cytech.integration

import java.io.{ByteArrayInputStream, ByteArrayOutputStream, IOException, InputStream}
import java.nio.file.{Files, Path}

import org.apache.hadoop.conf.Configuration
import org.apache.hadoop.fs.{FileSystem, Path => LakePath}
import org.scalatest.funsuite.AnyFunSuite

class MainSpec extends AnyFunSuite {

  private val localFs = FileSystem.getLocal(new Configuration()).getRaw

  private def tempFile(content: Array[Byte]): Path = {
    val file = Files.createTempDirectory("exo1").resolve("source.parquet")
    Files.write(file, content)
  }


  test("NYC TLC url follows the official naming") {
    assert(TlcSource.url("2026-01") ==
      "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2026-01.parquet")
  }

  test("only yyyy-MM months are valid") {
    assert(TlcSource.isValidMonth("2026-12"))

    Seq("2026-13", "2026-00", "2026-1", "26-01", "january", "")
      .foreach(month => assert(!TlcSource.isValidMonth(month), month))
  }


  test("a valid command line is parsed") {
    assert(Args.parse(Seq("direct", "2026-01", "2026-02")) ==
      Right(Args(Mode.Direct, Seq("2026-01", "2026-02"), overwrite = false)))

    assert(Args.parse(Seq("LOCAL", "2026-01", "2026-01", "--overwrite")) ==
      Right(Args(Mode.Local, Seq("2026-01"), overwrite = true)))
  }

  test("an invalid command line is rejected") {
    Seq(
      Seq(),
      Seq("direct"),
      Seq("fetch", "2026-01"),
      Seq("direct", "2026-13"),
      Seq("direct", "2026-01", "--force")
    ).foreach(args => assert(Args.parse(args).isLeft, args))
  }


  test("copy keeps every byte, across several chunks") {
    val data = Array.tabulate[Byte](3 * 1024 * 1024 + 17)(i => (i % 251).toByte)
    val out  = new ByteArrayOutputStream()

    assert(Transfer.copy(new ByteArrayInputStream(data), out) == data.length)
    assert(out.toByteArray.sameElements(data))
  }

  test("download writes the file and leaves no .part behind") {
    val data   = "PAR1 fake parquet".getBytes
    val source = tempFile(data)
    val target = source.getParent.resolve("raw").resolve("out.parquet")

    assert(Transfer.download(source.toUri.toString, target) == data.length)
    assert(Files.readAllBytes(target).sameElements(data))
    assert(!Files.exists(target.resolveSibling("out.parquet.part")))
  }

  test("write copies a stream into a Hadoop file system") {
    val data   = "PAR1 fake parquet".getBytes
    val source = tempFile(data)
    val target = new LakePath(source.getParent.resolve("lake.parquet").toUri)

    assert(Transfer.write(Transfer.open(source.toUri.toString), localFs, target) == data.length)
    assert(localFs.getFileStatus(target).getLen == data.length)
  }

  test("a transfer that breaks mid-way leaves no truncated file") {
    val target = new LakePath(Files.createTempDirectory("exo1").resolve("broken.parquet").toUri)

    val brokenConnection = new InputStream {
      private var sent = 0

      override def read(): Int = {
        sent += 1
        if (sent > 1000) throw new IOException("connection reset") else 1
      }
    }

    assertThrows[IOException](Transfer.write(brokenConnection, localFs, target))
    assert(!localFs.exists(target))
  }
}
