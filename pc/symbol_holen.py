"""Roh-Icons beschaffen: Startmenü-Apps, Windows-Symbole, Webseiten-Symbole.

`roh_icon_holen` schreibt `icons/<id>.png` (die Quelle, noch ohne 3D-Look) und fällt bei
jedem Fehler auf den Globus zurück; Netz- und PowerShell-Fehler werden nie nach außen gereicht.
"""
import io
import json
import logging
import subprocess
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

from PIL import Image

import kacheln_daten
import symbol3d

_LOG = logging.getLogger("touch_launcher")
_SKRIPT = Path(__file__).resolve().parent / "symbol_holen.ps1"
_KEIN_FENSTER = 0x08000000
_USER_AGENT = "TouchLauncher"
_ZEITLIMIT_WEB = 5
_ZEITLIMIT_PS = 20
_MIN_PIXEL = 16
_MAX_BYTES = 2_000_000


def apps_aus_json(text: str) -> list:
    """JSON von `ConvertTo-Json` (Liste oder einzelnes Objekt) -> [(Name, AppID)], nach Name sortiert."""
    if not text.strip():
        return []
    daten = json.loads(text)
    if isinstance(daten, dict):
        daten = [daten]
    apps = [(str(a["Name"]), str(a["AppID"])) for a in daten if a.get("Name") and a.get("AppID")]
    return sorted(apps, key=lambda a: a[0].lower())


def _powershell(argumente: list, zeitlimit: int):
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", *argumente],
        capture_output=True, timeout=zeitlimit, creationflags=_KEIN_FENSTER)


def startmenue_apps() -> list:
    """Alle Startmenü-Apps als [(Name, AppID)]; bei Fehler leer."""
    try:
        erg = _powershell(
            ["-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
             "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"], _ZEITLIMIT_PS)
        return apps_aus_json(erg.stdout.decode("utf-8", "replace"))
    except (OSError, subprocess.SubprocessError, ValueError) as fehler:
        _LOG.warning("Startmenü-Liste nicht lesbar: %s", fehler)
        return []


def shell_symbol(parsing_name: str, datei: Path) -> bool:
    """Windows-Symbol von App (`shell:AppsFolder\\<AppID>`), Datei oder Ordner als PNG speichern."""
    datei = Path(datei)
    try:
        erg = _powershell(["-File", str(_SKRIPT), "-Name", parsing_name, "-Datei", str(datei)],
                          _ZEITLIMIT_PS)
    except (OSError, subprocess.SubprocessError) as fehler:
        _LOG.warning("Symbol von %s nicht lesbar: %s", parsing_name, fehler)
        return False
    return erg.returncode == 0 and datei.is_file()


class _LinkSammler(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []  # (apple?, href)

    def handle_starttag(self, tag, attrs):
        if tag != "link":
            return
        a = dict(attrs)
        arten = (a.get("rel") or "").lower().split()
        if a.get("href") and ("icon" in arten or "apple-touch-icon" in arten):
            self.links.append(("apple-touch-icon" in arten, a["href"]))


def _host(url: str) -> str:
    name = (urlparse(url).hostname or "").lower()
    return name[4:] if name.startswith("www.") else name


def symbol_links(html: str, seite: str) -> list:
    """Icon-Adressen der Seite (nur gleicher Host, ohne .svg); apple-touch-icon zuerst, zuletzt /favicon.ico."""
    sammler = _LinkSammler()
    try:
        sammler.feed(html)
    except Exception:  # defektes HTML darf nie stören
        pass
    apple = [h for a, h in sammler.links if a]
    uebrige = [h for a, h in sammler.links if not a]
    kandidaten = [urljoin(seite, h) for h in apple + uebrige]
    kandidaten.append(urljoin(seite, "/favicon.ico"))
    erg = []
    for url in kandidaten:
        if urlparse(url).scheme not in ("http", "https"):
            continue
        if _host(url) != _host(seite) or urlparse(url).path.lower().endswith(".svg"):
            continue
        if url not in erg:
            erg.append(url)
    return erg


def _laden(url: str) -> bytes:
    anfrage = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(anfrage, timeout=_ZEITLIMIT_WEB) as antwort:
        return antwort.read(_MAX_BYTES)


def webseiten_symbol(url: str):
    """Eigenes Symbol der Seite als RGBA-Bild (mind. 16 px) oder None."""
    try:
        html = _laden(url).decode("utf-8", "replace")
    except (OSError, ValueError) as fehler:
        _LOG.info("Webseite %s nicht erreichbar: %s", url, fehler)
        return None
    for link in symbol_links(html, url):
        try:
            with Image.open(io.BytesIO(_laden(link))) as bild:
                bild.load()
                if min(bild.size) >= _MIN_PIXEL:
                    return bild.convert("RGBA")
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
    return None


def _symbol_von_art(k: dict, ordner: Path):
    art, ziel = k.get("art"), k.get("ziel", "")
    if art == "programm":
        parsing = "shell:AppsFolder\\" + ziel
    elif art == "datei":
        parsing = kacheln_daten.ziel_bereinigen(art, ziel)  # ältere Kacheln: Pfad noch in Anführungszeichen
    elif art == "adresse" and kacheln_daten.adresse_schema(ziel) in ("http", "https"):
        return webseiten_symbol(ziel)
    else:
        return None
    zwischen = ordner / "icons" / (k["id"] + ".tmp.png")
    try:
        if shell_symbol(parsing, zwischen):
            with Image.open(zwischen) as bild:
                return bild.convert("RGBA")
    except (OSError, ValueError) as fehler:
        _LOG.warning("Symbol für %s nicht lesbar: %s", k["id"], fehler)
    finally:
        zwischen.unlink(missing_ok=True)
    return None


def roh_icon_holen(k: dict, ordner: Path) -> Path:
    """Schreibt `<ordner>/icons/<id>.png` und gibt den Pfad zurück (Ersatz: Globus).

    `icon "bild"` mit vorhandener Datei bleibt unberührt."""
    ordner = Path(ordner)
    ziel = ordner / "icons" / (k["id"] + ".png")
    if k.get("icon") == "bild" and ziel.is_file():
        return ziel
    ziel.parent.mkdir(parents=True, exist_ok=True)
    try:
        bild = _symbol_von_art(k, ordner)
    except Exception as fehler:  # nie nach außen reichen
        _LOG.warning("Roh-Icon für %s fehlgeschlagen: %s", k.get("id"), fehler)
        bild = None
    (bild or symbol3d.globus()).save(ziel, "PNG")
    return ziel
