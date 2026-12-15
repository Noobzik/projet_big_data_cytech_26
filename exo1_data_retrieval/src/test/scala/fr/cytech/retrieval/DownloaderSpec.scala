package fr.cytech.retrieval

import java.io.IOException
import java.net.{InetAddress, InetSocketAddress}
import java.nio.charset.StandardCharsets.UTF_8
import java.nio.file.{Files, Path}

import com.sun.net.httpserver.HttpServer
import org.scalatest.funsuite.AnyFunSuite

/** The download tests use a small local web server instead of the TLC website. */
class DownloaderSpec extends AnyFunSuite {

  /** Runs a test with a web server that only publishes January 2024, and an empty folder. */
  private def withServer(content: Array[Byte])(test: (String, Path) => Unit): Unit = {
    val server = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress, 0), 0)
    server.createContext("/", exchange => {
      if (exchange.getRequestURI.getPath == "/yellow_tripdata_2024-01.parquet") {
        exchange.sendResponseHeaders(200, content.length)
        exchange.getResponseBody.write(content)
      } else exchange.sendResponseHeaders(404, -1)
      exchange.close()
    })
    val dir = Files.createTempDirectory("exo1-test")
    server.start()
    try test(s"http://${server.getAddress.getAddress.getHostAddress}:${server.getAddress.getPort}", dir)
    finally {
      server.stop(0)
      dir.toFile.listFiles().foreach(_.delete())
      Files.delete(dir)
    }
  }

  test("fileName pads the month with a zero") {
    assert(Downloader.fileName(2024, 1) == "yellow_tripdata_2024-01.parquet")
  }

  test("fileName accepts months 1 to 12 only") {
    assert(Downloader.fileName(2024, 12) == "yellow_tripdata_2024-12.parquet")
    for (month <- Seq(0, 13)) {
      val error = intercept[IllegalArgumentException](Downloader.fileName(2024, month))
      assert(error.getMessage.contains("month must be between 1 and 12"))
    }
  }

  test("url points to the TLC file of the month") {
    assert(Downloader.url(2024, 3) ==
      "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-03.parquet")
  }

  test("download saves the same bytes and replaces an existing file") {
    val content = Array.tabulate[Byte](100000)(_.toByte)
    withServer(content) { (baseUrl, dir) =>
      val target = dir.resolve("yellow_tripdata_2024-01.parquet")
      Files.write(target, "old content".getBytes(UTF_8))
      assert(Downloader.download(2024, 1, dir, baseUrl) == target)
      assert(Files.readAllBytes(target).sameElements(content))
    }
  }

  test("download of an unpublished month fails and leaves no file") {
    withServer(Array.emptyByteArray) { (baseUrl, dir) =>
      intercept[IOException](Downloader.download(2024, 2, dir, baseUrl))
      assert(dir.toFile.list().isEmpty)
    }
  }
}
