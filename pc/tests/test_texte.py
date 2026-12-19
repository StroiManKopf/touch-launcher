"""Tests für pc/texte.py (Texte, Display-Text, Kürzel-Anzeige)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import texte  # noqa: E402


class TexteTest(unittest.TestCase):
    def test_display_text(self):
        self.assertEqual(texte.display_text("Spotify™", 24), "SpotifyTM")
        self.assertEqual(texte.display_text("Über 🎮", 24), "Über")
        self.assertEqual(texte.display_text("日本", 24), "")
        self.assertEqual(texte.display_text("a|b", 24), "a/b")
        self.assertEqual(len(texte.display_text("x" * 40, 24)), 24)
        self.assertEqual(texte.display_text("a   b \t c", 24), "a b c")
        for text in ("Spotify™", "Über 🎮", "Ça va – ok", "Ⅻ ﬁ ①"):
            self.assertTrue(all(ord(z) <= 0xFF for z in texte.display_text(text, 24)))

    def test_display_text_kuerzen_ohne_rand(self):
        self.assertEqual(texte.display_text("ab cd", 3), "ab")

    def test_display_text_keine_steuerzeichen(self):
        self.assertEqual(texte.display_text("a\x00b\x80c\x7f", 24), "abc")

    def test_kuerzel(self):
        self.assertEqual(texte.kuerzel_anzeige("ctrl+alt+shift+m", "de"),
                         "Strg+Alt+Umschalt+M")
        self.assertEqual(texte.kuerzel_anzeige("ctrl+alt+shift+m", "en"),
                         "Ctrl+Alt+Shift+M")
        self.assertEqual(texte.kuerzel_anzeige("win+d", "de"), "Win+D")

    def test_kuerzel_normalisieren(self):
        n = texte.kuerzel_normalisieren
        self.assertEqual(n("ctrl+alt+shift+m"), "ctrl+alt+shift+m")
        self.assertEqual(n("strg+alt+m"), "ctrl+alt+m")
        self.assertEqual(n(" Strg + Alt + Umschalt + M "), "ctrl+alt+shift+m")
        self.assertEqual(n("Windows+D"), "win+d")
        self.assertEqual(n("ctrl+f1"), "ctrl+f1")
        self.assertEqual(n("shift+F24"), "shift+f24")
        self.assertEqual(n("ctrl+5"), "ctrl+5")
        self.assertEqual(n("playpause"), "playpause")

    def test_kuerzel_normalisieren_lehnt_ab(self):
        n = texte.kuerzel_normalisieren
        for schlecht in ("", "   ", "+", "ctrl+", "+m", "ctrl++m", "ctrl+alt+", "ctrl+x|y",
                         "ctrl|alt+m", "ctrl+foo", "ctrl+f0", "ctrl+f25", "ctrl+ä", "ctrl+mm", None):
            self.assertIsNone(n(schlecht), schlecht)

    def test_kuerzel_anzeige_mit_deutschen_namen(self):
        self.assertEqual(texte.kuerzel_anzeige("strg+alt+umschalt+m", "de"), "Strg+Alt+Umschalt+M")
        self.assertEqual(texte.kuerzel_anzeige("strg+alt+m", "en"), "Ctrl+Alt+M")

    def test_neue_texte_in_beiden_sprachen(self):
        for schluessel in ("nicht_verbunden", "uebertraegt", "status_suche", "status_getrennt",
                           "status_verbunden", "ohne_titel", "err_unbekannt", "fehler_adresse",
                           "fehler_kuerzel_ungueltig", "frage_titel", "frage_ungespeichert"):
            for sprache in ("de", "en"):
                self.assertTrue(texte.TEXTE[sprache][schluessel], (sprache, schluessel))
        self.assertIn("nächsten Verbinden", texte.t("de", "nicht_verbunden"))
        self.assertIn("next connection", texte.t("en", "nicht_verbunden"))
        self.assertIn("https://www.youtube.com", texte.t("de", "fehler_adresse"))
        self.assertIn("https://www.youtube.com", texte.t("en", "fehler_adresse"))
        self.assertIn("COM3", texte.t("en", "status_verbunden", port="COM3"))
        self.assertIn("x", texte.t("de", "err_unbekannt", name="x"))

    def test_texte_vollstaendig(self):
        self.assertEqual(set(texte.TEXTE["de"]), set(texte.TEXTE["en"]))

    def test_t(self):
        self.assertEqual(texte.t("de", "starte", name="Steam"), "Starte Steam")
        self.assertEqual(texte.t("en", "starte", name="Steam"), "Starting Steam")
        self.assertEqual(texte.t("fr", "kacheln_neu"), "Kacheln aktualisiert")

    def test_t_pflichtschluessel(self):
        for schluessel in ("fehler_name_leer", "fehler_name_lang",
                           "fehler_name_display", "fehler_ziel_leer",
                           "fehler_adresse", "fehler_zu_viele", "display_zu_alt",
                           "nicht_verbunden", "gesendet", "starte", "kacheln_neu",
                           "nicht_gefunden", "menue_kacheln", "menue_protokoll",
                           "menue_beenden"):
            self.assertIn(schluessel, texte.TEXTE["de"])


if __name__ == "__main__":
    unittest.main()
