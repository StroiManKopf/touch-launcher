"""Rauchtest für pc/fenster.py: Fenster mit Schein-App und Temp-Ordner, ohne Netz und ohne mainloop."""
import copy
import gc
import json
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

import fenster  # noqa: E402
import symbol_holen  # noqa: E402
import texte  # noqa: E402


def start_config():
    return {
        "version": 2, "sprache": "de", "port": "auto",
        "discord": {"stumm": "ctrl+alt+shift+m", "taub": "ctrl+alt+shift+d"},
        "helligkeit": {"tag": 80, "nacht": 15, "nacht_von": "22:00",
                       "nacht_bis": "07:00", "aus_wenn_gesperrt": True},
        "kacheln": [{"id": "spotify", "name": "Spotify", "art": "adresse",
                     "ziel": "spotify:", "ausweich": "https://open.spotify.com",
                     "icon": "auto", "hintergrund_weg": False}],
    }


class SchienApp:
    def __init__(self, cfg):
        self.cfg = cfg
        self.kachel_status = ""
        self.sprache = cfg.get("sprache", "de")
        self.aufrufe = []

    def config_neu(self, cfg):
        self.aufrufe.append(cfg)


class FensterTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ordner = Path(self._tmp.name)
        (self.ordner / "icons").mkdir()
        Image.new("RGBA", (64, 64), (200, 30, 30, 255)).save(self.ordner / "icons" / "spotify.png")
        self.app = SchienApp(start_config())
        self.geholt = []

        def roh_stub(k, ordner):
            self.geholt.append((k["art"], k["ziel"], Path(ordner)))
            ziel = Path(ordner) / "icons" / (k["id"] + ".png")
            ziel.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGBA", (64, 64), (30, 30, 200, 255)).save(ziel)
            return ziel

        for p in (mock.patch.object(symbol_holen, "startmenue_apps",
                                    return_value=[("Beta", "beta!app"), ("Alpha", "alpha!app")]),
                  mock.patch.object(symbol_holen, "roh_icon_holen", side_effect=roh_stub)):
            p.start()
            self.addCleanup(p.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Tk nicht verfügbar")
        self.root.withdraw()
        self.f = fenster.KachelFenster(self.root, self.app, self.ordner)
        self.f.icon_verzoegerung_ms = 10
        self.addCleanup(self._aufraeumen)

    def _aufraeumen(self):
        if not self.f.geschlossen:
            self.f.schliessen()
        self.f = None
        gc.collect()
        self._tmp.cleanup()

    def warte(self, bedingung, sekunden=5):
        ende = time.time() + sekunden
        while time.time() < ende:
            self.root.update()
            self.f.verarbeiten()
            if bedingung():
                return
            time.sleep(0.01)
        self.fail("Zeitüberschreitung beim Warten")

    def neue_kachel(self, name, adresse="https://example.com"):
        self.f.hinzufuegen()
        self.f.v_name.set(name)
        self.f.cb_art.current(1)  # Adresse
        self.f.cb_art.event_generate("<<ComboboxSelected>>")
        self.f.v_adresse.set(adresse)

    # --- Aufbau
    def test_hauptelemente(self):
        f = self.f
        self.assertEqual(f.notebook.index("end"), 2)
        self.assertEqual(f.notebook.tab(0, "text"), "Kacheln")
        self.assertEqual(f.notebook.tab(1, "text"), "Allgemein")
        for knopf in (f.btn_hinzu, f.btn_loeschen, f.btn_hoch, f.btn_runter,
                      f.btn_speichern, f.btn_schliessen):
            self.assertTrue(knopf.winfo_exists())
        self.assertEqual(len(f.tree.get_children()), 1)
        self.assertEqual(f.v_stumm.get(), "ctrl+alt+shift+m")
        self.assertEqual(f.v_tag.get(), "80")

    def test_statuszeile_zeigt_app_status(self):
        self.app.kachel_status = "Kacheln gesendet."
        self.f.verarbeiten()
        self.assertEqual(self.f.v_status.get(), "Kacheln gesendet.")

    def test_apps_laden_im_hintergrund(self):
        self.warte(lambda: self.f.apps)
        self.assertEqual([a[0] for a in self.f.apps], ["Alpha", "Beta"])  # sortiert
        self.f.v_suche.set("bet")
        self.assertEqual(self.f.lb_apps.size(), 1)

    # --- Prüfung
    def test_leerer_name_wird_abgelehnt(self):
        self.f.hinzufuegen()
        self.assertFalse(self.f.speichern())
        self.assertIn(texte.t("de", "fehler_name_leer"), self.f.v_meldung.get())
        self.assertFalse((self.ordner / "config.json").exists())
        self.assertEqual(self.app.aufrufe, [])

    def test_hinzufuegen_gesperrt_bei_zwoelf(self):
        for i in range(11):
            self.f.hinzufuegen()
        self.assertEqual(len(self.f.eintraege), 12)
        self.assertIn("disabled", self.f.btn_hinzu.state())
        self.f.hinzufuegen()
        self.assertEqual(len(self.f.eintraege), 12)
        self.f.loeschen()
        self.assertNotIn("disabled", self.f.btn_hinzu.state())

    def test_allgemein_fehler(self):
        self.f.v_tag.set("150")
        self.assertFalse(self.f.speichern())
        self.assertIn(texte.t("de", "fehler_helligkeit"), self.f.v_meldung.get())
        self.f.v_tag.set("80")
        self.f.v_von.set("25:99")
        self.assertFalse(self.f.speichern())
        self.assertIn(texte.t("de", "fehler_zeit"), self.f.v_meldung.get())

    # --- Sprache
    def test_sprache_wechseln(self):
        f = self.f
        f.v_sprache.set("English")
        f.cb_sprache.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(f.sprache, "en")
        self.assertEqual(f.btn_speichern.cget("text"), "Save")
        self.assertEqual(f.notebook.tab(0, "text"), "Tiles")
        self.assertEqual(self.root.title(), texte.t("en", "fenster_titel"))
        f.hinzufuegen()
        self.assertFalse(f.speichern())
        self.assertIn(texte.t("en", "fehler_name_leer"), f.v_meldung.get())

    # --- Speichern
    def test_speichern_schreibt_config_und_ruft_app(self):
        vorher = copy.deepcopy(self.app.cfg)
        self.neue_kachel("Steam Spiele", "https://store.steampowered.com")
        self.warte(lambda: self.f.offen == 0 and self.geholt)
        self.f.v_nacht.set("20")
        self.assertTrue(self.f.speichern(), self.f.v_meldung.get())
        gespeichert = json.loads((self.ordner / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(len(gespeichert["kacheln"]), 2)
        neu = gespeichert["kacheln"][1]
        self.assertEqual(neu, {"id": "steam-spiele", "name": "Steam Spiele", "art": "adresse",
                               "ziel": "https://store.steampowered.com", "ausweich": "",
                               "icon": "auto", "hintergrund_weg": False})
        self.assertEqual(gespeichert["kacheln"][0], vorher["kacheln"][0])
        self.assertEqual(gespeichert["helligkeit"]["nacht"], 20)
        self.assertEqual(gespeichert["port"], "auto")
        self.assertEqual(len(self.app.aufrufe), 1)
        self.assertEqual(self.app.aufrufe[0], gespeichert)
        self.assertIsNot(self.app.aufrufe[0], self.app.cfg)
        self.assertEqual(self.app.cfg, vorher)  # app.cfg nicht angefasst
        self.assertTrue((self.ordner / "icons" / "steam-spiele.png").is_file())

    def test_datei_pfad_in_anfuehrungszeichen_wird_ohne_gespeichert(self):
        programm = self.ordner / "Mein Spiel" / "spiel.exe"
        programm.parent.mkdir()
        programm.write_bytes(b"")
        self.f.hinzufuegen()
        self.f.v_name.set("Spiel")
        self.f.cb_art.current(2)  # Datei
        self.f.cb_art.event_generate("<<ComboboxSelected>>")
        self.f.v_datei.set(f'"{programm}"')  # so liefert "Als Pfad kopieren" in Windows 11
        self.warte(lambda: self.f.offen == 0 and self.geholt)
        self.assertTrue(self.f.speichern(), self.f.v_meldung.get())
        gespeichert = json.loads((self.ordner / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(gespeichert["kacheln"][1]["ziel"], str(programm))
        self.assertEqual(self.geholt[-1][1], str(programm))  # Symbol aus der richtigen Datei geholt

    def test_unveraenderte_kachel_wird_nicht_neu_geholt(self):
        self.root.update()
        self.f.verarbeiten()
        self.assertTrue(self.f.speichern())
        self.assertEqual(self.geholt, [])
        self.assertEqual(Image.open(self.ordner / "icons" / "spotify.png").getpixel((5, 5)),
                         (200, 30, 30, 255))

    def test_icon_nur_bei_aenderung_von_art_oder_ziel(self):
        self.f.auswaehlen(0)
        self.f.v_adresse.set("https://open.spotify.com/x")
        self.warte(lambda: self.geholt)
        self.assertEqual(self.geholt[0][1], "https://open.spotify.com/x")
        self.f.v_name.set("Musik")  # nur der Name: kein weiterer Abruf
        self.root.update()
        time.sleep(0.05)
        self.root.update()
        self.f.verarbeiten()
        self.assertEqual(len(self.geholt), 1)

    def test_abrufe_gehen_in_temp_ordner_nicht_in_icons(self):
        self.neue_kachel("Neu")
        self.warte(lambda: self.f.offen == 0 and self.geholt)
        self.assertNotEqual(self.geholt[0][2], self.ordner)
        self.assertFalse((self.ordner / "icons" / "neu.png").exists())
        self.assertEqual([p.name for p in (self.ordner / "icons").iterdir()], ["spotify.png"])

    def test_schliessen_ohne_speichern_aendert_nichts(self):
        self.neue_kachel("Neu")
        self.warte(lambda: self.f.offen == 0 and self.geholt)
        temp = self.f.temp
        self.assertTrue(temp.is_dir())
        self.f.schliessen()
        self.assertFalse(temp.exists())
        self.assertFalse((self.ordner / "config.json").exists())
        self.assertEqual([p.name for p in (self.ordner / "icons").iterdir()], ["spotify.png"])
        self.assertEqual(self.app.aufrufe, [])

    def test_speichern_wartet_auf_laufenden_abruf(self):
        self.neue_kachel("Neu")
        self.assertFalse(self.f.speichern())  # Abruf noch nicht fertig
        self.assertIn(texte.t("de", "meldung_icons_warten"), self.f.v_meldung.get())
        self.warte(lambda: self.app.aufrufe)  # danach wird automatisch gespeichert
        self.assertTrue((self.ordner / "icons" / "neu.png").is_file())

    def test_eigenes_bild_wird_auf_256_verkleinert(self):
        bild = self.ordner / "gross.png"
        Image.new("RGBA", (1000, 500), (0, 200, 0, 255)).save(bild)
        self.neue_kachel("Foto")
        self.f.bild_setzen(bild)
        self.assertEqual(self.f.v_icon.get(), "bild")
        self.assertTrue(self.f.speichern(), self.f.v_meldung.get())
        roh = Image.open(self.ordner / "icons" / "foto.png")
        self.assertEqual(roh.size, (256, 128))
        gespeichert = json.loads((self.ordner / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(gespeichert["kacheln"][1]["icon"], "bild")

    def test_kleines_eigenes_bild_bleibt_klein(self):
        bild = self.ordner / "klein.png"
        Image.new("RGBA", (1, 1), (0, 200, 0, 255)).save(bild)
        self.neue_kachel("Punkt")
        self.f.bild_setzen(bild)
        self.assertTrue(self.f.speichern())
        self.assertEqual(Image.open(self.ordner / "icons" / "punkt.png").size, (1, 1))

    def test_bild_ohne_auswahl_wird_abgelehnt(self):
        self.neue_kachel("Foto")
        self.f.v_icon.set("bild")
        self.f._feld_geaendert()  # wie der Klick auf den Auswahlknopf
        self.assertFalse(self.f.speichern())
        self.assertIn(texte.t("de", "fehler_bild_waehlen"), self.f.v_meldung.get())

    def test_unlesbares_bild(self):
        kaputt = self.ordner / "kaputt.png"
        kaputt.write_bytes(b"kein bild")
        self.neue_kachel("Foto")
        self.f.bild_setzen(kaputt)
        self.assertIn(texte.t("de", "fehler_bild_lesen"), self.f.v_meldung.get())
        self.assertEqual(self.f.v_icon.get(), "auto")

    def test_loeschen_entfernt_icon_erst_beim_speichern(self):
        self.f.auswaehlen(0)
        self.f.loeschen()
        self.assertTrue((self.ordner / "icons" / "spotify.png").exists())
        self.neue_kachel("Neu")
        self.warte(lambda: self.f.offen == 0 and self.geholt)
        self.assertTrue(self.f.speichern())
        self.assertFalse((self.ordner / "icons" / "spotify.png").exists())

    def test_zurueck_auf_automatisch_nach_speichern(self):
        bild = self.ordner / "eigen.png"
        Image.new("RGBA", (20, 20), (0, 200, 0, 255)).save(bild)
        self.f.auswaehlen(0)
        self.f.bild_setzen(bild)
        self.assertTrue(self.f.speichern())
        self.assertEqual(self.geholt, [])
        self.f.v_icon.set("auto")
        self.f._feld_geaendert()
        self.warte(lambda: self.f.offen == 0 and self.geholt)
        self.assertTrue(self.f.speichern(), self.f.v_meldung.get())
        self.assertEqual(Image.open(self.ordner / "icons" / "spotify.png").getpixel((5, 5)),
                         (30, 30, 200, 255))

    def test_zurueck_auf_automatisch_nach_neuoeffnen(self):
        cfg = start_config()
        cfg["kacheln"][0]["icon"] = "bild"
        self.f.schliessen()
        self.app = SchienApp(cfg)
        self.root = tk.Tk()
        self.root.withdraw()
        self.f = fenster.KachelFenster(self.root, self.app, self.ordner)
        self.f.icon_verzoegerung_ms = 10
        self.f.auswaehlen(0)
        self.f.v_icon.set("auto")
        self.f._feld_geaendert()
        self.warte(lambda: self.f.offen == 0 and self.geholt)
        self.assertEqual(len(self.geholt), 1)

    def test_schliessen_waehrend_speichern_wartet(self):
        self.neue_kachel("Neu")
        self.assertFalse(self.f.speichern())
        self.f._schliessen_gewuenscht()
        self.assertFalse(self.f.geschlossen)  # bleibt offen, solange gewartet wird
        self.warte(lambda: self.f.geschlossen)
        self.assertTrue((self.ordner / "icons" / "neu.png").is_file())
        self.assertEqual(len(self.app.aufrufe), 1)

    def test_schliessen_wartet_nicht_ewig_bei_fehlgeschlagenem_abruf(self):
        symbol_holen.roh_icon_holen.side_effect = RuntimeError("kein Netz")
        self.neue_kachel("Neu")
        self.assertFalse(self.f.speichern())
        self.f._schliessen_gewuenscht()
        self.warte(lambda: self.f.geschlossen)
        self.assertEqual(len(self.app.aufrufe), 1)

    # --- Tastenkürzel
    def test_kuerzel_deutsch_wird_normalisiert_gespeichert(self):
        self.f.v_stumm.set("Strg+Alt+M")
        self.f.v_taub.set("strg+umschalt+d")
        self.assertTrue(self.f.speichern())
        cfg = json.loads((self.ordner / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["discord"], {"stumm": "ctrl+alt+m", "taub": "ctrl+shift+d"})
        self.assertEqual(self.f.v_stumm.get(), "ctrl+alt+m")
        self.assertFalse(self.f.hat_aenderungen())

    def test_kuerzel_ungueltig_nennt_das_feld(self):
        self.f.v_taub.set("ctrl+blabla")
        self.assertFalse(self.f.speichern())
        meldung = self.f.v_meldung.get()
        self.assertIn("Ton aus (taub)", meldung)
        self.assertNotIn("Mikrofon stumm", meldung)
        self.assertFalse((self.ordner / "config.json").exists())
        self.f.v_taub.set("ctrl+alt+shift+d")
        self.f.v_stumm.set("a|b")
        self.f.sprache_setzen("en")
        self.assertFalse(self.f.speichern())
        self.assertIn("Mute microphone", self.f.v_meldung.get())

    # --- Schließen mit ungespeicherten Änderungen
    def frage_festlegen(self, antwort):
        aufrufe = []

        def frage():
            aufrufe.append(1)
            return antwort
        self.f._frage_speichern = frage
        return aufrufe

    def test_ohne_aenderung_schliesst_ohne_frage(self):
        aufrufe = self.frage_festlegen(None)
        self.assertFalse(self.f.hat_aenderungen())
        self.f._schliessen_gewuenscht()
        self.assertTrue(self.f.geschlossen)
        self.assertEqual(aufrufe, [])

    def test_aenderung_wird_erkannt(self):
        self.f.v_tag.set("70")
        self.assertTrue(self.f.hat_aenderungen())
        self.f.v_tag.set("80")
        self.assertFalse(self.f.hat_aenderungen())
        self.f.v_name.set("Spotify 2")
        self.f._feld_geaendert()
        self.assertTrue(self.f.hat_aenderungen())
        self.f.v_name.set("Spotify")
        self.f._feld_geaendert()
        self.assertFalse(self.f.hat_aenderungen())
        self.f.hinzufuegen()
        self.assertTrue(self.f.hat_aenderungen())
        self.f.loeschen()
        self.assertFalse(self.f.hat_aenderungen())

    def test_schliessen_abbrechen_bleibt_offen(self):
        aufrufe = self.frage_festlegen(None)
        self.f.v_tag.set("70")
        self.f._schliessen_gewuenscht()
        self.assertFalse(self.f.geschlossen)
        self.assertEqual(aufrufe, [1])
        self.assertEqual(self.app.aufrufe, [])

    def test_schliessen_nein_verwirft(self):
        self.frage_festlegen(False)
        self.f.v_tag.set("70")
        self.f._schliessen_gewuenscht()
        self.assertTrue(self.f.geschlossen)
        self.assertFalse((self.ordner / "config.json").exists())
        self.assertEqual(self.app.aufrufe, [])

    def test_schliessen_ja_speichert_und_schliesst(self):
        self.frage_festlegen(True)
        self.f.v_tag.set("70")
        self.f._schliessen_gewuenscht()
        self.assertTrue(self.f.geschlossen)
        cfg = json.loads((self.ordner / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["helligkeit"]["tag"], 70)
        self.assertEqual(len(self.app.aufrufe), 1)

    def test_schliessen_ja_bei_fehler_bleibt_offen(self):
        self.frage_festlegen(True)
        self.f.v_tag.set("150")
        self.f._schliessen_gewuenscht()
        self.assertFalse(self.f.geschlossen)
        self.assertIn(texte.t("de", "fehler_helligkeit"), self.f.v_meldung.get())

    def test_schliessen_ja_wartet_auf_symbole(self):
        self.frage_festlegen(True)
        self.neue_kachel("Neu")
        self.f._schliessen_gewuenscht()
        self.assertFalse(self.f.geschlossen)  # speichert und schließt, sobald die Symbole da sind
        self.warte(lambda: self.f.geschlossen)
        self.assertTrue((self.ordner / "icons" / "neu.png").is_file())

    def test_frage_nutzt_messagebox(self):
        with mock.patch.object(fenster.messagebox, "askyesnocancel", return_value=False) as m:
            self.assertIs(self.f._frage_speichern(), False)
        titel, text = m.call_args.args
        self.assertEqual((titel, text), (texte.t("de", "frage_titel"), texte.t("de", "frage_ungespeichert")))

    def test_reihenfolge(self):
        self.neue_kachel("Zweite")
        self.f.hoch()
        self.assertEqual([e.k["name"] for e in self.f.eintraege], ["Zweite", "Spotify"])
        self.f.runter()
        self.assertEqual([e.k["name"] for e in self.f.eintraege], ["Spotify", "Zweite"])

    def test_gleiche_namen_bekommen_eigene_kennungen(self):
        self.neue_kachel("Steam")
        self.neue_kachel("Steam")
        self.warte(lambda: self.f.offen == 0 and len(self.geholt) == 2)
        self.assertTrue(self.f.speichern(), self.f.v_meldung.get())
        ids = [k["id"] for k in self.app.aufrufe[0]["kacheln"]]
        self.assertEqual(ids, ["spotify", "steam", "steam-2"])

    def test_programm_auswahl_setzt_ziel_und_name(self):
        self.warte(lambda: self.f.apps)
        self.f.hinzufuegen()
        self.f.lb_apps.selection_set(0)
        self.f._programm_gewaehlt()  # wie die Auswahl in der Liste
        self.assertEqual(self.f.aktuell.k["ziel"], "alpha!app")
        self.assertEqual(self.f.v_name.get(), "Alpha")


class OeffnenTest(unittest.TestCase):
    def test_ein_fenster_nach_vorne_und_neu_oeffnen(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(symbol_holen, "startmenue_apps", return_value=[]):
            app = SchienApp(start_config())
            try:
                probe = tk.Tk()
                probe.destroy()
            except tk.TclError:
                self.skipTest("Tk nicht verfügbar")
            fenster.oeffnen(app, Path(tmp))
            erstes = self._warte_auf_fenster(None)
            fenster.oeffnen(app, Path(tmp))  # zweiter Aufruf: dasselbe Fenster
            self.assertTrue(self._warte(lambda: fenster._anfragen.empty()))
            self.assertIs(fenster._fenster_aktuell, erstes)
            fenster._anfragen.put("zu")
            self.assertTrue(self._warte(lambda: fenster._thread is None))
            fenster.oeffnen(app, Path(tmp))  # nach dem Schließen: ein neues
            zweites = self._warte_auf_fenster(erstes)
            self.assertIsNot(zweites, erstes)
            fenster._anfragen.put("zu")
            self.assertTrue(self._warte(lambda: fenster._thread is None))

    def _warte(self, bedingung, sekunden=5):
        ende = time.time() + sekunden
        while time.time() < ende:
            if bedingung():
                return True
            time.sleep(0.02)
        return False

    def _warte_auf_fenster(self, anders_als):
        self.assertTrue(self._warte(lambda: fenster._fenster_aktuell not in (None, anders_als)))
        return fenster._fenster_aktuell


if __name__ == "__main__":
    unittest.main()
