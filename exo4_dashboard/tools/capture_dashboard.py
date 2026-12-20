"""Captures d'écran du tableau de bord pour le rapport (docs/images/).

Pilote Google Chrome (déjà installé) avec Playwright, Streamlit doit tourner.
Depuis exo4_dashboard/

    uv run --no-project --with playwright python tools/capture_dashboard.py \\
        ../docs/images
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1])
URL = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8501"
TABS = [
    ("Évolution", "ex4_1_evolution.png"),
    ("Heures et jours", "ex4_2_heures_et_jours.png"),
    ("Zones", "ex4_3_zones.png"),
    ("Paiements", "ex4_4_paiements.png"),
    ("Qualité des données", "ex4_5_qualite_des_donnees.png"),
]
WIDTH = 1440

MAIN_HEIGHT = """() => {
  const main = document.querySelector('[data-testid="stMain"]')
    || document.querySelector('section.main');
  return main ? main.scrollHeight : document.body.scrollHeight;
}"""

CONTENT_BOX = """(withHeader) => {
  const block = document.querySelector('[data-testid="stMainBlockContainer"]')
    .firstElementChild.getBoundingClientRect();
  const tabs = document.querySelector('[role="tablist"]')
    .getBoundingClientRect();
  const top = withHeader ? block.top : tabs.top;
  return {x: block.left - 16, y: top - 16, width: block.width + 32,
          height: block.bottom - top + 32};
}"""


def wait_until_idle(page):
    """Attend que Streamlit ait fini d'exécuter le script et de dessiner."""
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stStatusWidget\"]')",
        timeout=120000)
    page.wait_for_timeout(1500)


def full_capture(page, path, with_header):
    """Agrandit la fenêtre à la hauteur du contenu, puis capture le contenu.

    Les marges blanches sont coupées. Le titre, la période et les
    indicateurs, identiques dans tous les onglets, ne sont gardés que si
    ``with_header`` est vrai ; sinon la capture commence aux onglets.
    """
    height = page.evaluate(MAIN_HEIGHT)
    page.set_viewport_size({"width": WIDTH, "height": int(height) + 40})
    page.wait_for_timeout(1200)
    clip = page.evaluate(CONTENT_BOX, with_header)
    page.screenshot(path=str(path), clip=clip)
    page.set_viewport_size({"width": WIDTH, "height": 900})
    print(f"{path.name} : {int(clip['width'])} x {int(clip['height'])}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": WIDTH, "height": 900},
                                locale="fr-FR")
        page.on("console", lambda message: errors.append(message.text)
                if message.type == "error" else None)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(URL, wait_until="networkidle")
        page.wait_for_selector('[data-testid="stMetric"]', timeout=120000)
        wait_until_idle(page)
        for tab, file_name in TABS:
            page.get_by_role("tab", name=tab).click()
            wait_until_idle(page)
            exceptions = page.locator('[data-testid="stException"]').count()
            if exceptions:
                errors.append(f"{tab} : {exceptions} exception(s) Streamlit")
            full_capture(page, OUT / file_name,
                         with_header=tab == TABS[0][0])

        # Survol de la courbe des courses par jour, avec le réticule et
        # l'info-bulle
        page.get_by_role("tab", name="Évolution").click()
        wait_until_idle(page)
        chart = page.locator('[data-testid="stVegaLiteChart"]').first
        box = chart.bounding_box()
        page.mouse.move(box["x"] + box["width"] * 0.62,
                        box["y"] + box["height"] * 0.5)
        page.wait_for_timeout(800)
        page.screenshot(path=str(OUT / "ex4_0_survol.png"),
                        clip={"x": box["x"] - 10, "y": box["y"] - 70,
                              "width": box["width"] + 20,
                              "height": box["height"] + 90})
        print("ex4_0_survol.png")
        browser.close()
    print("Erreurs de la page :", errors if errors else "aucune")


if __name__ == "__main__":
    main()
