package fr.cytech.integration

import com.sun.net.httpserver.{HttpExchange, HttpServer}
import org.apache.hadoop.conf.Configuration
import org.apache.hadoop.fs.permission.FsPermission
import org.apache.hadoop.fs.{FSDataInputStream, FSDataOutputStream, FileStatus, FileSystem, Path}
import org.apache.hadoop.util.Progressable
import org.apache.spark.sql.SparkSession
import org.scalatest.BeforeAndAfterAll
import org.scalatest.funsuite.AnyFunSuite

import java.io.{ByteArrayOutputStream, FileNotFoundException, IOException}
import java.net.{InetSocketAddress, URI}
import java.nio.charset.StandardCharsets
import java.util.concurrent.CopyOnWriteArrayList
import scala.collection.mutable

/**
 * FileSystem Hadoop minimal en mémoire pour tester downloadToS3A sous Windows
 * sans nécessiter RustFS ni winutils.exe.
 */
class InMemoryFileSystem extends FileSystem {
  private var fsUri: URI                         = URI.create("mem:///")
  val files: mutable.Map[String, Array[Byte]]    = mutable.Map.empty
  val deletedPaths: CopyOnWriteArrayList[String] = new CopyOnWriteArrayList[String]()
  var closedCount: Int                           = 0
  var failOnWrite: Boolean                       = false

  def reset(): Unit = {
    files.clear()
    deletedPaths.clear()
    closedCount = 0
    failOnWrite = false
  }

  override def initialize(name: URI, conf: Configuration): Unit = {
    super.initialize(name, conf)
    setConf(conf)
    fsUri = name
  }

  override def getScheme: String = "mem"

  override def getUri: URI = fsUri

  override def open(f: Path, bufferSize: Int): FSDataInputStream =
    throw new UnsupportedOperationException("open non utilisé dans ce test")

  override def create(
                       f: Path,
                       permission: FsPermission,
                       overwrite: Boolean,
                       bufferSize: Int,
                       replication: Short,
                       blockSize: Long,
                       progress: Progressable
                     ): FSDataOutputStream = {
    val key = f.toString
    if (!overwrite && files.contains(key)) {
      throw new IOException(s"Fichier déjà existant : $key")
    }
    val buffer = new ByteArrayOutputStream() {
      private var alreadyClosed = false

      override def write(b: Array[Byte], off: Int, len: Int): Unit = {
        if (failOnWrite) throw new IOException("Erreur d'écriture simulée")
        super.write(b, off, len)
      }

      override def close(): Unit = {
        if (!alreadyClosed) {
          alreadyClosed = true
          super.close()
          closedCount += 1
          files.put(key, toByteArray)
        }
      }
    }
    new FSDataOutputStream(buffer, null)
  }

  override def append(f: Path, bufferSize: Int, progress: Progressable): FSDataOutputStream =
    throw new UnsupportedOperationException("append non utilisé dans ce test")

  override def rename(src: Path, dst: Path): Boolean = false

  override def delete(f: Path, recursive: Boolean): Boolean = {
    val key = f.toString
    deletedPaths.add(key)
    files.remove(key).isDefined
  }

  override def listStatus(f: Path): Array[FileStatus] = Array.empty

  override def setWorkingDirectory(newDir: Path): Unit = ()

  override def getWorkingDirectory: Path = new Path(fsUri)

  override def mkdirs(f: Path, permission: FsPermission): Boolean = true

  override def getFileStatus(f: Path): FileStatus =
    files.get(f.toString) match {
      case Some(bytes) => new FileStatus(bytes.length.toLong, false, 1, 1024L, 0L, f)
      case None        => throw new FileNotFoundException(f.toString)
    }
}

class MainSpec extends AnyFunSuite with BeforeAndAfterAll {

  private var spark: SparkSession       = _
  private var memFs: InMemoryFileSystem = _

  override protected def beforeAll(): Unit = {
    spark = SparkSession.builder()
      .appName("NYC Taxi - Exercice 1 Unit Tests")
      .master("local[1]")
      .config("spark.ui.enabled", "false")
      .config("spark.hadoop.fs.mem.impl", classOf[InMemoryFileSystem].getName)
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    memFs = FileSystem
      .get(new URI("mem://test-bucket/"), spark.sparkContext.hadoopConfiguration)
      .asInstanceOf[InMemoryFileSystem]
  }

  override protected def afterAll(): Unit = {
    if (spark != null) spark.stop()
  }

  private def withMockServer(handler: HttpExchange => Unit)(block: String => Unit): Unit = {
    val server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0)
    server.createContext("/", (exchange: HttpExchange) => handler(exchange))
    server.start()
    try {
      block(s"http://127.0.0.1:${server.getAddress.getPort}")
    } finally {
      server.stop(0)
    }
  }

  private def drainAndCloseBody(exchange: HttpExchange): Unit = {
    val body = exchange.getRequestBody
    try {
      body.readAllBytes()
    } finally {
      body.close()
    }
  }

  // --- Test direct de la validation dans Main.main (avant connexion RustFS / Spark) ---

  test("main rejette les URLs non parquet et les arguments vides") {
    assertThrows[IllegalArgumentException] {
      Main.main(Array("https://example.test/data.csv"))
    }
    assertThrows[IllegalArgumentException] {
      Main.main(Array("   ,  "))
    }
  }

  // --- Tests de ensureBucketExists (API S3 simulée) ---

  private val ValidAclXml: String =
    """<?xml version="1.0" encoding="UTF-8"?>
      |<AccessControlPolicy xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
      |  <Owner>
      |    <ID>owner-id</ID>
      |    <DisplayName>owner</DisplayName>
      |  </Owner>
      |  <AccessControlList>
      |    <Grant>
      |      <Grantee xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="CanonicalUser">
      |        <ID>owner-id</ID>
      |        <DisplayName>owner</DisplayName>
      |      </Grantee>
      |      <Permission>FULL_CONTROL</Permission>
      |    </Grant>
      |  </AccessControlList>
      |</AccessControlPolicy>""".stripMargin

  private val NoSuchBucketXml: String =
    """<?xml version="1.0" encoding="UTF-8"?>
      |<Error>
      |  <Code>NoSuchBucket</Code>
      |  <Message>The specified bucket does not exist</Message>
      |  <BucketName>nyc-taxi</BucketName>
      |</Error>""".stripMargin

  private val BucketAlreadyOwnedXml: String =
    """<?xml version="1.0" encoding="UTF-8"?>
      |<Error>
      |  <Code>BucketAlreadyOwnedByYou</Code>
      |  <Message>Already exists</Message>
      |</Error>""".stripMargin

  private def sendXml(exchange: HttpExchange, statusCode: Int, xml: String): Unit = {
    val bytes = xml.getBytes(StandardCharsets.UTF_8)
    exchange.getResponseHeaders.set("Content-Type", "application/xml")
    exchange.sendResponseHeaders(statusCode, bytes.length.toLong)
    val os = exchange.getResponseBody
    try {
      os.write(bytes)
    } finally {
      os.close()
    }
  }

  // --- Tests de ensureBucketExists (API S3 simulée) ---

  test("ensureBucketExists crée le bucket (PUT) lorsqu'il n'existe pas (GET ?acl 404)") {
    val requests = new CopyOnWriteArrayList[String]()

    withMockServer { exchange =>
      try {
        drainAndCloseBody(exchange)
        val method = exchange.getRequestMethod
        requests.add(s"$method ${exchange.getRequestURI.getPath}")
        method match {
          case "GET"  => sendXml(exchange, 404, NoSuchBucketXml)
          case "HEAD" => exchange.sendResponseHeaders(404, -1)
          case "PUT"  => exchange.sendResponseHeaders(200, -1)
          case _      => exchange.sendResponseHeaders(405, -1)
        }
      } finally {
        exchange.close()
      }
    } { endpoint =>
      Main.ensureBucketExists(endpoint, "test-key", "test-secret", "us-east-1", "nyc-taxi")
    }

    assert(requests.contains("GET /nyc-taxi/"))
    assert(requests.contains("PUT /nyc-taxi/"))
  }

  test("ensureBucketExists n'appelle pas PUT lorsque le bucket existe déjà (GET ?acl 200)") {
    val requests = new CopyOnWriteArrayList[String]()

    withMockServer { exchange =>
      try {
        drainAndCloseBody(exchange)
        val method = exchange.getRequestMethod
        requests.add(s"$method ${exchange.getRequestURI.getPath}")
        method match {
          case "GET"  => sendXml(exchange, 200, ValidAclXml)
          case "HEAD" => exchange.sendResponseHeaders(200, -1)
          case _      => exchange.sendResponseHeaders(405, -1)
        }
      } finally {
        exchange.close()
      }
    } { endpoint =>
      Main.ensureBucketExists(endpoint, "test-key", "test-secret", "us-east-1", "nyc-taxi")
    }

    assert(requests.contains("GET /nyc-taxi/"))
    assert(!requests.contains("PUT /nyc-taxi/"))
  }

  test("ensureBucketExists ignore l'erreur BucketAlreadyOwnedByYou (HTTP 409 sur PUT)") {
    val requests = new CopyOnWriteArrayList[String]()

    withMockServer { exchange =>
      try {
        drainAndCloseBody(exchange)
        val method = exchange.getRequestMethod
        requests.add(s"$method ${exchange.getRequestURI.getPath}")
        method match {
          case "GET"  => sendXml(exchange, 404, NoSuchBucketXml)
          case "HEAD" => exchange.sendResponseHeaders(404, -1)
          case "PUT"  => sendXml(exchange, 409, BucketAlreadyOwnedXml)
          case _      => exchange.sendResponseHeaders(405, -1)
        }
      } finally {
        exchange.close()
      }
    } { endpoint =>
      Main.ensureBucketExists(endpoint, "test-key", "test-secret", "us-east-1", "nyc-taxi")
    }

    assert(requests.contains("GET /nyc-taxi/"))
    assert(requests.contains("PUT /nyc-taxi/"))
  }

  // --- Tests de downloadToS3A (HTTP + FileSystem simulés) ---

  test("downloadToS3A transfère les octets reçus en HTTP 200 et ferme le flux de sortie") {
    memFs.reset()
    val payload = "contenu-parquet-de-test-12345".getBytes(StandardCharsets.UTF_8)
    val target  = "mem://test-bucket/nyc_raw/yellow_tripdata_2026-08.parquet"

    withMockServer { exchange =>
      exchange.getResponseHeaders.set("Content-Type", "application/octet-stream")
      exchange.sendResponseHeaders(200, payload.length.toLong)
      val os = exchange.getResponseBody
      os.write(payload)
      os.close()
      exchange.close()
    } { baseUrl =>
      Main.downloadToS3A(s"$baseUrl/yellow_tripdata_2026-08.parquet", target, spark)
    }

    assert(memFs.closedCount == 1)
    assert(memFs.files.contains(target))
    assert(memFs.files(target).sameElements(payload))
    assert(memFs.deletedPaths.isEmpty)
  }

  test("downloadToS3A lève une RuntimeException sur HTTP 404 sans créer de fichier") {
    memFs.reset()
    val target = "mem://test-bucket/nyc_raw/absent.parquet"

    withMockServer { exchange =>
      exchange.sendResponseHeaders(404, -1)
      exchange.close()
    } { baseUrl =>
      val ex = intercept[RuntimeException] {
        Main.downloadToS3A(s"$baseUrl/absent.parquet", target, spark)
      }
      assert(ex.getMessage.contains("HTTP 404"))
    }

    assert(memFs.files.isEmpty)
  }

  test("downloadToS3A supprime le fichier incomplet si une erreur d'écriture survient") {
    memFs.reset()
    memFs.failOnWrite = true
    val payload = "donnees-partielles".getBytes(StandardCharsets.UTF_8)
    val target  = "mem://test-bucket/nyc_raw/partiel.parquet"

    withMockServer { exchange =>
      exchange.sendResponseHeaders(200, payload.length.toLong)
      val os = exchange.getResponseBody
      os.write(payload)
      os.close()
      exchange.close()
    } { baseUrl =>
      assertThrows[IOException] {
        Main.downloadToS3A(s"$baseUrl/partiel.parquet", target, spark)
      }
    }

    assert(!memFs.files.contains(target))
    assert(memFs.deletedPaths.contains(target))
  }
}