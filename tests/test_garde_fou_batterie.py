"""Garde-fou batterie / détection de brownout (v0.4.0).

Ce que ces tests verrouillent, et pourquoi :

- **le refus** d'un travail long (>= 50 Ko) sur batterie faible (< 60 %) : mesuré sur le
  matériel, 75-87 Ko ont fait redémarrer le nœud 4 fois sur 4 sur batterie, et le service
  rapportait quand même un succès (feuille tronquée, aucune erreur) ;
- **les faux positifs** : batterie inconnue, travail court, `force: true` doivent passer —
  un garde-fou qui bloque une impression de 12 Ko sur batterie rendrait l'intégration
  inutilisable ;
- **la détection de brownout** par l'uptime du nœud : il doit MONTER ; s'il recule, le nœud
  a redémarré pendant le travail et le résultat doit le dire.

Les modules sont chargés par chemin : ils ne dépendent pas de Home Assistant, et ces tests
tournent donc sans instance HA.
"""
from __future__ import annotations

import importlib.util
import pathlib
import unittest

RACINE = pathlib.Path(__file__).resolve().parents[1]
PAQUET = RACINE / "custom_components" / "s002_printer"


def _charger(nom: str, fichier: str):
    spec = importlib.util.spec_from_file_location(nom, PAQUET / fichier)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


garde_fou = _charger("s002_garde_fou", "garde_fou.py")
trame = _charger("s002_trame_gf", "trame.py")


class TestVerdictPreflight(unittest.TestCase):
    def test_travail_long_batterie_faible_est_refuse(self):
        autorise, raison = garde_fou.verdict_preflight(40, 80_000)
        self.assertFalse(autorise)
        self.assertIn("batterie", raison)
        self.assertIn("force", raison)

    def test_travail_long_batterie_pleine_passe(self):
        autorise, raison = garde_fou.verdict_preflight(95, 80_000)
        self.assertTrue(autorise)
        self.assertIsNone(raison)

    def test_travail_court_batterie_faible_passe(self):
        # Le motif de validation (~12 Ko) doit passer même batterie basse.
        autorise, _ = garde_fou.verdict_preflight(20, 12_341)
        self.assertTrue(autorise)

    def test_batterie_inconnue_ne_bloque_pas(self):
        autorise, _ = garde_fou.verdict_preflight(None, 90_000)
        self.assertTrue(autorise)

    def test_force_passe_toujours(self):
        autorise, _ = garde_fou.verdict_preflight(10, 200_000, force=True)
        self.assertTrue(autorise)

    def test_seuils(self):
        # Juste sous la batterie minimale et juste au-dessus du volume minimal.
        self.assertFalse(
            garde_fou.verdict_preflight(
                garde_fou.SEUIL_BATTERIE_PCT - 1, garde_fou.SEUIL_JOB_LONG_OCTETS
            )[0]
        )
        self.assertTrue(
            garde_fou.verdict_preflight(
                garde_fou.SEUIL_BATTERIE_PCT, garde_fou.SEUIL_JOB_LONG_OCTETS
            )[0]
        )
        self.assertTrue(
            garde_fou.verdict_preflight(10, garde_fou.SEUIL_JOB_LONG_OCTETS - 1)[0]
        )


class TestVerdictBrownout(unittest.TestCase):
    def test_uptime_qui_recule_detecte_un_redemarrage(self):
        coupe, raison = garde_fou.verdict_brownout(3600, 12)
        self.assertTrue(coupe)
        self.assertIn("redémarré", raison)

    def test_uptime_qui_monte_est_normal(self):
        coupe, raison = garde_fou.verdict_brownout(3600, 3612)
        self.assertFalse(coupe)
        self.assertIsNone(raison)

    def test_absence_de_mesure_ne_conclut_pas(self):
        self.assertEqual(garde_fou.verdict_brownout(None, 12), (False, None))
        self.assertEqual(garde_fou.verdict_brownout(3600, None), (False, None))


class TestUptimeSecondes(unittest.TestCase):
    def test_suffixe_s_du_firmware(self):
        # Le firmware publie `uptime=123s` ; parser_status le rend donc en chaîne.
        self.assertEqual(trame.uptime_secondes("123s"), 123)
        self.assertEqual(trame.uptime_secondes("0s"), 0)

    def test_entier_nu(self):
        self.assertEqual(trame.uptime_secondes(42), 42)

    def test_valeurs_illisibles(self):
        self.assertIsNone(trame.uptime_secondes(None))
        self.assertIsNone(trame.uptime_secondes(""))
        self.assertIsNone(trame.uptime_secondes("abc"))


if __name__ == "__main__":
    unittest.main()
