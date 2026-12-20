package fr.cytech.integration.utils

import fr.cytech.integration._
import java.nio.file.{Path, Paths}
import fr.cytech.testUtils._

class LocalFilesControllerSpec extends MainSpec with TestLogger {

  test("Résolution de chemin vers les datas sans collage de dossiers") {
    val resolvedPath: Path = LocalFilesController.resolvePath("data/quarantine")

    // 1. Vérifie que la racine est bien projectRoot (pas de "projet_big_datadata")
    resolvedPath.startsWith(LocalFilesController.projectRoot) shouldBe true

    // 2. Vérifie que "data" et "quarantine" sont bien deux dossiers distincts
    resolvedPath.getFileName.toString shouldBe "quarantine"
    resolvedPath.getParent.getFileName.toString shouldBe "data"
    resolvedPath.getParent.getParent shouldBe LocalFilesController.projectRoot
  }

  test("Résolution équivalente avec ou sans le préfixe ROOT/") {
    val withoutPrefix = LocalFilesController.resolvePath("data/quarantine")
    val withPrefix    = LocalFilesController.resolvePath("ROOT/data/quarantine")

    withoutPrefix shouldBe withPrefix
  }

  test("Résolution équivalente avec un / de départ, ne marche pas") {
    val resolvedPath = LocalFilesController.resolvePath("/data/quarantine")
    logger.error(resolvedPath.toString)

    resolvedPath.startsWith(LocalFilesController.projectRoot) shouldBe false
  }
}