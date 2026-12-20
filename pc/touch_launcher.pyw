"""Touch-Launcher: PC-Seite.

Hört am USB-Anschluss des Displays mit, startet Programme, schaltet Mikrofon und
Discord, steuert Medien und Lautstärke und schickt Uhrzeit, PC-Werte und
'Jetzt läuft' ans Display. Läuft unsichtbar mit einem Symbol im Infobereich.

Einstellungen stehen in config.json im selben Ordner.
"""
import asyncio
import base64
import ctypes
import io
import json
import logging
import logging.handlers
import os
import queue
import subprocess
import sys
import threading
import time
import winreg
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path

ORDNER = Path(__file__).resolve().parent
sys.path.insert(0, str(ORDNER / "lib"))  # mitgelieferte Pakete


def meldung_zeigen(text: str) -> None:
    """Fehlerfenster von Windows; die App läuft ohne Konsole, sonst sähe niemand den Fehler."""
    ctypes.windll.user32.MessageBoxW(None, text, "Touch-Launcher", 0x10 | 0x40000)  # Fehler-Symbol, vorn


try:
    import psutil  # noqa: E402
    import serial  # noqa: E402
    import serial.tools.list_ports  # noqa: E402
    from comtypes import COMError  # noqa: E402
    import kachelsatz  # noqa: E402
    from kacheln_daten import config_speichern, config_uebernehmen  # noqa: E402
    from symbol_holen import roh_icon_holen  # noqa: E402
    from texte import display_text, kuerzel_anzeige, kuerzel_normalisieren, t  # noqa: E402
    from uebertragung import KachelSender, satz_crc  # noqa: E402
except ImportError as fehlt:
    if __name__ == "__main__":
        meldung_zeigen(f"Ein Programmteil fehlt: {fehlt}\n\nBitte Installieren.cmd noch einmal ausführen.\n\n"
                       "A program part is missing. Please run Installieren.cmd again.")
        raise SystemExit(1)
    raise

log = logging.getLogger("launcher")

KENNUNG = "HELLO touch-launcher"
ESPRESSIF_VID = 0x303A
OHNE_FENSTER = 0x08000000  # CREATE_NO_WINDOW


def protokoll_einrichten(datei: Path) -> logging.Handler:
    """Protokoll in touch_launcher.log, höchstens ca. 1 MB plus eine ältere Datei."""
    handler = logging.handlers.RotatingFileHandler(datei, maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    wurzel = logging.getLogger()
    wurzel.setLevel(logging.INFO)
    wurzel.addHandler(handler)
    threading.excepthook = _faden_fehler  # sonst verschwände ein Fehler in einem Faden spurlos (keine Konsole)
    return handler


def _faden_fehler(args) -> None:
    if args.exc_type is SystemExit:
        return
    name = args.thread.name if args.thread is not None else "?"
    log.error("Unerwarteter Fehler im Hintergrund (%s)", name,
              exc_info=(args.exc_type, args.exc_value, args.exc_traceback))


_letzte_fehler = {}  # wofür -> zuletzt protokollierter Fehlertext


def sicher_ausfuehren(arbeit, wofuer: str) -> bool:
    """Führt arbeit() aus. Ein Fehler beendet nicht den Hintergrund-Thread, sondern landet im Protokoll,
    derselbe Fehler nur einmal, bis es wieder einmal geklappt hat."""
    try:
        arbeit()
    except Exception as e:
        text = f"{type(e).__name__}: {e}"
        if _letzte_fehler.get(wofuer) != text:
            _letzte_fehler[wofuer] = text
            log.exception("Fehler bei %s", wofuer)
        return False
    _letzte_fehler.pop(wofuer, None)
    return True


def config_laden(ordner: Path = ORDNER) -> dict:
    # utf-8-sig: liest die Datei auch, wenn ein Editor ein BOM an den Anfang gesetzt hat
    return json.loads((ordner / "config.json").read_text(encoding="utf-8-sig"))


def startfehler_text(fehler: BaseException, ordner: Path) -> str:
    """Verständliche Meldung, wenn die App nicht starten kann (deutsch und englisch)."""
    config = ordner / "config.json"
    if isinstance(fehler, json.JSONDecodeError):
        return (f"Die Einstellungsdatei ist beschädigt:\n{config}\n"
                f"Zeile {fehler.lineno}, Spalte {fehler.colno}: {fehler.msg}\n\n"
                "Bitte dort korrigieren (oft fehlt ein Komma oder es steht eins zu viel). Oder die Datei löschen "
                "und Installieren.cmd noch einmal ausführen, dann gibt es wieder die Beispiel-Kacheln.\n\n"
                f"The settings file is damaged (line {fehler.lineno}). Fix it, or delete it and run "
                "Installieren.cmd again.")
    if isinstance(fehler, UnicodeDecodeError):
        return (f"Die Einstellungsdatei ist nicht als UTF-8 gespeichert:\n{config}\n\n"
                "Bitte im Editor über „Speichern unter“ die Codierung „UTF-8“ wählen. Oder die Datei löschen "
                "und Installieren.cmd noch einmal ausführen, dann gibt es wieder die Beispiel-Kacheln.\n\n"
                "The settings file is not saved as UTF-8. Save it as UTF-8, or delete it and run "
                "Installieren.cmd again.")
    if isinstance(fehler, FileNotFoundError) and str(fehler.filename or "").endswith("config.json"):
        return (f"Die Einstellungsdatei fehlt:\n{config}\n\nBitte Installieren.cmd noch einmal ausführen.\n\n"
                "The settings file is missing. Please run Installieren.cmd again.")
    return (f"Der Touch-Launcher konnte nicht starten:\n{type(fehler).__name__}: {fehler}\n\n"
            f"Einzelheiten stehen im Protokoll:\n{ordner / 'touch_launcher.log'}\n\n"
            "The Touch-Launcher could not start. Details are in the log file above.")


def schema_registriert(schema: str) -> bool:
    """Gibt es ein Programm, das Adressen wie 'spotify:' öffnet?"""
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, schema) as k:
            winreg.QueryValueEx(k, "URL Protocol")
        return True
    except OSError:
        return False


# --------------------------------------------------------------------------- Tastatur
user32 = ctypes.WinDLL("user32", use_last_error=True)
VK = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
      "playpause": 0xB3, "next": 0xB0, "prev": 0xB1, "volup": 0xAF, "voldown": 0xAE}
KEYUP = 0x0002


def tasten(kombination: str):
    """Drückt eine Kombination wie 'ctrl+alt+shift+m' (oder eine Medientaste)."""
    normal = kuerzel_normalisieren(kombination)  # nimmt auch "strg", "umschalt", "windows"
    if normal is None:
        raise ValueError(f"Ungültiges Tastenkürzel: {kombination}")
    codes = []
    for teil in normal.split("+"):
        if teil in VK:
            codes.append(VK[teil])
        elif len(teil) == 1:
            codes.append(ord(teil.upper()))
        else:
            codes.append(0x6F + int(teil[1:]))  # F1 = 0x70
    for c in codes:
        user32.keybd_event(c, 0, 0, 0)
        time.sleep(0.01)
    for c in reversed(codes):
        user32.keybd_event(c, 0, KEYUP, 0)
        time.sleep(0.01)


user32.OpenInputDesktop.restype = wintypes.HANDLE
user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
user32.SwitchDesktop.argtypes = [wintypes.HANDLE]
user32.CloseDesktop.argtypes = [wintypes.HANDLE]


def pc_gesperrt() -> bool:
    """True, solange Sperrbildschirm (oder Bildschirmschoner) aktiv ist.

    Dann gehört der Eingabe-Desktop Windows selbst, und unser Programm darf nicht dorthin wechseln.
    """
    h = user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
    if not h:
        return True
    try:
        return not user32.SwitchDesktop(h)
    finally:
        user32.CloseDesktop(h)


def uhrzeit_minuten(text: str, vorgabe: int) -> int:
    """'22:00' -> 1320. Eine ungültige Angabe (z. B. von Hand '22.00' eingetragen) ergibt die Vorgabe."""
    try:
        stunde, _, minute = str(text).partition(":")
        wert = int(stunde) * 60 + int(minute or 0)
    except ValueError:
        return vorgabe
    return wert if 0 <= wert < 24 * 60 else vorgabe


def helligkeit_waehlen(cfg: dict, jetzt: time.struct_time, gesperrt: bool) -> int:
    """Gewünschte Display-Helligkeit 0..100 nach Tageszeit und Sperrzustand."""
    h = cfg.get("helligkeit", {})
    if gesperrt and h.get("aus_wenn_gesperrt", True):
        return 0
    minute = jetzt.tm_hour * 60 + jetzt.tm_min
    von = uhrzeit_minuten(h.get("nacht_von", "22:00"), 22 * 60)
    bis = uhrzeit_minuten(h.get("nacht_bis", "07:00"), 7 * 60)
    nacht = von <= minute < bis if von <= bis else (minute >= von or minute < bis)  # über Mitternacht
    return int(h.get("nacht", 15) if nacht else h.get("tag", 80))


# --------------------------------------------------------------------------- Audio
class Audio:
    """Mikrofon und Lautstärke über die Windows-Audio-Schnittstelle (nur aus einem Thread nutzen)."""

    def __init__(self):
        import comtypes
        comtypes.CoInitialize()

    def _mikro(self):
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        try:
            geraet = AudioUtilities.GetMicrophone()
        except COMError:  # kein Aufnahmegerät: Windows meldet "nicht gefunden" als Fehler
            return None
        if geraet is None:
            return None
        schnittstelle = geraet.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return schnittstelle.QueryInterface(IAudioEndpointVolume)

    def mikro_an(self):
        """True = Mikro an, False = stumm, None = kein Mikrofon."""
        m = self._mikro()
        return None if m is None else not bool(m.GetMute())

    def mikro_umschalten(self):
        m = self._mikro()
        if m is None:
            return None
        stumm = not bool(m.GetMute())
        m.SetMute(stumm, None)
        return not stumm

    def lautstaerke(self):
        """Lautstärke 0..100, None = kein Wiedergabegerät."""
        from pycaw.pycaw import AudioUtilities
        try:
            lautsprecher = AudioUtilities.GetSpeakers()
        except COMError:
            return None
        return round(lautsprecher.EndpointVolume.GetMasterVolumeLevelScalar() * 100)


# --------------------------------------------------------------------------- PC-Werte
class Grafikkarte:
    """Liest Auslastung, Temperatur und Speicher der NVIDIA-Karte über nvml.dll."""

    class _Auslastung(ctypes.Structure):
        _fields_ = [("gpu", ctypes.c_uint), ("speicher", ctypes.c_uint)]

    class _Speicher(ctypes.Structure):
        _fields_ = [("gesamt", ctypes.c_ulonglong), ("frei", ctypes.c_ulonglong), ("belegt", ctypes.c_ulonglong)]

    def __init__(self):
        self.nvml = None
        try:
            self.nvml = ctypes.WinDLL("nvml.dll")
            if self.nvml.nvmlInit_v2() != 0:
                raise OSError("nvmlInit fehlgeschlagen")
            self.geraet = ctypes.c_void_p()
            if self.nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self.geraet)) != 0:
                raise OSError("keine NVIDIA-Karte")
        except OSError as e:
            log.warning("Grafikkarte nicht lesbar: %s", e)
            self.nvml = None

    def werte(self):
        if not self.nvml:
            return -1, -1, -1
        a, s, t = self._Auslastung(), self._Speicher(), ctypes.c_uint()
        last = a.gpu if self.nvml.nvmlDeviceGetUtilizationRates(self.geraet, ctypes.byref(a)) == 0 else -1
        temp = t.value if self.nvml.nvmlDeviceGetTemperature(self.geraet, 0, ctypes.byref(t)) == 0 else -1
        vram = round(s.belegt * 100 / s.gesamt) if self.nvml.nvmlDeviceGetMemoryInfo(
            self.geraet, ctypes.byref(s)) == 0 and s.gesamt else -1
        return last, temp, vram


def cpu_temperatur_hwinfo():
    """CPU-Temperatur aus HWiNFO, falls dort 'Gadget'-Ausgabe für einen CPU-Sensor an ist."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\HWiNFO64\VSB") as k:
            temperaturen, i = [], 0
            while True:
                try:
                    label = str(winreg.QueryValueEx(k, f"Label{i}")[0]).lower()
                    wert = str(winreg.QueryValueEx(k, f"Value{i}")[0])
                    roh = str(winreg.QueryValueEx(k, f"ValueRaw{i}")[0])
                except FileNotFoundError:
                    break
                if "c" in wert.lower() and "°" in wert:
                    temperaturen.append((label, roh))
                i += 1
    except OSError:
        return -1
    for wunsch in ("cpu package", "cpu (tctl", "cpu die", "core max", "cpu"):
        for label, roh in temperaturen:
            if label.startswith(wunsch):
                return round(float(roh.replace(",", ".")))
    return -1


# --------------------------------------------------------------------------- Musik
def app_name(kennung: str) -> str:
    """'SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify' -> 'Spotify', 'chrome.exe' -> 'Chrome' usw."""
    klein = (kennung or "").lower()
    for teil, name in (("spotify", "Spotify"), ("chrome", "Chrome"), ("msedge", "Edge"), ("firefox", "Firefox"),
                       ("zunemusic", "Medienwiedergabe"), ("vlc", "VLC"), ("discord", "Discord")):
        if teil in klein:
            return name
    roh = (kennung or "").split("!")[-1].removesuffix(".exe").split(".")[-1]
    return display_text(roh, 16)


def cover_rgb565(daten: bytes, groesse: int) -> bytes:
    """Bild quadratisch zuschneiden und als RGB565 (little-endian) für LVGL umwandeln."""
    from PIL import Image, ImageOps
    bild = ImageOps.fit(Image.open(io.BytesIO(daten)).convert("RGB"), (groesse, groesse), Image.LANCZOS)
    roh = bild.tobytes()
    aus = bytearray(groesse * groesse * 2)
    for i in range(groesse * groesse):
        r, g, b = roh[3 * i], roh[3 * i + 1], roh[3 * i + 2]
        wert = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        aus[2 * i], aus[2 * i + 1] = wert & 0xFF, wert >> 8
    return bytes(aus)


class Musik:
    """'Jetzt läuft' aus Windows lesen und steuern.

    Windows sammelt, was Musik-Apps melden (Spotify, Browser, Medienwiedergabe ...). Dieselbe Quelle
    nutzt das Lautstärke-Popup von Windows. Läuft in einem eigenen Thread mit asyncio-Schleife.
    """
    COVER = 96
    STUECK = 512

    def __init__(self, app):
        self.app = app
        self.loop = None
        self.manager = None
        self.sperre = None
        self.gesendet = None          # (status, text) der letzten NOW-Zeile
        self.gesendet_pos = (0, 0.0)  # Position und Zeitpunkt der letzten NOW-Zeile
        self.stueck_schluessel = None
        self.cover_termine = []       # wann das Cover (erneut) geholt wird
        self.cover_kennung = None
        # Wird beim Senden eines Covers gehalten; die Kachel-Übertragung wartet darauf (siehe Launcher)
        self.cover_sperre = threading.Lock()

    def starten(self):
        threading.Thread(target=self._laufen, daemon=True).start()

    def neu_senden(self):
        """Nach dem (Wieder-)Verbinden alles noch einmal schicken."""
        self.gesendet = None
        self.cover_kennung = None
        self.cover_termine = [time.time()]

    def steuern(self, was: str) -> bool:
        """'prev', 'toggle' oder 'next' an die aktuelle Wiedergabe. False = nichts läuft."""
        if self.loop is None:
            return False
        return asyncio.run_coroutine_threadsafe(self._steuern(was), self.loop).result(timeout=5)

    # --- intern (alles im Musik-Thread)
    def _laufen(self):
        self.loop = asyncio.new_event_loop()
        self.loop.run_until_complete(self._schleife())

    async def _schleife(self):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
        self.sperre = asyncio.Lock()
        self.manager = await Manager.request_async()
        while self.app.laeuft:
            if self.app.port is not None:
                try:
                    async with self.sperre:
                        await self._abfragen()
                except Exception:
                    log.exception("Musik-Abfrage fehlgeschlagen")
            await asyncio.sleep(1)

    def _sitzung(self):
        if self.manager is None:
            return None
        sitzung = self.manager.get_current_session()
        if sitzung is not None:
            return sitzung
        alle = list(self.manager.get_sessions())
        for s in alle:
            if int(s.get_playback_info().playback_status) == 4:  # PLAYING
                return s
        return alle[0] if alle else None

    @staticmethod
    def _zeiten(sitzung, spielt: bool):
        t = sitzung.get_timeline_properties()
        try:
            dauer = (t.end_time - t.start_time).total_seconds()
            pos = (t.position - t.start_time).total_seconds()
            if spielt:  # Apps melden die Position nur bei Änderungen; seitdem verstrichene Zeit dazu
                seit = (datetime.now(timezone.utc) - t.last_updated_time).total_seconds()
                if 0 < seit < 6 * 3600:
                    pos += seit
        except Exception:
            return 0, 0
        if dauer <= 0:
            return 0, 0
        return int(min(max(pos, 0), dauer)), int(dauer)

    async def _abfragen(self):
        sitzung = self._sitzung()
        if sitzung is None:
            if self.gesendet != ("OFF", "") and not self.app.kacheln_aktiv.is_set():
                self.app.senden("NOW OFF")
                self.app.senden("ART NONE")
                self.gesendet, self.stueck_schluessel, self.cover_kennung = ("OFF", ""), None, None
            return

        props = await sitzung.try_get_media_properties_async()
        status = {4: 2, 5: 1}.get(int(sitzung.get_playback_info().playback_status), 0)
        pos, dauer = self._zeiten(sitzung, status == 2)
        app = app_name(sitzung.source_app_user_model_id)
        titel = display_text(props.title or "", 80) or t(self.app.sprache, "ohne_titel")
        kuenstler = display_text(props.artist or props.album_artist or "", 80)
        text = f"{dauer} {app}|{titel}|{kuenstler}"

        # Das Display zählt die Zeit selbst weiter. Nur senden, wenn sich etwas geändert hat
        # oder die Position mehr als 2 s von der erwarteten abweicht (z. B. vorgespult).
        alt_pos, alt_zeit = self.gesendet_pos
        erwartet = alt_pos + (time.time() - alt_zeit if self.gesendet and self.gesendet[0] == 2 else 0)
        if self.gesendet != (status, text) or abs(pos - erwartet) > 2:
            self.app.senden(f"NOW {status} {pos} {text}")
            self.gesendet, self.gesendet_pos = (status, text), (pos, time.time())

        schluessel = (app, titel, kuenstler)
        if schluessel != self.stueck_schluessel:
            self.stueck_schluessel = schluessel
            jetzt = time.time()
            self.cover_termine = [jetzt, jetzt + 3]  # manche Apps liefern das neue Cover etwas später
        if self.cover_termine and time.time() >= self.cover_termine[0]:
            self.cover_termine.pop(0)
            await self._cover_senden(props)

    async def _cover_senden(self, props):
        if self.app.kacheln_aktiv.is_set():
            return  # der Puffer des Displays gehört der Kachel-Übertragung; danach kommt neu_senden()
        daten = b""
        if props.thumbnail is not None:
            from winrt.windows.storage.streams import InputStreamOptions
            strom = await props.thumbnail.open_read_async()
            try:
                groesse = int(strom.size)
                if 0 < groesse < 5_000_000:
                    puffer = bytearray(groesse)
                    daten = bytes(await strom.read_async(puffer, groesse, InputStreamOptions.READ_AHEAD))
            finally:
                strom.close()
        kennung = hash(daten)
        if kennung == self.cover_kennung:
            return
        try:
            roh = cover_rgb565(daten, self.COVER) if daten else b""
        except Exception as e:
            log.warning("Cover nicht lesbar: %s", e)
            roh = b""
        # Die Sperre hält die Kachel-Übertragung auf, bis das Cover ganz gesendet ist
        # (höchstens etwa eine halbe Sekunde). Nur diese Methode nimmt die Sperre im Musik-Thread.
        with self.cover_sperre:
            if self.app.kacheln_aktiv.is_set():
                return  # Übertragung hat inzwischen begonnen; neu_senden() holt das Cover nach
            self.cover_kennung = kennung
            if not roh:
                self.app.senden("ART NONE")
                return
            for versatz in range(0, len(roh), self.STUECK):
                stueck = base64.b64encode(roh[versatz:versatz + self.STUECK]).decode()
                self.app.senden(f"ART {versatz} {stueck}")
                await asyncio.sleep(0.015)  # dem Display Zeit zum Abholen lassen
            self.app.senden(f"ART END {len(roh)}")

    async def _steuern(self, was: str) -> bool:
        sitzung = self._sitzung()
        if sitzung is None:
            return False
        aktion = {"prev": sitzung.try_skip_previous_async, "next": sitzung.try_skip_next_async,
                  "toggle": sitzung.try_toggle_play_pause_async}.get(was)
        if aktion is None:
            return False
        await aktion()
        await asyncio.sleep(0.3)
        async with self.sperre:  # neuen Zustand gleich zeigen statt erst in einer Sekunde
            self.gesendet = None
            await self._abfragen()
        return True


# --------------------------------------------------------------------------- Verbindung
class Launcher:
    def __init__(self, gelesen: dict):
        cfg, geaendert = config_uebernehmen(gelesen, ORDNER)
        self.cfg = cfg
        if geaendert:  # alte Einstellungen ins neue Format gebracht: gleich sichern
            try:
                config_speichern(cfg, ORDNER / "config.json")
            except OSError:
                log.exception("config.json konnte nicht gesichert werden")
        self.port = None
        self._status = ("status_suche", {})
        self.laeuft = True
        self.befehle = queue.Queue()
        self.antworten = queue.Queue()      # Antwortzeilen TILES.../TILE ... des Displays
        self.display_version = None         # aus HELLO touch-launcher <n>
        self.kachel_status = ""             # Hinweis/Fehler zu den Kacheln (Tray-Menü, Fenster)
        self.kacheln_aktiv = threading.Event()  # gesetzt, solange ein Kachelsatz übertragen wird
        self._kachel_sperre = threading.Lock()  # schützt die zwei Merker unten
        self._kachel_laeuft = False
        self._kachel_nochmal = False
        self._kachel_set_erneut = False
        self.discord_stumm = 0
        self.discord_taub = 0
        self.schreibsperre = threading.Lock()
        self.musik = Musik(self)
        self.hell_gesendet = None
        self._mikro_fehler = None           # zuletzt protokollierter Fehler der Mikrofon-Abfrage
        self._lese_puffer = b""
        self._letzte_minute = ""

    @property
    def sprache(self) -> str:
        return self.cfg.get("sprache", "de")

    @property
    def status(self) -> str:
        """Verbindungsstatus für das Tray-Menü, in der gewählten Sprache."""
        schluessel, werte = self._status
        return t(self.sprache, schluessel, **werte)

    # --- senden / empfangen
    def senden(self, zeile: str):
        p = self.port
        if p is None:
            return
        try:
            with self.schreibsperre:
                p.write((zeile + "\n").encode("utf-8", "replace"))
        except serial.SerialException as e:
            log.warning("Senden fehlgeschlagen: %s", e)
            self._trennen()

    def _trennen(self):
        p, self.port = self.port, None
        if p is not None:
            try:
                p.close()
            except Exception:
                pass
            self._status = ("status_getrennt", {})
            log.info("Verbindung getrennt")

    def _port_finden(self):
        wunsch = self.cfg.get("port", "auto")
        if wunsch and wunsch != "auto":
            return [wunsch]
        return [p.device for p in serial.tools.list_ports.comports() if p.vid == ESPRESSIF_VID]

    def _verbinden(self) -> bool:
        for name in self._port_finden():
            try:
                p = serial.Serial()
                p.port, p.baudrate, p.timeout = name, 115200, 0.2
                p.dtr = False  # sonst kann der ESP32-S3 in den Download-Modus springen
                p.rts = False
                p.open()
            except serial.SerialException as e:
                log.info("%s nicht offen: %s", name, e)
                continue
            try:
                if self._handschlag(p, name):
                    return True
            except (serial.SerialException, OSError) as e:  # z. B. Stecker gezogen, PC wacht auf
                log.info("%s: Verbindung beim Nachfragen verloren: %s", name, e)
            try:
                p.close()
            except Exception:
                pass
        return False

    def _handschlag(self, p, name) -> bool:
        """Fragt 'HELLO?' und wartet auf die Kennung. Das Board startet beim Öffnen evtl. neu,
        darum ein paar Mal nachfragen."""
        p.reset_input_buffer()  # alte, liegengebliebene Zeilen des Displays nicht ausführen
        ende = time.time() + 6
        puffer = b""
        while time.time() < ende:
            p.write(b"HELLO?\n")
            stopp = time.time() + 1
            while time.time() < stopp:
                puffer += p.read(256)
                start = puffer.find(KENNUNG.encode())
                if start >= 0 and b"\n" in puffer[start:]:  # ganze Zeile, damit die Version dabei ist
                    self.display_version = kachelsatz.display_version(puffer[start:])
                    self.port = p
                    self._status = ("status_verbunden", {"port": name})
                    log.info("Display gefunden an %s (Version %s)", name, self.display_version)
                    return True
        return False

    def lesen_schleife(self):
        while self.laeuft:
            if not sicher_ausfuehren(self._lesen_runde, "Lesen vom Display"):
                self._trennen()
                time.sleep(1)

    def _lesen_runde(self):
        if self.port is None:
            if not self._verbinden():
                self._status = ("status_suche", {})
                time.sleep(3)
                return
            self._lese_puffer = b""  # halbe Zeile einer früheren Verbindung verwerfen
            self.befehle.put(("SYNC", ""))
        try:
            daten = self.port.read(256)
        except (serial.SerialException, AttributeError, TypeError):
            self._trennen()
            return
        self._lese_puffer += daten
        while b"\n" in self._lese_puffer:
            zeile, self._lese_puffer = self._lese_puffer.split(b"\n", 1)
            zeile = zeile.decode("utf-8", errors="replace").strip()
            if not zeile:
                continue
            if zeile.startswith("TILES") or zeile.startswith("TILE "):
                self.antworten.put(zeile)  # Quittungen der Kachel-Übertragung
            else:
                befehl, _, rest = zeile.partition(" ")
                self.befehle.put((befehl, rest))

    # --- Befehle ausführen (eigener Thread wegen COM/Audio)
    def befehl_schleife(self):
        audio = Audio()
        while self.laeuft:
            try:
                befehl, rest = self.befehle.get(timeout=2)
            except queue.Empty:
                befehl, rest = "MICCHECK", ""
            try:
                self._ausfuehren(audio, befehl, rest)
            except Exception as e:
                log.exception("Fehler bei %s %s", befehl, rest)
                self.senden(f"ERR {type(e).__name__}")

    def _ausfuehren(self, audio, befehl, rest):
        if befehl == "LAUNCH":
            self._starten(rest)
        elif befehl == "KEY":
            tasten(rest)
            if rest in ("volup", "voldown"):
                time.sleep(0.05)
                lautstaerke = audio.lautstaerke()
                if lautstaerke is not None:
                    self.senden(f"VOL {lautstaerke}")
        elif befehl == "MIC":
            an = audio.mikro_umschalten()
            self.senden("MIC -1" if an is None else f"MIC {int(an)}")
        elif befehl == "MEDIA":
            if not self.musik.steuern(rest):  # nichts läuft: Medientaste startet die zuletzt genutzte App
                tasten({"prev": "prev", "next": "next"}.get(rest, "playpause"))
        elif befehl == "DISCORD":
            kuerzel = self.cfg.get("discord", {})
            if rest == "mute":
                tasten(kuerzel.get("stumm", "ctrl+alt+shift+m"))
                self.discord_stumm ^= 1
            elif rest == "deafen":
                tasten(kuerzel.get("taub", "ctrl+alt+shift+d"))
                self.discord_taub ^= 1
            self.senden(f"DISCORD {self.discord_stumm} {self.discord_taub}")
        elif befehl == "SET":
            self._kacheln_starten(rest, erzwingen=False)
        elif befehl in ("MICCHECK", "SYNC", "HELLO"):
            if befehl == "HELLO":  # das Display kann während der Laufzeit neu geflasht worden sein
                version = kachelsatz.display_version(f"HELLO {rest}")
                if version is not None:
                    self.display_version = version
            self._mikro_melden(audio)
            if befehl != "MICCHECK":
                self.senden(time.strftime("TIME %H:%M"))
                self.senden(f"DISCORD {self.discord_stumm} {self.discord_taub}")
                self.hell_gesendet = None
                self.musik.neu_senden()
                self._display_einrichten()

    def _mikro_melden(self, audio):
        """Mikrofon-Zustand ans Display. Scheitert die Abfrage, zeigt es 'kein Mikrofon'; derselbe
        Fehler kommt nur einmal ins Protokoll (die Abfrage läuft alle 2 Sekunden)."""
        try:
            an = audio.mikro_an()
            self._mikro_fehler = None
        except Exception as e:
            an = None
            text = f"{type(e).__name__}: {e}"
            if text != self._mikro_fehler:
                self._mikro_fehler = text
                log.warning("Mikrofon nicht abfragbar: %s", text, exc_info=True)
        self.senden("MIC -1" if an is None else f"MIC {int(an)}")

    def _starten(self, kachel_id):
        kachel = next((k for k in self.cfg.get("kacheln", []) if k.get("id") == kachel_id), None)
        if kachel is None:
            self.senden("ERR " + t(self.sprache, "err_unbekannt", name=display_text(kachel_id, 40)))
            return
        name = display_text(kachel.get("name", kachel_id), 24)
        aktion = kachelsatz.start_aktion(kachel, schema_registriert, os.path.exists)
        if aktion is None:
            self.senden("ERR " + t(self.sprache, "err_unbekannt", name=display_text(kachel_id, 40)))
            return
        art, ziel = aktion
        if art == "fehlt":
            log.warning("Datei nicht gefunden: %s (%s)", ziel, name)
            self.senden("ERR " + t(self.sprache, "nicht_gefunden", name=name))
            return
        log.info("Starte %s (%s)", name, ziel)
        if art == "explorer":
            subprocess.Popen(["explorer.exe", ziel], creationflags=OHNE_FENSTER)
        elif kachel.get("art") == "datei":
            # im eigenen Ordner starten: manche Programme suchen ihre Dateien neben sich
            os.startfile(ziel, cwd=os.path.dirname(ziel) or None)
        else:
            os.startfile(ziel)
        self.senden("MSG " + t(self.sprache, "starte", name=name))

    # --- Kacheln ans Display
    def _display_einrichten(self):
        """Sprache, Kürzel und Abgleich des Kachelsatzes (nur Display-Programm ab Version 2)."""
        if (self.display_version or 0) < 2:
            self.kachel_status = t(self.sprache, "display_zu_alt")
            return
        if self.kachel_status == t(self.sprache, "display_zu_alt"):
            self.kachel_status = ""
        self.senden(f"LANG {self.sprache}")
        discord = self.cfg.get("discord", {})
        self.senden("KEYS " + kuerzel_anzeige(discord.get("stumm", "ctrl+alt+shift+m"), self.sprache) + "|"
                    + kuerzel_anzeige(discord.get("taub", "ctrl+alt+shift+d"), self.sprache))
        self.senden("SET?")

    def kacheln_uebertragen(self) -> None:
        """Kachelsatz in einem eigenen Thread ans Display schicken (höchstens einer gleichzeitig)."""
        self._kacheln_starten(None, erzwingen=True)

    def config_neu(self, cfg: dict) -> None:
        """Gespeicherte Einstellungen übernehmen (Sprache, Kürzel, Kacheln) und übertragen."""
        self.cfg = cfg
        self.hell_gesendet = None
        if (self.display_version or 0) >= 2 and self.port is not None:
            self.senden(f"LANG {self.sprache}")
            discord = cfg.get("discord", {})
            self.senden("KEYS " + kuerzel_anzeige(discord.get("stumm", "ctrl+alt+shift+m"), self.sprache) + "|"
                        + kuerzel_anzeige(discord.get("taub", "ctrl+alt+shift+d"), self.sprache))
        self.kacheln_uebertragen()

    def _kacheln_starten(self, set_rest, erzwingen: bool) -> None:
        """Startet den Übertragungs-Thread. set_rest = Rest der Antwort 'SET ...' (None = immer senden)."""
        grund = kachelsatz.hinweis_schluessel(self.display_version, self.port is not None)
        if grund:
            self.kachel_status = t(self.sprache, grund)
            return
        with self._kachel_sperre:
            if self._kachel_laeuft:
                if erzwingen:
                    self._kachel_nochmal = True  # Einstellungen haben sich währenddessen geändert
                else:
                    self._kachel_set_erneut = True  # SET-Antwort kam mitten in der Übertragung
                return
            self._kachel_laeuft = True
        try:
            threading.Thread(target=self._kachel_arbeit, args=(set_rest,), daemon=True).start()
        except BaseException:
            with self._kachel_sperre:
                self._kachel_laeuft = False
            raise

    def _kachel_arbeit(self, set_rest) -> None:
        """Thread-Rumpf: Durchläufe, bis nichts mehr nachgefragt wurde; die Merker werden immer gelöscht."""
        try:
            while True:
                self._kachel_durchlauf(set_rest)
                with self._kachel_sperre:
                    if not self._kachel_nochmal:
                        self._kachel_laeuft = False
                        erneut, self._kachel_set_erneut = self._kachel_set_erneut, False
                        break
                    self._kachel_nochmal = False
                set_rest = None
            if erneut and self.port is not None and (self.display_version or 0) >= 2:
                self.senden("SET?")  # frische Antwort holen, die während der Übertragung verworfen wurde
        except BaseException:
            log.exception("Kachel-Thread abgebrochen")
            self.kachel_status = t(self.sprache, "uebertragung_fehler", grund="intern")
            with self._kachel_sperre:
                self._kachel_laeuft = False
                self._kachel_nochmal = False
                self._kachel_set_erneut = False

    def _kachel_durchlauf(self, set_rest) -> None:
        sprache = self.sprache
        aktiv = False
        self.kachel_status = t(sprache, "uebertraegt")  # bis das Ergebnis feststeht
        try:
            satz = kachelsatz.satz_bauen(self.cfg, ORDNER)
            crc = satz_crc(satz)
            if set_rest is not None and not kachelsatz.satz_neu_noetig(set_rest, crc):
                log.info("Display hat den aktuellen Kachelsatz (%08x)", crc)
                self.kachel_status = t(sprache, "gesendet")
                return
            self.kacheln_aktiv.set()
            aktiv = True
            with self.musik.cover_sperre:  # ein gerade laufendes Cover noch zu Ende lassen
                pass
            log.info("Übertrage %d Kacheln (%08x)", len(satz), crc)
            ok, info = KachelSender(self.senden, self.antworten).senden_satz(satz)
            if ok:
                self.kachel_status = t(sprache, "gesendet")
                self.senden("MSG " + t(sprache, "kacheln_neu"))
                log.info("Kacheln übertragen (%s)", info)
            else:
                log.warning("Kachel-Übertragung fehlgeschlagen: %s", info)
                self.kachel_status = t(sprache, "uebertragung_fehler", grund=info)
        except Exception as e:
            log.exception("Kachel-Übertragung fehlgeschlagen")
            self.kachel_status = t(sprache, "uebertragung_fehler", grund=type(e).__name__)
        finally:
            if aktiv:
                self.kacheln_aktiv.clear()
                self.musik.neu_senden()  # das während der Übertragung aufgeschobene Cover nachholen

    def icons_nachholen(self) -> None:
        """Beim Start: fehlende Roh-Icons holen (vorhandene bleiben unberührt) und danach neu abgleichen."""
        def arbeit():
            geholt = False
            for k in list(self.cfg.get("kacheln", [])):
                try:
                    if not (ORDNER / "icons" / (k["id"] + ".png")).is_file():
                        roh_icon_holen(k, ORDNER)
                        geholt = True
                except Exception:
                    log.exception("Icon für %s nicht geholt", k.get("id"))
            if geholt and (self.display_version or 0) >= 2 and self.port is not None:
                self.senden("SET?")  # Abgleich: die Antwort SET stößt bei Abweichung die Übertragung an
        threading.Thread(target=arbeit, daemon=True).start()

    def kacheln_fenster(self) -> None:
        """Fenster 'Kacheln einrichten' öffnen bzw. nach vorne holen (läuft in eigenem Thread)."""
        import fenster
        fenster.oeffnen(self)

    # --- regelmäßige Werte
    def werte_schleife(self):
        gpu = Grafikkarte()
        psutil.cpu_percent(None)
        while self.laeuft:
            if self.port is not None:
                self._werte_runde(gpu)
            time.sleep(2)

    def _werte_runde(self, gpu):
        # Einzeln abgesichert: z. B. eine von Hand falsch eingetragene Helligkeit hält die Uhr nicht an.
        sicher_ausfuehren(self._helligkeit_senden, "Helligkeit")
        sicher_ausfuehren(self._uhrzeit_senden, "Uhrzeit")
        sicher_ausfuehren(lambda: self._pc_werte_senden(gpu), "PC-Werte")

    def _helligkeit_senden(self):
        hell = helligkeit_waehlen(self.cfg, time.localtime(), pc_gesperrt())
        if hell != self.hell_gesendet:
            self.senden(f"BRI {hell}")
            self.hell_gesendet = hell

    def _uhrzeit_senden(self):
        minute = time.strftime("%H:%M")
        if minute != self._letzte_minute or int(time.time()) % 30 == 0:
            self.senden(f"TIME {minute}")
            self._letzte_minute = minute

    def _pc_werte_senden(self, gpu):
        last, temp, vram = gpu.werte()
        self.senden(f"PC {round(psutil.cpu_percent(None))} {round(psutil.virtual_memory().percent)} "
                    f"{last} {temp} {vram} {cpu_temperatur_hwinfo()}")


# --------------------------------------------------------------------------- Infobereich
def symbolbild():
    from PIL import Image, ImageDraw
    bild = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(bild)
    d.rounded_rectangle((2, 2, 62, 62), radius=12, fill=(74, 140, 255, 255))
    for i in range(3):
        for j in range(3):
            d.rounded_rectangle((12 + i * 15, 12 + j * 15, 22 + i * 15, 22 + j * 15), radius=3, fill="white")
    return bild


def nur_einmal_starten():
    ctypes.windll.kernel32.CreateMutexW(None, False, "TouchLauncherPC")
    if ctypes.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        sys.exit(0)


def main():
    protokoll_einrichten(ORDNER / "touch_launcher.log")
    try:
        nur_einmal_starten()
        laufen()
    except Exception as e:  # ohne Konsole sähe sonst niemand, warum die App nicht da ist
        log.exception("Touch-Launcher beendet sich wegen eines Fehlers")
        meldung_zeigen(startfehler_text(e, ORDNER))


def laufen():
    app = Launcher(config_laden())
    log.info("Gestartet")
    for ziel in (app.lesen_schleife, app.befehl_schleife, app.werte_schleife):
        threading.Thread(target=ziel, daemon=True).start()
    app.musik.starten()
    app.icons_nachholen()

    import pystray

    def beenden(symbol, _):
        app.laeuft = False
        symbol.stop()

    menue = pystray.Menu(
        pystray.MenuItem(lambda _: app.status, None, enabled=False),
        pystray.MenuItem(lambda _: app.kachel_status, None, enabled=False,
                         visible=lambda _: bool(app.kachel_status)),
        pystray.MenuItem(lambda _: t(app.sprache, "menue_kacheln"), lambda: app.kacheln_fenster()),
        pystray.MenuItem(lambda _: t(app.sprache, "menue_protokoll"),
                         lambda: os.startfile(ORDNER / "touch_launcher.log")),
        pystray.MenuItem(lambda _: t(app.sprache, "menue_beenden"), beenden),
    )
    pystray.Icon("touch_launcher", symbolbild(), "Touch-Launcher", menue).run()


if __name__ == "__main__":
    main()
