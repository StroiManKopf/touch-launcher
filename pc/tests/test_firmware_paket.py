"""Tests fuer werkzeuge/firmware_paket.py und werkzeuge/firmware_bauen.py (ohne Build, ohne Hardware)."""
import sys
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WURZEL / "werkzeuge"))

import firmware_bauen  # noqa: E402
import firmware_paket  # noqa: E402

ABBILD = WURZEL / "firmware" / "fertig" / "touch-launcher.bin"


class BenutzerpfadTest(unittest.TestCase):
    def test_sauberes_abbild(self):
        self.assertEqual(firmware_paket.benutzerpfad_spuren(b"\x00assert /arduino15/core.c\xff", "alice"), [])

    def test_windows_pfad(self):
        daten = b"\x01C:\\Users\\bob\\AppData\\x.c\x00"
        self.assertEqual(firmware_paket.benutzerpfad_spuren(daten, "alice"), ["\\Users\\"])

    def test_gross_klein_beim_windows_pfad(self):
        self.assertEqual(firmware_paket.benutzerpfad_spuren(b"c:\\USERS\\bob", "alice"), ["\\Users\\"])

    def test_unix_pfad(self):
        self.assertEqual(firmware_paket.benutzerpfad_spuren(b"/Users/bob/x.c", "alice"), ["/Users/"])

    def test_benutzername_ohne_gross_klein(self):
        self.assertEqual(firmware_paket.benutzerpfad_spuren(b"..ALICEhome..", "alice"), ["<Benutzername>"])

    def test_zu_kurzer_name_wird_nicht_gesucht(self):
        self.assertEqual(firmware_paket.benutzerpfad_spuren(b"ab", "ab"), [])

    def test_name_aus_umgebung(self):
        import os
        alt = os.environ.get("USERNAME")
        os.environ["USERNAME"] = "Zorbulon"
        try:
            self.assertEqual(firmware_paket.benutzerpfad_spuren(b"xzorbulonx"), ["<Benutzername>"])
        finally:
            if alt is None:
                del os.environ["USERNAME"]
            else:
                os.environ["USERNAME"] = alt


class FertigeDateiTest(unittest.TestCase):
    def setUp(self):
        self.abbild = ABBILD.read_bytes()

    def test_endet_vor_ffat(self):
        self.assertLess(len(self.abbild), 0x610000)

    def test_ohne_benutzerpfade(self):
        self.assertEqual(firmware_paket.benutzerpfad_spuren(self.abbild), [])
        self.assertNotIn(b"AppData", self.abbild)


class VersionTest(unittest.TestCase):
    def test_text_ohne_commit_mit_datum_summe_groesse(self):
        import hashlib
        text = firmware_paket.version_text(b"abc", "2026-12-19")
        self.assertEqual(text, "Version: 2026-12-19\nSHA-256: " + hashlib.sha256(b"abc").hexdigest()
                         + "\nGroesse: 3 Byte\n")
        self.assertNotIn("Commit", text)

    def test_datum_aus_neuer_und_alter_datei(self):
        self.assertEqual(firmware_paket.datum_aus_version("Version: 2026-12-19\nSHA-256: x\n"), "2026-12-19")
        self.assertEqual(firmware_paket.datum_aus_version("Commit: 65b5a00\nDatum: 2026-12-18\n"), "2026-12-18")
        self.assertIsNone(firmware_paket.datum_aus_version("nichts\n"))

    def test_git_kennung_gibt_es_nicht_mehr(self):
        self.assertFalse(hasattr(firmware_paket, "git_kurz"))

    def test_eingecheckte_version_passt_zur_abbilddatei(self):
        import hashlib
        text = (WURZEL / "firmware" / "fertig" / "VERSION.txt").read_text(encoding="ascii")
        abbild = ABBILD.read_bytes()
        self.assertEqual(text, firmware_paket.version_text(abbild, firmware_paket.datum_aus_version(text)))
        self.assertTrue(text.startswith("Version: "))
        self.assertNotIn("Commit", text)
        self.assertIn(hashlib.sha256(abbild).hexdigest(), text)


class BauFlagsTest(unittest.TestCase):
    UMGEBUNG = {"USERPROFILE": "C:\\Users\\bob", "LOCALAPPDATA": "C:\\Users\\bob\\AppData\\Local"}

    def test_karten_fuer_benutzer_und_arduino15(self):
        flags = firmware_bauen.prefix_flags(self.UMGEBUNG)
        self.assertIn("-ffile-prefix-map=C:\\Users\\bob=/benutzer", flags)
        self.assertIn("-ffile-prefix-map=C:/Users/bob=/benutzer", flags)
        self.assertIn("-ffile-prefix-map=C:\\Users\\bob\\AppData\\Local\\Arduino15=/arduino15", flags)

    def test_genaueres_kommt_zuletzt(self):
        flags = firmware_bauen.prefix_flags(self.UMGEBUNG)
        self.assertLess(max(i for i, f in enumerate(flags) if f.endswith("=/benutzer")),
                        min(i for i, f in enumerate(flags) if f.endswith("=/arduino15")))

    def test_befehl_setzt_c_cpp_und_asm(self):
        kommando = firmware_bauen.befehl("arduino-cli", ["-ffile-prefix-map=A=B"])
        for name in ("compiler.c.extra_flags", "compiler.cpp.extra_flags", "compiler.S.extra_flags"):
            self.assertIn(f"{name}=-ffile-prefix-map=A=B", kommando)
        self.assertIn("--clean", kommando)

    def test_arduino_cli_angegebene_datei_hat_vorrang(self):
        import tempfile
        with tempfile.TemporaryDirectory() as ordner:
            datei = Path(ordner) / "arduino-cli.exe"
            datei.write_bytes(b"")
            gefunden = firmware_bauen.arduino_cli_finden(datei, suche=lambda n: "X:/woanders/arduino-cli.exe")
            self.assertEqual(gefunden, datei)

    def test_arduino_cli_fehlt_dann_path(self):
        gefunden = firmware_bauen.arduino_cli_finden(Path("C:/gibt/es/nicht/arduino-cli.exe"),
                                                     suche=lambda n: "X:/woanders/arduino-cli.exe")
        self.assertEqual(gefunden, Path("X:/woanders/arduino-cli.exe"))

    def test_arduino_cli_nirgends_bleibt_der_angegebene_pfad(self):
        fehlt = Path("C:/gibt/es/nicht/arduino-cli.exe")
        self.assertEqual(firmware_bauen.arduino_cli_finden(fehlt, suche=lambda n: None), fehlt)

    def test_quelltext_ohne_benutzerpfad(self):
        text = (WURZEL / "werkzeuge" / "firmware_bauen.py").read_text(encoding="utf-8")
        self.assertNotIn("C:\\Users", text)


if __name__ == "__main__":
    unittest.main()
