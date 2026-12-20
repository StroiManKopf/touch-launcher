"""Tests für pc/symbol_holen.py (Roh-Icons beschaffen). Nur der .invalid-Test berührt das Netz."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

import symbol_holen  # noqa: E402


class SymbolHolenTest(unittest.TestCase):
    def test_apps_json(self):
        text = json.dumps([{"Name": "zeta", "AppID": "Z!App"}, {"Name": "Alpha", "AppID": "A!App"}])
        self.assertEqual(symbol_holen.apps_aus_json(text), [("Alpha", "A!App"), ("zeta", "Z!App")])
        self.assertEqual(
            symbol_holen.apps_aus_json(json.dumps({"Name": "Eins", "AppID": "E!App"})),
            [("Eins", "E!App")])
        self.assertEqual(symbol_holen.apps_aus_json(""), [])

    def test_symbol_links(self):
        html = (
            '<html><head>'
            '<link rel="icon" href="/a.png" sizes="32x32">'
            '<link rel="apple-touch-icon" href="https://cdn.fremd.com/b.png">'
            '<link rel="shortcut icon" href="c.ico">'
            '<link rel="icon" href="/vektor.svg">'
            '</head></html>')
        self.assertEqual(
            symbol_holen.symbol_links(html, "https://www.beispiel.de/x/"),
            ["https://www.beispiel.de/a.png", "https://www.beispiel.de/x/c.ico",
             "https://www.beispiel.de/favicon.ico"])

    def test_symbol_links_apple_gleicher_host_vorne(self):
        html = ('<link rel="icon" href="/a.png">'
                '<link rel="apple-touch-icon" href="https://beispiel.de/b.png">')
        links = symbol_holen.symbol_links(html, "https://www.beispiel.de/")
        self.assertEqual(links[0], "https://beispiel.de/b.png")

    def test_roh_icon_offline(self):
        with tempfile.TemporaryDirectory() as t:
            k = {"id": "weg", "art": "adresse", "ziel": "https://gibtsnicht.invalid", "icon": "auto"}
            start = time.time()
            pfad = symbol_holen.roh_icon_holen(k, Path(t))
            self.assertLess(time.time() - start, 10)
            self.assertEqual(pfad, Path(t) / "icons" / "weg.png")
            with Image.open(pfad) as bild:
                self.assertEqual(bild.size, (96, 96))

    def test_roh_icon_bild_bleibt(self):
        with tempfile.TemporaryDirectory() as t:
            icons = Path(t) / "icons"
            icons.mkdir()
            datei = icons / "eigen.png"
            Image.new("RGBA", (40, 40), (1, 2, 3, 255)).save(datei)
            vorher = datei.read_bytes()
            k = {"id": "eigen", "art": "adresse", "ziel": "https://gibtsnicht.invalid", "icon": "bild"}
            self.assertEqual(symbol_holen.roh_icon_holen(k, Path(t)), datei)
            self.assertEqual(datei.read_bytes(), vorher)


class DateiPfadTest(unittest.TestCase):
    def test_pfad_in_anfuehrungszeichen_bekommt_sein_symbol(self):
        # Kacheln, die vor der Korrektur mit Anführungszeichen gespeichert wurden
        with tempfile.TemporaryDirectory() as ordner, \
                mock.patch.object(symbol_holen, "shell_symbol", return_value=False) as shell:
            (Path(ordner) / "icons").mkdir()
            symbol_holen._symbol_von_art({"id": "spiel", "art": "datei", "ziel": '"C:\\Spiele\\spiel.exe"'},
                                         Path(ordner))
        self.assertEqual(shell.call_args[0][0], "C:\\Spiele\\spiel.exe")


if __name__ == "__main__":
    unittest.main()
