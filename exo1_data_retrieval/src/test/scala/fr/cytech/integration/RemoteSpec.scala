package fr.cytech.integration

import java.io.{FileNotFoundException, IOException}
import java.net.{InetAddress, InetSocketAddress, ServerSocket}
import java.nio.charset.StandardCharsets.UTF_8
import java.nio.file.{Files, Path => JPath}
import java.time.{Duration, YearMonth}
import java.util.Comparator
import java.util.concurrent.{CountDownLatch, Executors, TimeUnit}

import scala.jdk.CollectionConverters._

import com.sun.net.httpserver.{HttpExchange, HttpServer}
import org.apache.hadoop.conf.Configuration
import org.apache.hadoop.fs.{FileSystem, Path}
import org.scalatest.BeforeAndAfterAll
import org.scalatest.funsuite.AnyFunSuite

/** Téléchargement HTTP contre un faux serveur local : aucun accès au réseau. */
class RemoteSpec extends AnyFunSuite with BeforeAndAfterAll {

  private val Body = "contenu parquet simulé"
  /** Tests d'une réponse HTTP : délais larges, pour ne pas échouer sur une machine chargée ou au démarrage à froid. */
  private val wideTimeouts = HttpTimeouts(Duration.ofSeconds(5), Duration.ofSeconds(5))

  /**
   * Tests d'un timeout : délais courts pour rester rapides. Une réponse lente ne peut que déclencher le timeout
   * plus tôt, c'est-à-dire l'erreur attendue : ces tests ne dépendent pas de la vitesse de la machine.
   */
  private val shortTimeouts = HttpTimeouts(Duration.ofSeconds(2), Duration.ofMillis(300))
  private val release = new CountDownLatch(1)
  /** Un thread par requête : le handler bloqué de 2025-04 ne retarde pas les autres tests (l'executor par défaut n'en a qu'un). */
  private val executor = Executors.newCachedThreadPool()

  private val server: HttpServer = {
    val s = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress, 0), 0)
    s.createContext("/", (exchange: HttpExchange) => handle(exchange))
    s.setExecutor(executor)
    s.start()
    s
  }

  private val baseUrl = s"http://127.0.0.1:${server.getAddress.getPort}/trip-data"

  /** 2025-01 et 2025-03 publiés, 2025-02 absent (404), 2030-01 pas encore publié (403), 2025-04 bloqué en plein envoi. */
  private def handle(exchange: HttpExchange): Unit = {
    val path = exchange.getRequestURI.getPath
    def status(code: Int): Unit = exchange.sendResponseHeaders(code, -1)
    try {
      if (path.endsWith("2025-02.parquet")) status(404)
      else if (path.endsWith("2030-01.parquet")) status(403)
      else if (path.endsWith("2025-04.parquet")) {
        exchange.sendResponseHeaders(200, 1000)
        exchange.getResponseBody.write(Array.fill[Byte](10)(1))
        exchange.getResponseBody.flush()
        release.await(30, TimeUnit.SECONDS)
      } else {
        val bytes = Body.getBytes(UTF_8)
        exchange.sendResponseHeaders(200, bytes.length)
        exchange.getResponseBody.write(bytes)
      }
    } finally exchange.close()
  }

  override def afterAll(): Unit = {
    release.countDown()
    server.stop(0)
    executor.shutdownNow()
  }

  private def url(year: Int, month: Int): String = Sources.url(YearMonth.of(year, month), baseUrl)

  test("un mois absent (HTTP 404) est signalé avec son URL") {
    val e = intercept[FileNotFoundException](Main.openRemote(url(2025, 2), wideTimeouts))
    assert(e.getMessage.contains("HTTP 404"))
    assert(e.getMessage.contains("yellow_tripdata_2025-02.parquet"))
  }

  test("un mois pas encore publié (HTTP 403) est signalé comme tel") {
    val e = intercept[FileNotFoundException](Main.openRemote(url(2030, 1), wideTimeouts))
    assert(e.getMessage.contains("HTTP 403 (mois probablement pas encore publié par la TLC)"))
  }

  test("un mois publié (HTTP 200) est lu en entier") {
    val in = Main.openRemote(url(2025, 1), wideTimeouts)
    try assert(new String(in.readAllBytes(), UTF_8) == Body)
    finally in.close()
  }

  test("un serveur qui ne répond jamais finit en erreur au bout du timeout de lecture") {
    val silent = new ServerSocket(0, 1, InetAddress.getLoopbackAddress)
    try {
      val start = System.nanoTime()
      intercept[IOException](Main.openRemote(s"http://127.0.0.1:${silent.getLocalPort}/x.parquet", shortTimeouts))
      assert(System.nanoTime() - start < TimeUnit.SECONDS.toNanos(5))
    } finally silent.close()
  }

  test("un mois non publié est signalé et les mois suivants sont quand même traités") {
    val months = Seq(YearMonth.of(2025, 1), YearMonth.of(2025, 2), YearMonth.of(2030, 1), YearMonth.of(2025, 3))
    val report = Main.processAll(months) { month =>
      val in = Main.openRemote(Sources.url(month, baseUrl), wideTimeouts)
      try in.readAllBytes()
      finally in.close()
    }
    assert(report.succeeded == Seq(YearMonth.of(2025, 1), YearMonth.of(2025, 3)))
    assert(report.failed.map(_._1) == Seq(YearMonth.of(2025, 2), YearMonth.of(2030, 1)))
    assert(report.failed.head._2.contains("HTTP 404"))
    assert(report.failed(1)._2.contains("HTTP 403"))
    assert(report.exitCode == Main.ExitMonthFailed)
  }

  test("une connexion bloquée en plein téléchargement finit en erreur sans laisser de .part") {
    val dir: JPath = Files.createTempDirectory("exo1-remote")
    try {
      val fs = FileSystem.getLocal(new Configuration())
      val target = new Path(dir.toUri.toString, "yellow_tripdata_2025-04.parquet")
      intercept[IOException](Main.writeAtomically(fs, target, Main.openRemote(url(2025, 4), shortTimeouts)))
      assert(Files.list(dir).iterator().asScala.isEmpty)
    } finally Files.walk(dir).sorted(Comparator.reverseOrder[JPath]()).iterator().asScala.foreach(p => Files.delete(p))
  }
}
