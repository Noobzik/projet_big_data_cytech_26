"""Tests de validation des données de l'exercice 5."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

import pandas as pd

from prediction import (
    ARRIVEE, CANAL, DATE, DEPART, PRIX,
    entrainer, lire_parquet, predire, preparer,
)


class DistanceTest(unittest.TestCase):
    def test_distance_entrainement(self):
        from prediction import DISTANCE, verifier_distance

        courses = pd.DataFrame({DISTANCE: [0, 3.5, -1, None, float("inf")]})
        _, valides = verifier_distance(courses)
        self.assertEqual(valides.tolist(), [True, True, False, False, False])
        with self.assertRaises(ValueError):
            verifier_distance(pd.DataFrame())

    def test_distance_inference(self):
        from prediction import DISTANCE

        modele = Mock()
        modele.feature_names_in_ = [DISTANCE]
        modele.predict.return_value = [20]
        for distance in (None, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                predire(modele, 1, 2, "2026-09-01T10:00", distance=distance)
        modele.predict.assert_not_called()
        self.assertEqual(
            predire(modele, 1, 2, "2026-09-01T10:00", distance=3.5), 20
        )
        self.assertEqual(modele.predict.call_args.args[0].iloc[0, 0], 3.5)


class ValidationTest(unittest.TestCase):
    def test_canal_facultatif_et_code_inconnu(self):
        courses = pd.DataFrame({
            DEPART: [1] * 3,
            ARRIVEE: [2] * 3,
            DATE: ["2026-09-01"] * 3,
            CANAL: [None, " hv0003 ", "nouveau"],
        })
        variables, valides = preparer(courses)
        self.assertTrue(valides.all())
        self.assertEqual(variables[CANAL].tolist(), [0, 5, 7])

    def test_distance_geographique_et_zone_sans_contour(self):
        courses = pd.DataFrame({
            DEPART: [132, 132, 265],
            ARRIVEE: [132, 161, 161],
            DATE: ["2026-09-01"] * 3,
        })
        variables, valides = preparer(courses)
        self.assertTrue(valides.all())
        self.assertEqual(variables["distance_centres"].iloc[0], 0)
        self.assertGreater(variables["distance_centres"].iloc[1], 0)
        self.assertTrue(pd.isna(variables["distance_centres"].iloc[2]))

    def test_tranche_horaire_et_weekend(self):
        courses = pd.DataFrame({
            DEPART: [1] * 3,
            ARRIVEE: [2] * 3,
            DATE: [
                "2026-09-04T03:59", "2026-09-04T04:00", "2026-09-05T04:00",
            ],
        })
        variables, valides = preparer(courses)
        self.assertTrue(valides.all())
        self.assertEqual(variables["trajet_tranche"].tolist(),
                         [1602, 1603, 1603])
        self.assertEqual(variables["trajet_weekend"].tolist(),
                         [534, 534, 535])

    def test_parquet_ancien_sans_canal(self):
        with TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "courses.parquet"
            courses = pd.DataFrame({
                DEPART: [1], ARRIVEE: [2],
                DATE: ["2026-09-01"], PRIX: [20],
            })
            courses.to_parquet(chemin)
            variables, _ = preparer(lire_parquet(str(chemin)))
        self.assertEqual(variables[CANAL].tolist(), [0])

    def test_zones_et_dates_invalides(self):
        courses = pd.DataFrame({
            DEPART: [1, 0, 3.5, 4],
            ARRIVEE: [265, 2, 3, 4],
            DATE: ["2026-09-01"] * 3 + ["invalide"],
        })
        _, valides = preparer(courses)
        self.assertEqual(valides.tolist(), [True, False, False, False])

    def test_entrainement_rejette_un_jeu_de_test_invalide(self):
        courses = pd.DataFrame({
            DEPART: [1] * 6,
            ARRIVEE: [2] * 6,
            DATE: ["2026-09-01"] * 5 + ["2026-09-30"],
            PRIX: [20] * 5 + [-10],
        })
        with self.assertRaises(ValueError):
            entrainer(courses, "2026-09")

    def test_inference_rejette_zone_et_date_invalides(self):
        modele = Mock()
        for zone, date in [(266, "2026-09-01T09:00"), (1, "demain")]:
            with self.subTest(zone=zone, date=date):
                with self.assertRaises(ValueError):
                    predire(modele, zone, 2, date)
        modele.predict.assert_not_called()

    def test_inference_rejette_les_options_invalides(self):
        modele = Mock()
        with self.assertRaises(ValueError):
            predire(modele, 1, 2, "2026-09-01T09:30", fournisseur=9)
        with self.assertRaises(ValueError):
            predire(modele, 1, 2, "2026-09-01T09:30", passagers=-1)
        modele.predict.assert_not_called()

    def test_inference_utilise_les_variables_du_modele(self):
        modele = Mock()
        modele.feature_names_in_ = [DEPART, ARRIVEE, "heure",
                                    "jour_semaine", "trajet",
                                    "trajet_tranche", "trajet_weekend"]
        modele.predict.return_value = [21.5]
        self.assertEqual(predire(modele, 1, 2, "2026-09-01T09:30"), 21.5)
        self.assertEqual(
            modele.predict.call_args.args[0].iloc[0].tolist(),
            [1, 2, 9, 1, 267, 1604, 534],
        )
