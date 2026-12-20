"""Tests fuer pc/aufspielen.py (ohne Hardware, ohne esptool, ohne Port)."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import aufspielen  # noqa: E402


class FakePort:
    def __init__(self, device, vid, description=""):
        self.device = device
        self.vid = vid
        self.description = description


ESP = aufspielen.ESPRESSIF_VID
DISPLAY = FakePort("COM3", ESP, "USB-Seriell")
FREMD = FakePort("COM1", 0x0403)
OHNE_VID = FakePort("COM9", None)


def ANTWORTET(_port):
    return True


def SCHWEIGT(_port):
    return False


class PortWaehlenTest(unittest.TestCase):
    def test_vid_konstante(self):
        self.assertEqual(aufspielen.ESPRESSIF_VID, 0x303A)

    def test_ein_display(self):
        self.assertEqual(aufspielen.port_waehlen([DISPLAY]), "COM3")

    def test_fremdgeraete_werden_ignoriert(self):
        self.assertEqual(aufspielen.port_waehlen([FREMD, OHNE_VID, DISPLAY]), "COM3")

    def test_kein_geraet(self):
        with self.assertRaises(aufspielen.KeinDisplay):
            aufspielen.port_waehlen([])

    def test_nur_fremdgeraete_und_vid_none(self):
        with self.assertRaises(aufspielen.KeinDisplay):
            aufspielen.port_waehlen([FREMD, OHNE_VID])

    def test_zwei_displays(self):
        zweites = FakePort("COM7", ESP)
        with self.assertRaises(aufspielen.MehrereDisplays) as ctx:
            aufspielen.port_waehlen([DISPLAY, FREMD, zweites])
        self.assertEqual(ctx.exception.liste, ["COM3", "COM7"])


class EsptoolArgumenteTest(unittest.TestCase):
    def setUp(self):
        self.args = aufspielen.esptool_argumente("COM3", "C:/x/touch-launcher.bin")

    def test_port_und_chip(self):
        i = self.args.index("--port")
        self.assertEqual(self.args[i + 1], "COM3")
        self.assertEqual(self.args[self.args.index("--chip") + 1], "esp32s3")

    def test_schreibt_datei_bei_0x0(self):
        i = self.args.index("write-flash")
        self.assertEqual(self.args[-2:], ["0x0", "C:/x/touch-launcher.bin"])
        self.assertGreater(len(self.args), i)

    def test_flash_parameter_bleiben_wie_im_abbild(self):
        for name in ("--flash-mode", "--flash-freq", "--flash-size"):
            self.assertEqual(self.args[self.args.index(name) + 1], "keep")

    def test_kein_komplettes_loeschen(self):
        for verboten in ("erase_flash", "erase-flash", "-e", "--erase-all"):
            self.assertNotIn(verboten, self.args)

    def test_reset_vor_und_nach_dem_schreiben(self):
        self.assertEqual(self.args[self.args.index("--before") + 1], "default-reset")
        self.assertEqual(self.args[self.args.index("--after") + 1], "hard-reset")


class AnschlussBestimmenTest(unittest.TestCase):
    def test_kein_display_bricht_ab(self):
        with self.assertRaises(aufspielen.Abbruch):
            aufspielen.anschluss_bestimmen([FREMD], eingabe=self._nie, ausgabe=lambda *_: None)

    def test_mehrere_mit_auswahl(self):
        ports = [DISPLAY, FakePort("COM7", ESP)]
        gezeigt = []
        wahl = aufspielen.anschluss_bestimmen(ports, eingabe=lambda _: "2", ausgabe=gezeigt.append)
        self.assertEqual(wahl, "COM7")
        self.assertTrue(any("1) COM3" in z for z in gezeigt))

    def test_mehrere_ohne_oder_falsche_wahl_bricht_ab(self):
        ports = [DISPLAY, FakePort("COM7", ESP)]
        for antwort in ("", "0", "3", "abc"):
            with self.subTest(antwort=antwort), self.assertRaises(aufspielen.Abbruch):
                aufspielen.anschluss_bestimmen(ports, eingabe=lambda _: antwort,
                                               ausgabe=lambda *_: None)

    @staticmethod
    def _nie(_):
        raise AssertionError("es darf nicht gefragt werden")

    def test_kein_display_nennt_boot_taste(self):
        with self.assertRaises(aufspielen.Abbruch) as ctx:
            aufspielen.anschluss_bestimmen([], eingabe=self._nie, probe=SCHWEIGT)
        self.assertIn("BOOT", str(ctx.exception))

    def test_einzelnes_geraet_das_antwortet_wird_ohne_frage_genommen(self):
        self.assertEqual(aufspielen.anschluss_bestimmen([DISPLAY], eingabe=self._nie,
                                                        ausgabe=lambda *_: None, probe=ANTWORTET), "COM3")

    def test_einzelnes_geraet_das_schweigt_wird_gefragt(self):
        fragen = []

        def eingabe(frage):
            fragen.append(frage)
            return "j"

        wahl = aufspielen.anschluss_bestimmen([DISPLAY], eingabe=eingabe, ausgabe=lambda *_: None,
                                              probe=SCHWEIGT)
        self.assertEqual(wahl, "COM3")
        self.assertEqual(len(fragen), 1)
        self.assertIn("COM3 gefunden", fragen[0])
        self.assertIn("(J/N)", fragen[0])

    def test_einzelnes_geraet_das_schweigt_ohne_ja_bricht_ab(self):
        for antwort in ("", "n", "N", "nein", "ja", "x"):
            with self.subTest(antwort=antwort), self.assertRaises(aufspielen.Abbruch):
                aufspielen.anschluss_bestimmen([DISPLAY], eingabe=lambda _: antwort,
                                               ausgabe=lambda *_: None, probe=SCHWEIGT)

    def test_eingabe_ende_bricht_ab(self):
        def eingabe(_):
            raise EOFError

        with self.assertRaises(aufspielen.Abbruch):
            aufspielen.anschluss_bestimmen([DISPLAY], eingabe=eingabe, ausgabe=lambda *_: None,
                                           probe=SCHWEIGT)

    def test_bei_mehreren_wird_nicht_geprueft(self):
        def probe(_):
            raise AssertionError("bei mehreren Geraeten nur die Auswahl")

        ports = [DISPLAY, FakePort("COM7", ESP)]
        self.assertEqual(aufspielen.anschluss_bestimmen(ports, eingabe=lambda _: "1",
                                                        ausgabe=lambda *_: None, probe=probe), "COM3")

    def test_aufspielen_schreibt_bei_schweigendem_geraet_ohne_ja_nichts(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        datei = Path(ordner.name) / "x.bin"
        datei.write_bytes(b"\xe9")

        def starten(args):
            raise AssertionError("darf nicht schreiben")

        with self.assertRaises(aufspielen.Abbruch):
            aufspielen.aufspielen([DISPLAY], datei, eingabe=lambda _: "n", ausgabe=lambda *_: None,
                                  starten=starten, probe=SCHWEIGT)


class FakeSerial:
    """Ersatz fuer serial.Serial; Antworten kommen aus der Liste, ein Zaehler ersetzt die Uhr."""
    instanzen = []
    antworten = []
    oeffnen_fehler = None

    def __init__(self):
        self.geschlossen = False
        self.geschrieben = []
        self.dtr = self.rts = None
        FakeSerial.instanzen.append(self)

    def open(self):
        if FakeSerial.oeffnen_fehler:
            raise FakeSerial.oeffnen_fehler

    def write(self, daten):
        self.geschrieben.append(daten)

    def read(self, n):
        return FakeSerial.antworten.pop(0) if FakeSerial.antworten else b""

    def close(self):
        self.geschlossen = True


class FakeModul:
    Serial = FakeSerial


class SondeTest(unittest.TestCase):
    def setUp(self):
        FakeSerial.instanzen = []
        FakeSerial.antworten = []
        FakeSerial.oeffnen_fehler = None
        self.zeit = 0.0

    def uhr(self):
        self.zeit += 0.1
        return self.zeit

    def sonde(self):
        return aufspielen.display_meldet_sich("COM3", FakeModul, 2.0, self.uhr)

    def test_antwort_wird_erkannt_und_port_geschlossen(self):
        FakeSerial.antworten = [b"", b"boot noise\r\nHELLO touch-launcher 5\n"]
        self.assertTrue(self.sonde())
        s = FakeSerial.instanzen[0]
        self.assertTrue(s.geschlossen)
        self.assertIn(b"HELLO?\n", s.geschrieben)
        self.assertIs(s.dtr, False)
        self.assertIs(s.rts, False)

    def test_antwort_in_stuecken(self):
        FakeSerial.antworten = [b"HELLO touch-", b"launcher 5\n"]
        self.assertTrue(self.sonde())

    def test_andere_antwort_gilt_nicht(self):
        FakeSerial.antworten = [b"ESP-ROM:esp32s3\n", b"HELLO other\n"]
        self.assertFalse(self.sonde())
        self.assertTrue(FakeSerial.instanzen[0].geschlossen)

    def test_stille_endet_nach_der_wartezeit(self):
        self.assertFalse(self.sonde())
        self.assertTrue(FakeSerial.instanzen[0].geschlossen)
        self.assertGreater(self.zeit, 2.0)

    def test_belegter_anschluss_ist_kein_absturz(self):
        FakeSerial.oeffnen_fehler = OSError("Zugriff verweigert")
        self.assertFalse(self.sonde())

    def test_lesefehler_ist_kein_absturz_und_schliesst(self):
        def kaputt(self, n):
            raise OSError("weg")

        alt = FakeSerial.read
        FakeSerial.read = kaputt
        self.addCleanup(setattr, FakeSerial, "read", alt)
        self.assertFalse(self.sonde())
        self.assertTrue(FakeSerial.instanzen[0].geschlossen)

    def test_fehlendes_serial_modul_ist_kein_absturz(self):
        class Kaputt:
            @staticmethod
            def Serial():
                raise RuntimeError("kein Treiber")

        self.assertFalse(aufspielen.display_meldet_sich("COM3", Kaputt, 0.5, self.uhr))


class AufspielenTest(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.datei = Path(self.ordner.name) / "touch-launcher.bin"
        self.datei.write_bytes(b"\xe9" * 16)

    def test_erfolg_ruft_esptool_mit_den_argumenten_und_meldet_fertig(self):
        aufgerufen, meldungen = [], []

        def starten(args):
            aufgerufen.append(args)
            return 0

        code = aufspielen.aufspielen([DISPLAY], self.datei, ausgabe=meldungen.append, starten=starten,
                                     probe=ANTWORTET)
        self.assertEqual(code, 0)
        self.assertEqual(aufgerufen, [aufspielen.esptool_argumente("COM3", self.datei)])
        self.assertIn("Fertig. Das Display startet neu.", meldungen)

    def test_kein_display_schreibt_nichts(self):
        def starten(args):
            raise AssertionError("darf nicht schreiben")

        with self.assertRaises(aufspielen.Abbruch):
            aufspielen.aufspielen([], self.datei, ausgabe=lambda *_: None, starten=starten)

    def test_fehlende_datei_schreibt_nichts(self):
        def starten(args):
            raise AssertionError("darf nicht schreiben")

        with self.assertRaises(aufspielen.Abbruch):
            aufspielen.aufspielen([DISPLAY], self.datei.with_name("fehlt.bin"),
                                  ausgabe=lambda *_: None, starten=starten, probe=ANTWORTET)

    def test_esptool_fehler_wird_gemeldet(self):
        meldungen = []
        with self.assertRaises(aufspielen.Abbruch):
            aufspielen.aufspielen([DISPLAY], self.datei, ausgabe=meldungen.append,
                                  starten=lambda args: 2, probe=ANTWORTET)
        self.assertNotIn("Fertig. Das Display startet neu.", meldungen)


class PaketeTest(unittest.TestCase):
    def test_alles_da(self):
        versionen = {"pyserial": "3.5", "esptool": aufspielen.ESPTOOL_VERSION}
        self.assertEqual(aufspielen.benoetigte_pakete(versionen.get), [])

    def test_esptool_fehlt(self):
        self.assertEqual(aufspielen.benoetigte_pakete({"pyserial": "3.5"}.get),
                         [f"esptool=={aufspielen.ESPTOOL_VERSION}"])

    def test_falsche_esptool_version_wird_ersetzt(self):
        versionen = {"pyserial": "3.5", "esptool": "4.0"}
        self.assertEqual(aufspielen.benoetigte_pakete(versionen.get),
                         [f"esptool=={aufspielen.ESPTOOL_VERSION}"])

    def test_pyserial_fehlt(self):
        versionen = {"esptool": aufspielen.ESPTOOL_VERSION}
        self.assertEqual(aufspielen.benoetigte_pakete(versionen.get),
                         [f"pyserial=={aufspielen.PYSERIAL_VERSION}"])


PC = Path(__file__).resolve().parent.parent


def pakete_zeilen():
    zeilen = (PC / "pakete.txt").read_text(encoding="utf-8").splitlines()
    return [z.strip() for z in zeilen if z.strip() and not z.strip().startswith("#")]


class PaketeDateiTest(unittest.TestCase):
    """pakete.txt legt jede Version fest: ein neues Paket-Update kann eine Installation nicht kaputt machen."""

    def test_jedes_paket_hat_eine_feste_version(self):
        for zeile in pakete_zeilen():
            self.assertRegex(zeile, r"^[A-Za-z0-9._-]+==\S+$")

    def test_aufspielen_und_installer_nutzen_dieselben_versionen(self):
        zeilen = pakete_zeilen()
        self.assertIn(f"esptool=={aufspielen.ESPTOOL_VERSION}", zeilen)
        self.assertIn(f"pyserial=={aufspielen.PYSERIAL_VERSION}", zeilen)

    def test_alle_pakete_der_app_sind_dabei(self):
        namen = {z.split("==")[0].lower() for z in pakete_zeilen()}
        for paket in ("pyserial", "psutil", "pycaw", "comtypes", "pystray", "pillow", "esptool",
                      "winrt-runtime", "winrt-windows.media.control", "winrt-windows.storage.streams",
                      "winrt-windows.foundation", "winrt-windows.foundation.collections"):
            self.assertIn(paket, namen)

    def test_nachladen_beim_aufspielen_haelt_sich_an_die_festen_versionen(self):
        befehle = []
        with tempfile.TemporaryDirectory() as lib:
            with mock.patch.object(aufspielen, "benoetigte_pakete", return_value=["esptool==5.3.1"]):
                aufspielen.pakete_sicherstellen(Path(lib), ausgabe=lambda *_: None,
                                                pip=lambda befehl: befehle.append(befehl) or 0)
            sys.path.remove(lib)
        befehl = befehle[0]
        self.assertIn("-c", befehl)
        self.assertEqual(befehl[befehl.index("-c") + 1], str(PC / "pakete.txt"))

    def test_installer_installiert_aus_der_pakete_datei(self):
        text = (PC / "installieren.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("pakete.txt", text)
        self.assertNotIn("pyserial psutil", text)  # keine losen Paketnamen mehr


class InstallierenCmdTest(unittest.TestCase):
    def test_winget_fehler_wird_auch_bei_negativem_code_erkannt(self):
        # winget meldet Fehler als negative Zahlen (z. B. -1978335212). "if errorlevel 1" heisst
        # ">= 1" und uebersieht sie; dann stuende "Python ist installiert" da, obwohl es fehlt.
        zeilen = (PC / "Installieren.cmd").read_text(encoding="ascii").splitlines()
        winget = next(i for i, z in enumerate(zeilen) if z.startswith("winget install"))
        self.assertIn('"%errorlevel%"=="0"', zeilen[winget + 1])


if __name__ == "__main__":
    unittest.main()
