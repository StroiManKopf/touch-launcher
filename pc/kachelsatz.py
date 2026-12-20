"""Entscheidungslogik rund um den Kachelsatz (ohne Port, ohne Windows-Zustand).

Reine Funktionen, damit sie ohne Display und ohne Registry testbar sind:
Display-Version aus der Antwort, Kachelsatz bauen, Abgleich mit dem Display,
Startart je Kachel.
"""
import re
from pathlib import Path

import kacheln_daten
import symbol3d
import texte
from PIL import Image

_VERSION = re.compile(rb"HELLO touch-launcher(?: (\d+))?")


def display_version(antwort):
    """'... HELLO touch-launcher 2' -> 2; ohne Zahl (altes Programm) -> 1; ohne Kennung -> None."""
    if isinstance(antwort, str):
        antwort = antwort.encode("utf-8", "replace")
    treffer = _VERSION.search(antwort)
    if treffer is None:
        return None
    return int(treffer.group(1)) if treffer.group(1) else 1


def satz_bauen(cfg, ordner):
    """Liste aus (kennung, display_name, icon_bytes) für alle Kacheln der config."""
    ordner = Path(ordner)
    satz = []
    for k in cfg.get("kacheln", []):
        datei = ordner / "icons" / (k["id"] + ".png")
        try:
            with Image.open(datei) as bild:
                roh = bild.convert("RGBA")
        except (OSError, ValueError):
            roh = symbol3d.globus()
        icon = symbol3d.rgb565_alpha(symbol3d.symbol_3d(roh, bool(k.get("hintergrund_weg"))))
        satz.append((k["id"], texte.display_text(k["name"], kacheln_daten.NAME_MAX), icon))
    return satz


def hinweis_schluessel(version, port_offen):
    """Warum können keine Kacheln gesendet werden? -> Textschlüssel oder None (geht).

    Ohne Verbindung oder ohne bekannte Version: "nicht_verbunden";
    nur eine bekannte Version unter 2 ist "display_zu_alt"."""
    if not port_offen or version is None:
        return "nicht_verbunden"
    if version < 2:
        return "display_zu_alt"
    return None


def satz_neu_noetig(set_antwort, lokale_crc):
    """Braucht das Display einen neuen Satz? `set_antwort` = Rest der Zeile 'SET <crc>' / 'SET NONE'."""
    text = (set_antwort or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{8}", text):
        return True  # NONE oder Unlesbares zählt als anders
    return text != f"{lokale_crc:08x}"


def start_aktion(kachel, schema_registriert, datei_existiert):
    """Was ist für die Kachel zu tun? -> (aktion, ziel) oder None.

    aktion: "explorer" (App aus dem Startmenü), "startfile" (Adresse/Datei öffnen),
    "fehlt" (Datei nicht vorhanden). `schema_registriert(schema)` und
    `datei_existiert(pfad)` werden übergeben, damit Tests kein Windows brauchen."""
    art, ziel = kachel.get("art"), kachel.get("ziel", "")
    if art == "programm":
        return "explorer", "shell:AppsFolder\\" + ziel
    if art == "adresse":
        schema = kacheln_daten.adresse_schema(ziel)
        ausweich = kachel.get("ausweich")
        if schema and ausweich and not schema_registriert(schema):
            ziel = ausweich  # z. B. Spotify-Webplayer, solange die App fehlt
        return "startfile", ziel
    if art == "datei":
        ziel = kacheln_daten.ziel_bereinigen(art, ziel)
        return ("startfile", ziel) if datei_existiert(ziel) else ("fehlt", ziel)
    return None
