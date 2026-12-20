"""Tests für pc/kachelsatz.py (Entscheidungslogik ohne Windows-Zustand)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

import kachelsatz  # noqa: E402


def kachel(**felder):
    k = {"id": "a", "name": "A", "art": "programm", "ziel": "App!X", "ausweich": "",
         "icon": "auto", "hintergrund_weg": False}
    k.update(felder)
    return k


class VersionTest(unittest.TestCase):
    def test_version(self):
        self.assertEqual(kachelsatz.display_version(b"xx HELLO touch-launcher 1\n"), 1)
        self.assertEqual(kachelsatz.display_version(b"xx HELLO touch-launcher 2\n"), 2)
        self.assertIsNone(kachelsatz.display_version(b"Hallo"))

    def test_version_str_und_ohne_nummer(self):
        self.assertEqual(kachelsatz.display_version("HELLO touch-launcher 2"), 2)
        self.assertEqual(kachelsatz.display_version(b"HELLO touch-launcher\n"), 1)


class SatzBauenTest(unittest.TestCase):
    def test_satz_bauen(self):
        with tempfile.TemporaryDirectory() as tmp:
            ordner = Path(tmp)
            (ordner / "icons").mkdir()
            Image.new("RGBA", (64, 64), (200, 30, 30, 255)).save(ordner / "icons" / "eins.png")
            cfg = {"kacheln": [kachel(id="eins", name="Steam\u2122 \u00dc"),
                               kachel(id="zwei", name="Zwei")]}
            satz = kachelsatz.satz_bauen(cfg, ordner)
        self.assertEqual(len(satz), 2)
        self.assertEqual([s[0] for s in satz], ["eins", "zwei"])
        self.assertEqual(satz[0][1], "SteamTM \u00dc")
        for _, _, icon in satz:
            self.assertEqual(len(icon), 10092)


class HinweisTest(unittest.TestCase):
    def test_nicht_verbunden(self):
        self.assertEqual(kachelsatz.hinweis_schluessel(None, False), "nicht_verbunden")
        self.assertEqual(kachelsatz.hinweis_schluessel(None, True), "nicht_verbunden")
        self.assertEqual(kachelsatz.hinweis_schluessel(2, False), "nicht_verbunden")
        self.assertEqual(kachelsatz.hinweis_schluessel(1, False), "nicht_verbunden")

    def test_zu_alt_nur_bei_bekannter_version(self):
        self.assertEqual(kachelsatz.hinweis_schluessel(1, True), "display_zu_alt")

    def test_geht(self):
        self.assertIsNone(kachelsatz.hinweis_schluessel(2, True))
        self.assertIsNone(kachelsatz.hinweis_schluessel(3, True))


class SatzAbgleichTest(unittest.TestCase):
    def test_gleich_nicht_noetig(self):
        self.assertFalse(kachelsatz.satz_neu_noetig("0a1b2c3d", 0x0A1B2C3D))
        self.assertFalse(kachelsatz.satz_neu_noetig(" 0A1B2C3D ", 0x0A1B2C3D))

    def test_abweichung(self):
        self.assertTrue(kachelsatz.satz_neu_noetig("0a1b2c3d", 1))

    def test_none_zaehlt_als_anders(self):
        self.assertTrue(kachelsatz.satz_neu_noetig("NONE", 0))
        self.assertTrue(kachelsatz.satz_neu_noetig("none", 5))

    def test_unlesbar_zaehlt_als_anders(self):
        self.assertTrue(kachelsatz.satz_neu_noetig("", 0))
        self.assertTrue(kachelsatz.satz_neu_noetig("zzz", 0))


class StartAktionTest(unittest.TestCase):
    def aktion(self, k, schemas=(), dateien=()):
        return kachelsatz.start_aktion(k, lambda s: s in schemas, lambda p: p in dateien)

    def test_programm(self):
        self.assertEqual(self.aktion(kachel(art="programm", ziel="Chrome")),
                         ("explorer", "shell:AppsFolder\\Chrome"))

    def test_adresse_registriert(self):
        k = kachel(art="adresse", ziel="spotify:", ausweich="https://open.spotify.com")
        self.assertEqual(self.aktion(k, schemas=("spotify",)), ("startfile", "spotify:"))

    def test_adresse_nicht_registriert_mit_ausweich(self):
        k = kachel(art="adresse", ziel="spotify:", ausweich="https://open.spotify.com")
        self.assertEqual(self.aktion(k), ("startfile", "https://open.spotify.com"))

    def test_adresse_nicht_registriert_ohne_ausweich(self):
        k = kachel(art="adresse", ziel="spotify:", ausweich="")
        self.assertEqual(self.aktion(k), ("startfile", "spotify:"))

    def test_adresse_ohne_schluessel_ausweich(self):
        k = kachel(art="adresse", ziel="spotify:")
        del k["ausweich"]
        self.assertEqual(self.aktion(k), ("startfile", "spotify:"))

    def test_datei_vorhanden(self):
        self.assertEqual(self.aktion(kachel(art="datei", ziel="C:\\a.txt"), dateien=("C:\\a.txt",)),
                         ("startfile", "C:\\a.txt"))

    def test_datei_fehlt(self):
        self.assertEqual(self.aktion(kachel(art="datei", ziel="C:\\a.txt")),
                         ("fehlt", "C:\\a.txt"))

    def test_datei_in_anfuehrungszeichen_wird_gefunden(self):
        # schon gespeicherte Kacheln aus "Als Pfad kopieren" sollen auch funktionieren
        k = kachel(art="datei", ziel='"C:\\Mein Spiel\\a.exe"')
        self.assertEqual(self.aktion(k, dateien=("C:\\Mein Spiel\\a.exe",)),
                         ("startfile", "C:\\Mein Spiel\\a.exe"))

    def test_unbekannte_art(self):
        self.assertIsNone(self.aktion(kachel(art="quatsch")))


if __name__ == "__main__":
    unittest.main()
