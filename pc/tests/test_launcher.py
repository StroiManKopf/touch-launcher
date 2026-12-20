"""Tests fuer pc/touch_launcher.pyw (ohne Display, ohne Port, ohne Tray-Symbol).

Braucht die Pakete der App (pyserial, psutil, pycaw, comtypes) auf dem Suchpfad,
z. B. PYTHONPATH=%USERPROFILE%\\Touch-Launcher\\lib.
"""
import importlib.machinery
import importlib.util
import logging
import logging.handlers
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

PC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PC))

_lader = importlib.machinery.SourceFileLoader("touch_launcher", str(PC / "touch_launcher.pyw"))
tl = importlib.util.module_from_spec(importlib.util.spec_from_loader("touch_launcher", _lader))
_lader.exec_module(tl)

import comtypes  # noqa: E402
from pycaw.pycaw import AudioUtilities  # noqa: E402


def beispiel_config():
    return {
        "version": 2, "sprache": "de", "port": "auto",
        "discord": {"stumm": "ctrl+alt+shift+m", "taub": "ctrl+alt+shift+d"},
        "helligkeit": {"tag": 80, "nacht": 15, "nacht_von": "22:00",
                       "nacht_bis": "07:00", "aus_wenn_gesperrt": True},
        "kacheln": [],
    }


class MerkPort:
    """Steht für den offenen Anschluss: merkt sich die gesendeten Zeilen."""

    def __init__(self):
        self.zeilen = []

    def write(self, daten):
        self.zeilen.append(daten.decode("utf-8").rstrip("\n"))

    def close(self):
        pass


def nicht_gefunden():
    # So meldet Windows "kein Gerät dieser Art" (E_NOTFOUND); comtypes macht daraus eine Ausnahme.
    return comtypes.COMError(-2147023728, None, (None, None, None, 0, None))


class AudioOhneGeraetTest(unittest.TestCase):
    def test_kein_mikrofon_ergibt_none(self):
        with mock.patch.object(AudioUtilities, "GetMicrophone", side_effect=nicht_gefunden()):
            self.assertIsNone(tl.Audio().mikro_an())

    def test_mikro_umschalten_ohne_mikrofon_ergibt_none(self):
        with mock.patch.object(AudioUtilities, "GetMicrophone", side_effect=nicht_gefunden()):
            self.assertIsNone(tl.Audio().mikro_umschalten())

    def test_kein_lautsprecher_ergibt_none(self):
        with mock.patch.object(AudioUtilities, "GetSpeakers", side_effect=nicht_gefunden()):
            self.assertIsNone(tl.Audio().lautstaerke())


class KaputtesAudio:
    def mikro_an(self):
        raise RuntimeError("Audio-Schnittstelle kaputt")

    def lautstaerke(self):
        return None


class StillesAudio:
    def mikro_an(self):
        return None

    def lautstaerke(self):
        return None


class FesteGrafikkarte:
    def werte(self):
        return -1, -1, -1


class LauncherBefehlTest(unittest.TestCase):
    def setUp(self):
        self.app = tl.Launcher(beispiel_config())
        self.port = MerkPort()
        self.app.port = self.port
        self.app.display_version = 2

    def test_abgleich_laeuft_auch_wenn_die_mikrofon_abfrage_scheitert(self):
        with self.assertLogs("launcher", level="WARNING"):
            self.app._ausfuehren(KaputtesAudio(), "SYNC", "")
        gesendet = self.port.zeilen
        self.assertIn("MIC -1", gesendet)
        self.assertTrue(any(z.startswith("TIME ") for z in gesendet))
        self.assertIn("LANG de", gesendet)
        self.assertIn("SET?", gesendet)

    def test_hintergrund_pruefung_zeigt_keinen_fehler_und_protokolliert_nur_einmal(self):
        with self.assertLogs("launcher", level="WARNING") as protokoll:
            for _ in range(3):
                self.app._ausfuehren(KaputtesAudio(), "MICCHECK", "")
        self.assertEqual(len(protokoll.records), 1)
        self.assertEqual(self.port.zeilen, ["MIC -1"] * 3)
        self.assertFalse(any(z.startswith("ERR") for z in self.port.zeilen))

    def test_hello_vom_display_gleicht_alles_neu_ab(self):
        # Das Display meldet sich nach einer Funkstille von selbst mit HELLO.
        self.app._ausfuehren(StillesAudio(), "HELLO", "touch-launcher 2")
        self.assertTrue(any(z.startswith("TIME ") for z in self.port.zeilen))
        self.assertIn("SET?", self.port.zeilen)

    def test_lautstaerke_ohne_lautsprecher_sendet_kein_vol(self):
        with mock.patch.object(tl, "tasten"):
            self.app._ausfuehren(KaputtesAudio(), "KEY", "volup")
        self.assertFalse(any(z.startswith("VOL") for z in self.port.zeilen))

    def test_kachel_ohne_kennung_bringt_den_start_nicht_durcheinander(self):
        self.app.cfg["kacheln"] = [{"name": "ohne id", "art": "adresse", "ziel": "https://example.com"}]
        self.app._starten("andere")
        self.assertTrue(self.port.zeilen[-1].startswith("ERR "))


class DateiKachelStartTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.programm = Path(self._tmp.name) / "Spiel" / "spiel.exe"
        self.programm.parent.mkdir()
        self.programm.write_bytes(b"")
        self.app = tl.Launcher(beispiel_config())
        self.app.port = MerkPort()
        self.gestartet = []
        p = mock.patch.object(tl.os, "startfile", side_effect=lambda *a, **kw: self.gestartet.append((a, kw)))
        p.start()
        self.addCleanup(p.stop)

    def test_datei_startet_in_ihrem_eigenen_ordner(self):
        self.app.cfg["kacheln"] = [{"id": "spiel", "name": "Spiel", "art": "datei", "ziel": str(self.programm)}]
        self.app._starten("spiel")
        self.assertEqual(len(self.gestartet), 1)
        args, kw = self.gestartet[0]
        self.assertEqual(Path(args[0]), self.programm)
        self.assertEqual(Path(kw["cwd"]), self.programm.parent)

    def test_adresse_startet_ohne_arbeitsordner(self):
        self.app.cfg["kacheln"] = [{"id": "web", "name": "Web", "art": "adresse", "ziel": "https://example.com"}]
        self.app._starten("web")
        args, kw = self.gestartet[0]
        self.assertEqual(args[0], "https://example.com")
        self.assertIsNone(kw.get("cwd"))


class FalscherPort:
    """Anschluss, der sich öffnen lässt, beim Schreiben aber verschwindet (Stecker gezogen)."""

    def __init__(self, ereignisse):
        self.ereignisse = ereignisse
        self.port = self.baudrate = self.timeout = None
        self.dtr = self.rts = None
        self.geschlossen = False

    def open(self):
        self.ereignisse.append("open")

    def reset_input_buffer(self):
        self.ereignisse.append("reset")

    def write(self, _daten):
        self.ereignisse.append("write")
        raise tl.serial.SerialException("Das Gerät erkennt den Befehl nicht.")

    def read(self, _n):
        return b""

    def close(self):
        self.geschlossen = True


class AntwortenderPort(FalscherPort):
    def write(self, _daten):
        self.ereignisse.append("write")

    def read(self, _n):
        return b"HELLO touch-launcher 2\n"


class VerbindenTest(unittest.TestCase):
    def setUp(self):
        self.app = tl.Launcher(beispiel_config())
        self.app._port_finden = lambda: ["COM7"]
        self.ereignisse = []

    def test_abbruch_beim_handschlag_wird_abgefangen(self):
        ports = []

        def neu():
            ports.append(FalscherPort(self.ereignisse))
            return ports[-1]

        with mock.patch.object(tl.serial, "Serial", side_effect=neu):
            self.assertFalse(self.app._verbinden())
        self.assertTrue(ports[0].geschlossen)
        self.assertIsNone(self.app.port)

    def test_alte_eingaben_werden_vor_der_frage_verworfen(self):
        with mock.patch.object(tl.serial, "Serial", side_effect=lambda: AntwortenderPort(self.ereignisse)):
            self.assertTrue(self.app._verbinden())
        self.assertEqual(self.ereignisse[:3], ["open", "reset", "write"])
        self.assertEqual(self.app.display_version, 2)


class SicherAusfuehrenTest(unittest.TestCase):
    def test_fehler_wird_protokolliert_statt_weitergereicht(self):
        def kaputt():
            raise ValueError("ungültiger Wert")

        with self.assertLogs("launcher", level="ERROR"):
            self.assertFalse(tl.sicher_ausfuehren(kaputt, "Werte"))

    def test_erfolg(self):
        self.assertTrue(tl.sicher_ausfuehren(lambda: None, "Werte"))

    def test_gleicher_fehler_wird_nur_einmal_protokolliert(self):
        def kaputt():
            raise ValueError("immer derselbe")

        with self.assertLogs("launcher", level="ERROR") as protokoll:
            for _ in range(3):
                tl.sicher_ausfuehren(kaputt, "Test-Wiederholung")
        self.assertEqual(len(protokoll.records), 1)

    def test_nach_erfolg_wird_ein_neuer_fehler_wieder_protokolliert(self):
        def kaputt():
            raise ValueError("kommt wieder")

        with self.assertLogs("launcher", level="ERROR") as protokoll:
            tl.sicher_ausfuehren(kaputt, "Test-Erholung")
            tl.sicher_ausfuehren(lambda: None, "Test-Erholung")
            tl.sicher_ausfuehren(kaputt, "Test-Erholung")
        self.assertEqual(len(protokoll.records), 2)


class WerteTest(unittest.TestCase):
    def test_kaputte_helligkeit_haelt_uhr_und_pc_werte_nicht_an(self):
        app = tl.Launcher(beispiel_config())
        app.cfg["helligkeit"].update(tag="80%", nacht="15%", aus_wenn_gesperrt=False)  # von Hand falsch
        port = MerkPort()
        app.port = port
        with self.assertLogs("launcher", level="ERROR"):
            app._werte_runde(FesteGrafikkarte())
        self.assertTrue(any(z.startswith("TIME ") for z in port.zeilen))
        self.assertTrue(any(z.startswith("PC ") for z in port.zeilen))


class LesenSchleifeTest(unittest.TestCase):
    def test_fehler_beim_verbinden_beendet_den_lesefaden_nicht(self):
        app = tl.Launcher(beispiel_config())
        versuche = []

        def verbinden():
            versuche.append(1)
            if len(versuche) == 1:
                raise RuntimeError("Treiber weg")
            app.laeuft = False
            return False

        with mock.patch.object(app, "_verbinden", side_effect=verbinden), \
                mock.patch.object(tl.time, "sleep"), self.assertLogs("launcher", level="ERROR"):
            app.lesen_schleife()
        self.assertEqual(len(versuche), 2)


class HelligkeitTest(unittest.TestCase):
    def test_ungueltige_nachtzeit_nimmt_die_vorgabe(self):
        cfg = {"helligkeit": {"tag": 80, "nacht": 15, "nacht_von": "22.00", "nacht_bis": "sieben"}}
        um_23 = time.struct_time((2026, 12, 20, 23, 0, 0, 6, 354, 0))
        um_12 = time.struct_time((2026, 12, 20, 12, 0, 0, 6, 354, 0))
        self.assertEqual(tl.helligkeit_waehlen(cfg, um_23, False), 15)
        self.assertEqual(tl.helligkeit_waehlen(cfg, um_12, False), 80)


class ProtokollTest(unittest.TestCase):
    def test_protokoll_wird_begrenzt(self):
        with tempfile.TemporaryDirectory() as ordner:
            handler = tl.protokoll_einrichten(Path(ordner) / "touch_launcher.log")
            try:
                self.assertIsInstance(handler, logging.handlers.RotatingFileHandler)
                self.assertEqual(handler.maxBytes, 1_000_000)
                self.assertEqual(handler.backupCount, 1)
            finally:
                self._aufraeumen(handler)

    def test_fehler_in_einem_hintergrund_faden_landet_im_protokoll(self):
        with tempfile.TemporaryDirectory() as ordner:
            datei = Path(ordner) / "touch_launcher.log"
            handler = tl.protokoll_einrichten(datei)
            try:
                faden = threading.Thread(target=lambda: 1 / 0, name="Musik")
                faden.start()
                faden.join()
                handler.flush()
                inhalt = datei.read_text(encoding="utf-8")
            finally:
                self._aufraeumen(handler)
        self.assertIn("ZeroDivisionError", inhalt)
        self.assertIn("Musik", inhalt)

    def _aufraeumen(self, handler):
        threading.excepthook = threading.__excepthook__
        logging.getLogger().removeHandler(handler)
        handler.close()


class StartfehlerTest(unittest.TestCase):
    def test_config_mit_bom_wird_gelesen(self):
        # Manche Editoren setzen unsichtbar ein BOM an den Dateianfang.
        with tempfile.TemporaryDirectory() as ordner:
            (Path(ordner) / "config.json").write_bytes(b'\xef\xbb\xbf{"sprache": "en"}')
            self.assertEqual(tl.config_laden(Path(ordner)), {"sprache": "en"})

    def test_fehlende_config_nennt_den_installer(self):
        text = tl.startfehler_text(FileNotFoundError(2, "fehlt", "C:/X/Touch-Launcher/config.json"),
                                   Path("C:/X/Touch-Launcher"))
        self.assertIn("Installieren.cmd", text)

    def test_kaputte_config_nennt_datei_und_zeile(self):
        try:
            tl.json.loads('{\n  "sprache": "de",\n}')
        except tl.json.JSONDecodeError as e:
            text = tl.startfehler_text(e, Path("C:/X/Touch-Launcher"))
        self.assertIn("config.json", text)
        self.assertIn("3", text)  # Zeile des Fehlers

    def test_config_in_falscher_kodierung_nennt_die_datei(self):
        # Älterer Editor speichert "für" als ANSI statt UTF-8.
        with tempfile.TemporaryDirectory() as ordner:
            (Path(ordner) / "config.json").write_bytes('{"name": "Spiele für mich"}'.encode("cp1252"))
            with self.assertRaises(UnicodeDecodeError) as fehler:
                tl.config_laden(Path(ordner))
            text = tl.startfehler_text(fehler.exception, Path(ordner))
        self.assertIn("config.json", text)
        self.assertIn("UTF-8", text)

    def test_anderer_fehler_nennt_das_protokoll(self):
        text = tl.startfehler_text(OSError("kaputt"), Path("C:/X/Touch-Launcher"))
        self.assertIn("touch_launcher.log", text)


class MainTest(unittest.TestCase):
    def test_kaputte_config_zeigt_ein_fenster_mit_der_datei(self):
        fehler = tl.json.JSONDecodeError("Expecting value", '{\n  ,\n}', 4)
        with mock.patch.object(tl, "protokoll_einrichten"), mock.patch.object(tl, "nur_einmal_starten"), \
                mock.patch.object(tl, "laufen", side_effect=fehler), \
                mock.patch.object(tl, "meldung_zeigen") as fenster, self.assertLogs("launcher", level="ERROR"):
            tl.main()
        self.assertIn("config.json", fenster.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
