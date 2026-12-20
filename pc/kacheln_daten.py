"""Kachel-Datenmodell: Kennungen, Übernahme der alten config.json, Prüfung, Speichern.

Eine Kachel ist ein dict mit
  id, name, art ("programm" | "adresse" | "datei"), ziel, ausweich,
  icon ("auto" | "bild"), hintergrund_weg (bool).
Das Roh-Icon liegt immer unter <ordner>/icons/<id>.png.
"""
import copy
import json
import os
import re
import shutil
from pathlib import Path

import texte

KACHEL_MAX = 12
NAME_MAX = 24
KENNUNG_MAX = 16
ARTEN = ("programm", "adresse", "datei")
# Nur bei diesen Kacheln wurde früher der Hintergrund des Icons entfernt ("Hintergrund entfernen").
PUR_ALT = {"discord", "whatsapp", "claude"}

CONFIG_VERSION = 2
_UMLAUTE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def adresse_schema(ziel: str):
    """'spotify:' -> 'spotify', 'https://...' -> 'https'; Pfade wie 'C:\\...' und App-IDs -> None."""
    kopf, trenner, _ = ziel.partition(":")
    if trenner and len(kopf) > 1 and kopf.replace("-", "").replace("+", "").replace(".", "").isalnum():
        return kopf.lower()
    return None


def ziel_bereinigen(art: str, ziel: str) -> str:
    """Leerzeichen weg; bei Dateien auch Anführungszeichen außen herum ("Als Pfad kopieren" in Windows 11)."""
    ziel = (ziel or "").strip()
    if art == "datei" and len(ziel) >= 2 and ziel[0] == ziel[-1] == '"':
        ziel = ziel[1:-1].strip()
    return ziel


def neue_kennung(name: str, vorhandene: set) -> str:
    """Kennung aus dem Namen: nur [a-z0-9-], höchstens 16 Zeichen, nicht in `vorhandene`."""
    text = name.lower().translate(_UMLAUTE)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    basis = text[:KENNUNG_MAX].strip("-") or "kachel"
    kennung, zaehler = basis, 1
    while kennung in vorhandene:
        zaehler += 1
        endung = f"-{zaehler}"
        kennung = basis[:KENNUNG_MAX - len(endung)].rstrip("-") + endung
    return kennung


def _alte_kachel_uebernehmen(alt: dict, ordner: Path) -> dict:
    ziel = alt["startmenue"]
    ausweich = alt.get("ersatz", "")
    kennung = alt["id"]
    quelle = ordner / "icons" / "alt" / f"{kennung}.png"
    ziel_datei = ordner / "icons" / f"{kennung}.png"
    if quelle.is_file():
        if not ziel_datei.exists():
            ziel_datei.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(quelle, ziel_datei)
        eigenes_icon = True
    else:
        eigenes_icon = False
    return {
        "id": kennung,
        "name": alt["name"],
        "art": "adresse" if adresse_schema(ziel) else "programm",
        "ziel": ziel,
        "ausweich": ausweich,
        "icon": "bild" if eigenes_icon else "auto",
        "hintergrund_weg": eigenes_icon and kennung in PUR_ALT,
    }


def config_uebernehmen(cfg: dict, ordner: Path):
    """Alte Kacheln (Schlüssel 'startmenue') ins neue Format bringen.

    Gibt (neue config, geändert) zurück; die übergebene config bleibt unverändert.
    """
    neu = copy.deepcopy(cfg)
    if "kacheln" in neu:
        neu["kacheln"] = [_alte_kachel_uebernehmen(k, ordner) if "startmenue" in k else k
                          for k in neu["kacheln"]]
    neu.setdefault("version", CONFIG_VERSION)
    neu.setdefault("sprache", "de")
    return neu, neu != cfg


def kachel_pruefen(k: dict, sprache: str) -> list:
    """Fehlertexte für eine Kachel; leere Liste = gültig."""
    fehler = []
    name = k.get("name", "").strip()
    if not name:
        fehler.append(texte.t(sprache, "fehler_name_leer"))
    elif len(name) > NAME_MAX:
        fehler.append(texte.t(sprache, "fehler_name_lang", max=NAME_MAX))
    elif texte.display_text(name, NAME_MAX) == "":
        fehler.append(texte.t(sprache, "fehler_name_display"))
    ziel = k.get("ziel", "").strip()
    if not ziel:
        fehler.append(texte.t(sprache, "fehler_ziel_leer"))
    elif k.get("art") == "adresse" and adresse_schema(ziel) is None:
        fehler.append(texte.t(sprache, "fehler_adresse"))
    return fehler


def satz_pruefen(kacheln: list, sprache: str) -> list:
    """Fehlertexte für den ganzen Kachelsatz (Anzahl und jede einzelne Kachel)."""
    fehler = []
    if len(kacheln) > KACHEL_MAX:
        fehler.append(texte.t(sprache, "fehler_zu_viele", max=KACHEL_MAX))
    for k in kacheln:
        fehler.extend(kachel_pruefen(k, sprache))
    return fehler


def config_speichern(cfg: dict, datei: Path) -> None:
    """Erst in eine .tmp-Datei schreiben, dann ersetzen: ein Abbruch lässt die alte Datei heil."""
    datei = Path(datei)
    tmp = datei.with_name(datei.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())  # wirklich auf der Platte, bevor die alte Datei ersetzt wird
        os.replace(tmp, datei)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
