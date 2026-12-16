package fr.cytech.integration

import java.io.{ByteArrayInputStream, IOException, InputStream}
import java.nio.charset.StandardCharsets.UTF_8
import java.nio.file.{Files, Path => JPath}
import java.util.Comparator

import scala.jdk.CollectionConverters._

import org.apache.hadoop.conf.Configuration
import org.apache.hadoop.fs.{FileSystem, Path}
import org.scalatest.BeforeAndAfterEach
import org.scalatest.funsuite.AnyFunSuite

/** Mode direct : jamais de fichier tronqué ni de .part restant, testé sur le système de fichiers local de Hadoop. */
class AtomicWriteSpec extends AnyFunSuite with BeforeAndAfterEach {

  private val fs: FileSystem = FileSystem.getLocal(new Configuration())
  private var dir: JPath = _
  private def target: Path = new Path(dir.toUri.toString, "yellow_tripdata_2025-01.parquet")

  override def beforeEach(): Unit = dir = Files.createTempDirectory("exo1-atomic")

  override def afterEach(): Unit =
    Files.walk(dir).sorted(Comparator.reverseOrder[JPath]()).iterator().asScala.foreach(p => Files.delete(p))

  /** Fournit n octets puis échoue, comme une connexion coupée en plein téléchargement. */
  private def cutAfter(n: Int): InputStream = new InputStream {
    private var sent = 0
    override def read(): Int =
      if (sent < n) { sent += 1; 'x'.toInt }
      else throw new IOException("connexion coupée")
  }

  private def stream(text: String): InputStream = new ByteArrayInputStream(text.getBytes(UTF_8))

  private def content(path: Path): String = {
    val in = fs.open(path)
    try new String(in.readAllBytes(), UTF_8)
    finally in.close()
  }

  private def files: Seq[String] = Files.list(dir).iterator().asScala.map(_.getFileName.toString).toSeq

  test("un flux coupé ne laisse ni fichier du mois ni .part") {
    intercept[IOException](Main.writeAtomically(fs, target, cutAfter(10000)))
    assert(!fs.exists(target))
    assert(files.isEmpty, s"fichiers restants : $files")
  }

  test("un flux coupé laisse intact le fichier existant du même mois") {
    Main.writeAtomically(fs, target, stream("ancien contenu complet"))
    intercept[IOException](Main.writeAtomically(fs, target, cutAfter(10000)))
    assert(content(target) == "ancien contenu complet")
    assert(!files.exists(_.contains(Main.PartSuffix)), s"fichiers restants : $files")
  }

  test("une écriture réussie remplace le fichier existant et ne laisse pas de .part") {
    Main.writeAtomically(fs, target, stream("ancien"))
    val size = Main.writeAtomically(fs, target, stream("nouveau contenu"))
    assert(content(target) == "nouveau contenu")
    assert(size == "nouveau contenu".length)
    assert(!files.exists(_.contains(Main.PartSuffix)), s"fichiers restants : $files")
  }
}
