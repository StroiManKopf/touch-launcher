"""Tests für die mitgelieferte pc/config.json (neutrale Standard-Kacheln) und die Übernahme
einer alten config.json (Fixture tests/alte_config.json, anonymisiert)."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import kacheln_daten as kd  # noqa: E402
import kachelsatz  # noqa: E402
import symbol_holen  # noqa: E402

PC = Path(__file__).resolve().parent.parent
STANDARD = json.loads((PC / "config.json").read_text(encoding="utf-8"))
ALT = json.loads((Path(__file__).resolve().parent / "alte_config.json").read_text(encoding="utf-8"))


class StandardConfigTest(unittest.TestCase):
    def test_neues_format_ohne_uebernahme(self):
        self.assertEqual(STANDARD["version"], kd.CONFIG_VERSION)
        self.assertIn(STANDARD["sprache"], ("de", "en"))
        neu, geaendert = kd.config_uebernehmen(STANDARD, Path(tempfile.gettempdir()))
        self.assertFalse(geaendert)
        self.assertEqual(neu, STANDARD)

    def test_satz_gueltig(self):
        kacheln = STANDARD["kacheln"]
        self.assertTrue(kacheln)
        for sprache in ("de", "en"):
            self.assertEqual(kd.satz_pruefen(kacheln, sprache), [])

    def test_kennungen_eindeutig_und_gueltig(self):
        ids = [k["id"] for k in STANDARD["kacheln"]]
        self.assertEqual(len(ids), len(set(ids)))
        for kennung in ids:
            self.assertRegex(kennung, r"^[a-z0-9-]+$")
            self.assertLessEqual(len(kennung), kd.KENNUNG_MAX)

    def test_felder_im_neuen_format(self):
        for k in STANDARD["kacheln"]:
            self.assertNotIn("startmenue", k)
            self.assertIn(k["art"], kd.ARTEN)
            self.assertEqual(k["icon"], "auto")  # Symbole holt die App selbst
            self.assertFalse(k["hintergrund_weg"])

    def test_keine_rechnerdaten(self):
        text = (PC / "config.json").read_text(encoding="utf-8")
        for k in STANDARD["kacheln"]:
            self.assertNotIn("!", k["ziel"])  # keine App-ID aus dem Startmenü
        self.assertIsNone(re.search(r"\{[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-", text))  # keine GUID
        self.assertIsNone(re.search(r"(?i)[a-z]:\\users\\", text))  # kein Benutzerpfad

    def test_dateiziele_liegen_im_windows_ordner(self):
        for k in STANDARD["kacheln"]:
            if k["art"] == "datei":
                self.assertRegex(k["ziel"], r"(?i)^[a-z]:\\Windows\\(System32\\)?[a-z]+\.exe$")

    def test_adressen_haben_schema(self):
        for k in STANDARD["kacheln"]:
            if k["art"] == "adresse":
                self.assertIsNotNone(kd.adresse_schema(k["ziel"]))

    def test_start_aktion_je_kachel(self):
        for k in STANDARD["kacheln"]:
            aktion = kachelsatz.start_aktion(k, lambda s: True, lambda p: True)
            self.assertEqual(aktion, ("startfile", k["ziel"]))


class ErststartTest(unittest.TestCase):
    """Neuer PC: config.json ohne icons/ -> roh_icon_holen legt für jede Kachel ein Symbol an
    (Codepfad: Launcher.icons_nachholen -> roh_icon_holen), satz_bauen macht daraus den Satz."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ordner = Path(self._tmp.name)

    def _holen(self, shell_ok):
        aufrufe = []

        def shell(name, datei):
            aufrufe.append(name)
            if shell_ok:
                Image.new("RGBA", (256, 256), (10, 120, 200, 255)).save(datei, "PNG")
            return shell_ok

        with mock.patch.object(symbol_holen, "shell_symbol", shell), \
                mock.patch.object(symbol_holen, "webseiten_symbol", return_value=None):
            for k in STANDARD["kacheln"]:
                symbol_holen.roh_icon_holen(k, self.ordner)
        return aufrufe

    def test_symbole_aus_dem_system(self):
        aufrufe = self._holen(True)
        # Dateien werden mit ihrem Pfad gelesen, nicht über shell:AppsFolder
        self.assertEqual(sorted(aufrufe),
                         sorted(k["ziel"] for k in STANDARD["kacheln"] if k["art"] == "datei"))
        for k in STANDARD["kacheln"]:
            self.assertTrue((self.ordner / "icons" / (k["id"] + ".png")).is_file())
        satz = kachelsatz.satz_bauen(STANDARD, self.ordner)
        self.assertEqual([s[0] for s in satz], [k["id"] for k in STANDARD["kacheln"]])
        self.assertEqual(len({s[2] for s in satz}), 2)  # System-Symbol und Globus-Ersatz

    def test_ohne_symbole_globus_statt_absturz(self):
        self._holen(False)
        for k in STANDARD["kacheln"]:
            self.assertTrue((self.ordner / "icons" / (k["id"] + ".png")).is_file())
        self.assertEqual(len(kachelsatz.satz_bauen(STANDARD, self.ordner)), len(STANDARD["kacheln"]))


class AlteConfigTest(unittest.TestCase):
    def test_alte_config_wird_uebernommen(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg, geaendert = kd.config_uebernehmen(ALT, Path(tmp))
        self.assertTrue(geaendert)
        self.assertEqual((cfg["version"], cfg["sprache"]), (kd.CONFIG_VERSION, "de"))
        self.assertEqual(len(cfg["kacheln"]), 8)
        self.assertEqual(kd.satz_pruefen(cfg["kacheln"], "de"), [])
        arten = {k["id"]: k["art"] for k in cfg["kacheln"]}
        self.assertEqual(arten["spotify"], "adresse")
        self.assertEqual(arten["whatsapp"], "programm")
        self.assertEqual(arten["orca"], "programm")
        self.assertEqual(next(k for k in cfg["kacheln"] if k["id"] == "spotify")["ausweich"],
                         "https://open.spotify.com")
        for k in cfg["kacheln"]:
            self.assertNotIn("startmenue", k)
            self.assertEqual(k["icon"], "auto")  # keine alten Symbole vorhanden


if __name__ == "__main__":
    unittest.main()
