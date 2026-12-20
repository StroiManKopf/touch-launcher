"""Tests für pc/kacheln_daten.py (Datenmodell, Übernahme der alten config.json, Prüfung)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import kacheln_daten as kd  # noqa: E402

ORCA = "{11111111-2222-3333-4444-555555555555}\\BeispielSlicer\\slicer.exe"


def alte_config(*kacheln):
    return {"port": "auto", "helligkeit": {"tag": 80}, "kacheln": list(kacheln)}


def gueltig(**aenderung):
    k = {"id": "steam", "name": "Steam", "art": "programm", "ziel": "Steam",
         "ausweich": "", "icon": "auto", "hintergrund_weg": False}
    k.update(aenderung)
    return k


class KennungTest(unittest.TestCase):
    def test_kennung(self):
        self.assertEqual(kd.neue_kennung("Steam", set()), "steam")
        self.assertEqual(kd.neue_kennung("Steam", {"steam"}), "steam-2")
        self.assertEqual(kd.neue_kennung("Steam", {"steam", "steam-2"}), "steam-3")
        self.assertEqual(kd.neue_kennung("Über Ölfeld", set()), "ueber-oelfeld")
        self.assertEqual(kd.neue_kennung("Straße", set()), "strasse")
        self.assertEqual(kd.neue_kennung("!!!", set()), "kachel")
        self.assertEqual(kd.neue_kennung("!!!", {"kachel"}), "kachel-2")
        self.assertEqual(kd.neue_kennung("Ü", set()), "ue")

    def test_kennung_laenge(self):
        k = kd.neue_kennung("a" * 40, set())
        self.assertLessEqual(len(k), kd.KENNUNG_MAX)
        k2 = kd.neue_kennung("a" * 40, {k})
        self.assertLessEqual(len(k2), kd.KENNUNG_MAX)
        self.assertNotEqual(k, k2)
        self.assertRegex(k2, r"^[a-z0-9-]+$")

    def test_kennung_ohne_randstriche(self):
        self.assertEqual(kd.neue_kennung("  -Hallo  Welt- ", set()), "hallo-welt")
        self.assertFalse(kd.neue_kennung("a" * 15 + " b", set()).endswith("-"))


class UebernahmeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ordner = Path(self._tmp.name)

    def uebernehmen(self, *kacheln):
        return kd.config_uebernehmen(alte_config(*kacheln), self.ordner)

    def test_uebernahme_spotify(self):
        cfg, geaendert = self.uebernehmen({
            "id": "spotify", "name": "Spotify", "startmenue": "spotify:",
            "ersatz": "https://open.spotify.com"})
        self.assertTrue(geaendert)
        k = cfg["kacheln"][0]
        self.assertEqual(list(k), ["id", "name", "art", "ziel", "ausweich", "icon", "hintergrund_weg"])
        self.assertEqual(k["art"], "adresse")
        self.assertEqual(k["ziel"], "spotify:")
        self.assertEqual(k["ausweich"], "https://open.spotify.com")

    def test_uebernahme_programm(self):
        cfg, _ = self.uebernehmen(
            {"id": "discord", "name": "Discord", "startmenue": "Beispiel.Chat.Discord"},
            {"id": "orca", "name": "Orca", "startmenue": ORCA})
        for k, ziel in zip(cfg["kacheln"], ("Beispiel.Chat.Discord", ORCA)):
            self.assertEqual(k["art"], "programm")
            self.assertEqual(k["ziel"], ziel)
            self.assertEqual(k["ausweich"], "")

    def test_uebernahme_andere_schluessel_bleiben(self):
        cfg, _ = self.uebernehmen({"id": "a", "name": "A", "startmenue": "A"})
        self.assertEqual(cfg["port"], "auto")
        self.assertEqual(cfg["helligkeit"], {"tag": 80})
        self.assertEqual(cfg["version"], 2)
        self.assertEqual(cfg["sprache"], "de")

    def test_uebernahme_sprache_bleibt(self):
        cfg = alte_config()
        cfg["sprache"] = "en"
        neu, _ = kd.config_uebernehmen(cfg, self.ordner)
        self.assertEqual(neu["sprache"], "en")

    def test_uebernahme_icons(self):
        (self.ordner / "icons" / "alt").mkdir(parents=True)
        (self.ordner / "icons" / "alt" / "discord.png").write_bytes(b"PNG-DISCORD")
        cfg, _ = self.uebernehmen(
            {"id": "discord", "name": "Discord", "startmenue": "x"},
            {"id": "chrome", "name": "Chrome", "startmenue": "Chrome"})
        mit, ohne = cfg["kacheln"]
        self.assertEqual((self.ordner / "icons" / "discord.png").read_bytes(), b"PNG-DISCORD")
        self.assertEqual(mit["icon"], "bild")
        self.assertTrue(mit["hintergrund_weg"])
        self.assertEqual(ohne["icon"], "auto")
        self.assertFalse(ohne["hintergrund_weg"])
        self.assertFalse((self.ordner / "icons" / "chrome.png").exists())

    def test_uebernahme_icons_ueberschreibt_nicht(self):
        (self.ordner / "icons" / "alt").mkdir(parents=True)
        (self.ordner / "icons" / "alt" / "discord.png").write_bytes(b"ALT")
        (self.ordner / "icons" / "discord.png").write_bytes(b"EIGENES")
        self.uebernehmen({"id": "discord", "name": "Discord", "startmenue": "x"})
        self.assertEqual((self.ordner / "icons" / "discord.png").read_bytes(), b"EIGENES")

    def test_uebernahme_zweimal(self):
        cfg, _ = self.uebernehmen({"id": "spotify", "name": "Spotify", "startmenue": "spotify:",
                                   "ersatz": "https://open.spotify.com"})
        cfg2, geaendert = kd.config_uebernehmen(cfg, self.ordner)
        self.assertFalse(geaendert)
        self.assertEqual(cfg2, cfg)

    def test_uebernahme_aendert_eingabe_nicht(self):
        alt = alte_config({"id": "a", "name": "A", "startmenue": "A"})
        kopie = json.loads(json.dumps(alt))
        kd.config_uebernehmen(alt, self.ordner)
        self.assertEqual(alt, kopie)

    def test_uebernahme_hintergrund_nur_pur(self):
        (self.ordner / "icons" / "alt").mkdir(parents=True)
        (self.ordner / "icons" / "alt" / "chrome.png").write_bytes(b"PNG-CHROME")
        cfg, _ = self.uebernehmen({"id": "chrome", "name": "Chrome", "startmenue": "Chrome"})
        k = cfg["kacheln"][0]
        self.assertEqual(k["icon"], "bild")
        self.assertFalse(k["hintergrund_weg"])
        self.assertEqual((self.ordner / "icons" / "chrome.png").read_bytes(), b"PNG-CHROME")


class PruefenTest(unittest.TestCase):
    def test_gueltig(self):
        self.assertEqual(kd.kachel_pruefen(gueltig(), "de"), [])
        self.assertEqual(kd.kachel_pruefen(gueltig(name="x" * 24), "de"), [])
        self.assertEqual(kd.kachel_pruefen(
            gueltig(art="adresse", ziel="https://youtube.com"), "de"), [])
        self.assertEqual(kd.kachel_pruefen(gueltig(art="datei", ziel="C:\\a.txt"), "en"), [])

    def test_fehler(self):
        faelle = {
            "leerer Name": gueltig(name="  "),
            "Name zu lang": gueltig(name="x" * 25),
            "Name leer auf dem Display": gueltig(name="日本"),
            "leeres Ziel": gueltig(ziel=" "),
            "Adresse ohne Schema": gueltig(art="adresse", ziel="youtube.com"),
        }
        for beschreibung, k in faelle.items():
            with self.subTest(beschreibung):
                self.assertTrue(kd.kachel_pruefen(k, "de"))

    def test_fehlertext_sprache(self):
        de = kd.kachel_pruefen(gueltig(name="x" * 25), "de")
        en = kd.kachel_pruefen(gueltig(name="x" * 25), "en")
        self.assertIn("24", de[0])
        self.assertIn("24", en[0])
        self.assertNotEqual(de, en)

    def test_satz(self):
        self.assertEqual(kd.satz_pruefen([gueltig(id=f"k{i}") for i in range(12)], "de"), [])
        fehler = kd.satz_pruefen([gueltig(id=f"k{i}") for i in range(13)], "de")
        self.assertTrue(any("12" in f for f in fehler))

    def test_satz_meldet_kachelfehler(self):
        self.assertTrue(kd.satz_pruefen([gueltig(), gueltig(id="b", ziel="")], "de"))


class ZielBereinigenTest(unittest.TestCase):
    def test_datei_pfad_ohne_anfuehrungszeichen(self):
        # Windows 11 "Als Pfad kopieren" setzt den Pfad in Anführungszeichen
        self.assertEqual(kd.ziel_bereinigen("datei", ' "C:\\Spiele\\Mein Spiel\\spiel.exe" '),
                         "C:\\Spiele\\Mein Spiel\\spiel.exe")

    def test_andere_arten_nur_leerzeichen(self):
        self.assertEqual(kd.ziel_bereinigen("adresse", " https://example.com "), "https://example.com")
        self.assertEqual(kd.ziel_bereinigen("programm", ' "App" '), '"App"')

    def test_einzelnes_anfuehrungszeichen_bleibt(self):
        self.assertEqual(kd.ziel_bereinigen("datei", '"C:\\x.exe'), '"C:\\x.exe')


class SpeichernTest(unittest.TestCase):
    def test_speichern(self):
        with tempfile.TemporaryDirectory() as tmp:
            datei = Path(tmp) / "config.json"
            datei.write_text("{}", encoding="utf-8")
            kd.config_speichern({"version": 2, "name": "Ü"}, datei)
            self.assertEqual(json.loads(datei.read_text(encoding="utf-8")), {"version": 2, "name": "Ü"})
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["config.json"])

    def test_speichern_fehler_laesst_alte_datei(self):
        with tempfile.TemporaryDirectory() as tmp:
            datei = Path(tmp) / "config.json"
            datei.write_text('{"alt": 1}', encoding="utf-8")
            with self.assertRaises(TypeError):
                kd.config_speichern({"x": object()}, datei)
            self.assertEqual(json.loads(datei.read_text(encoding="utf-8")), {"alt": 1})

    def test_speichern_schreibt_auf_die_platte_bevor_ersetzt_wird(self):
        # Ohne fsync kann nach einem Stromausfall eine leere config.json übrig bleiben.
        reihenfolge = []
        echt_fsync, echt_replace = os.fsync, os.replace

        def fsync(fd):
            reihenfolge.append("fsync")
            echt_fsync(fd)

        def replace(a, b):
            reihenfolge.append("replace")
            echt_replace(a, b)

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("os.fsync", side_effect=fsync), mock.patch("os.replace", side_effect=replace):
                kd.config_speichern({"version": 2}, Path(tmp) / "config.json")
        self.assertEqual(reihenfolge, ["fsync", "replace"])

    def test_adresse_ohne_https_nennt_beispiel(self):
        for sprache in ("de", "en"):
            fehler = kd.kachel_pruefen(gueltig(art="adresse", ziel="youtube.com"), sprache)
            self.assertEqual(len(fehler), 1)
            self.assertIn("https://www.youtube.com", fehler[0])

    def test_adresse_schema(self):
        self.assertEqual(kd.adresse_schema("spotify:"), "spotify")
        self.assertEqual(kd.adresse_schema("HTTPS://x.de"), "https")
        self.assertIsNone(kd.adresse_schema("C:\\Programme\\a.exe"))
        self.assertIsNone(kd.adresse_schema("Chrome"))
        self.assertIsNone(kd.adresse_schema("Beispiel.NachrichtenApp_0a1b2c3d4e5f6!App"))


if __name__ == "__main__":
    unittest.main()
