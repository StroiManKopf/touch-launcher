"""Texte (Deutsch/Englisch), display-sicherer Text und Kürzel-Anzeige.

Aufbau: TEXTE = {"de": {...}, "en": {...}}; beide Sprachen haben dieselben
Schlüssel. Weitere Texte (Fenster) einfach in beiden Wörterbüchern ergänzen.
"""
import re
import unicodedata

STANDARD_SPRACHE = "de"

TEXTE = {
    "de": {
        # Prüffehler beim Einrichten einer Kachel
        "fehler_name_leer": "Bitte einen Namen eingeben.",
        "fehler_name_lang": "Der Name ist zu lang (höchstens {max} Zeichen).",
        "fehler_name_display": "Der Name enthält nur Zeichen, die das Display nicht anzeigen kann.",
        "fehler_ziel_leer": "Bitte ein Ziel angeben.",
        "fehler_adresse": "Die Adresse ist ungültig. Beispiel: https://www.youtube.com",
        "fehler_zu_viele": "Es sind höchstens {max} Kacheln möglich.",
        # Status
        "display_zu_alt": "Das Display hat ein altes Programm und unterstützt keine eigenen Kacheln.",
        "nicht_verbunden": "Display nicht verbunden – die Kacheln werden beim nächsten Verbinden übertragen.",
        "uebertraegt": "Kacheln werden übertragen …",
        "status_suche": "Suche Display ...",
        "status_getrennt": "Display getrennt",
        "status_verbunden": "Verbunden ({port})",
        "ohne_titel": "(ohne Titel)",
        "err_unbekannt": "Unbekannt: {name}",
        "gesendet": "Kacheln gesendet.",
        "uebertragung_fehler": "Kacheln konnten nicht übertragen werden ({grund}).",
        # Meldungen
        "starte": "Starte {name}",
        "kacheln_neu": "Kacheln aktualisiert",
        "nicht_gefunden": "Nicht gefunden: {name}",
        # Tray-Menü
        "menue_kacheln": "Kacheln einrichten …",
        "menue_protokoll": "Protokoll öffnen",
        "menue_beenden": "Beenden",
        # Fenster "Kacheln einrichten"
        "fenster_titel": "Kacheln einrichten",
        "reiter_kacheln": "Kacheln",
        "reiter_allgemein": "Allgemein",
        "knopf_hinzu": "Hinzufügen",
        "knopf_loeschen": "Löschen",
        "knopf_hoch": "Hoch",
        "knopf_runter": "Runter",
        "knopf_speichern": "Speichern",
        "knopf_schliessen": "Schließen",
        "spalte_name": "Name",
        "spalte_ziel": "Öffnet",
        "ohne_name": "(ohne Name)",
        "leer_hinweis": "Wähle links eine Kachel aus oder füge eine neue hinzu.",
        "feld_name": "Name:",
        "feld_aktion": "Aktion:",
        "art_programm": "Programm",
        "art_adresse": "Adresse",
        "art_datei": "Datei oder Ordner",
        "feld_suche": "Suchen:",
        "apps_laden": "Programme werden geladen …",
        "apps_keine": "Keine Programme gefunden.",
        "programm_gewaehlt": "Gewählt: {name}",
        "programm_keins": "Noch kein Programm gewählt.",
        "feld_adresse": "Adresse:",
        "feld_ausweich": "Ausweich-Adresse (optional):",
        "feld_datei": "Datei oder Ordner:",
        "knopf_datei": "Datei …",
        "knopf_ordner": "Ordner …",
        "gruppe_symbol": "Symbol",
        "icon_auto": "Automatisch",
        "icon_bild": "Eigenes Bild",
        "knopf_bild": "Bild wählen …",
        "haken_hintergrund": "Hintergrund entfernen",
        "bild_dateien": "Bilder",
        "gruppe_discord": "Discord-Tastenkürzel",
        "feld_stumm": "Mikrofon stumm:",
        "feld_taub": "Ton aus (taub):",
        "gruppe_hell": "Helligkeit des Displays",
        "feld_tag": "Tag (0 bis 100):",
        "feld_nacht": "Nacht (0 bis 100):",
        "feld_nacht_von": "Nacht von (HH:MM):",
        "feld_nacht_bis": "Nacht bis (HH:MM):",
        "haken_gesperrt": "Display aus, wenn der PC gesperrt ist",
        "feld_sprache": "Sprache:",
        "fehler_helligkeit": "Die Helligkeit muss eine ganze Zahl von 0 bis 100 sein.",
        "fehler_zeit": "Die Uhrzeit muss die Form HH:MM haben, zum Beispiel 22:00.",
        "fehler_kuerzel": "Bitte beide Tastenkürzel eintragen.",
        "fehler_kuerzel_ungueltig": "Das Tastenkürzel „{feld}“ ist ungültig. Erlaubt sind Strg, Alt, Umschalt, Win, ein Buchstabe, eine Ziffer oder F1 bis F24, zum Beispiel Strg+Alt+Umschalt+M.",
        "frage_titel": "Ungespeicherte Änderungen",
        "frage_ungespeichert": "Es gibt Änderungen, die noch nicht gespeichert sind.\n\nJa: speichern und schließen\nNein: verwerfen und schließen\nAbbrechen: im Fenster bleiben",
        "fehler_bild_waehlen": "Bitte ein eigenes Bild wählen.",
        "fehler_bild_lesen": "Dieses Bild kann nicht gelesen werden.",
        "fehler_speichern": "Das Speichern ist fehlgeschlagen ({grund}).",
        "meldung_gespeichert": "Gespeichert.",
        "meldung_icons_warten": "Die Symbole werden noch geholt. Es wird danach automatisch gespeichert.",
    },
    "en": {
        "fehler_name_leer": "Please enter a name.",
        "fehler_name_lang": "The name is too long (at most {max} characters).",
        "fehler_name_display": "The name only has characters the display cannot show.",
        "fehler_ziel_leer": "Please enter a target.",
        "fehler_adresse": "The address is not valid. Example: https://www.youtube.com",
        "fehler_zu_viele": "At most {max} tiles are possible.",
        "display_zu_alt": "The display runs an old program and does not support custom tiles.",
        "nicht_verbunden": "Display not connected - the tiles will be sent at the next connection.",
        "uebertraegt": "Sending tiles …",
        "status_suche": "Searching for display ...",
        "status_getrennt": "Display disconnected",
        "status_verbunden": "Connected ({port})",
        "ohne_titel": "(untitled)",
        "err_unbekannt": "Unknown: {name}",
        "gesendet": "Tiles sent.",
        "uebertragung_fehler": "Tiles could not be sent ({grund}).",
        "starte": "Starting {name}",
        "kacheln_neu": "Tiles updated",
        "nicht_gefunden": "Not found: {name}",
        "menue_kacheln": "Set up tiles …",
        "menue_protokoll": "Open log",
        "menue_beenden": "Quit",
        # Window "Set up tiles"
        "fenster_titel": "Set up tiles",
        "reiter_kacheln": "Tiles",
        "reiter_allgemein": "General",
        "knopf_hinzu": "Add",
        "knopf_loeschen": "Delete",
        "knopf_hoch": "Up",
        "knopf_runter": "Down",
        "knopf_speichern": "Save",
        "knopf_schliessen": "Close",
        "spalte_name": "Name",
        "spalte_ziel": "Opens",
        "ohne_name": "(no name)",
        "leer_hinweis": "Select a tile on the left or add a new one.",
        "feld_name": "Name:",
        "feld_aktion": "Action:",
        "art_programm": "Program",
        "art_adresse": "Address",
        "art_datei": "File or folder",
        "feld_suche": "Search:",
        "apps_laden": "Loading programs …",
        "apps_keine": "No programs found.",
        "programm_gewaehlt": "Selected: {name}",
        "programm_keins": "No program selected yet.",
        "feld_adresse": "Address:",
        "feld_ausweich": "Fallback address (optional):",
        "feld_datei": "File or folder:",
        "knopf_datei": "File …",
        "knopf_ordner": "Folder …",
        "gruppe_symbol": "Icon",
        "icon_auto": "Automatic",
        "icon_bild": "Own image",
        "knopf_bild": "Choose image …",
        "haken_hintergrund": "Remove background",
        "bild_dateien": "Images",
        "gruppe_discord": "Discord shortcuts",
        "feld_stumm": "Mute microphone:",
        "feld_taub": "Sound off (deafen):",
        "gruppe_hell": "Display brightness",
        "feld_tag": "Day (0 to 100):",
        "feld_nacht": "Night (0 to 100):",
        "feld_nacht_von": "Night from (HH:MM):",
        "feld_nacht_bis": "Night until (HH:MM):",
        "haken_gesperrt": "Display off when the PC is locked",
        "feld_sprache": "Language:",
        "fehler_helligkeit": "The brightness must be a whole number from 0 to 100.",
        "fehler_zeit": "The time must look like HH:MM, for example 22:00.",
        "fehler_kuerzel": "Please enter both shortcuts.",
        "fehler_kuerzel_ungueltig": "The shortcut \"{feld}\" is not valid. Allowed are Ctrl, Alt, Shift, Win, one letter, one digit or F1 to F24, for example Ctrl+Alt+Shift+M.",
        "frage_titel": "Unsaved changes",
        "frage_ungespeichert": "There are changes that have not been saved.\n\nYes: save and close\nNo: discard and close\nCancel: stay in the window",
        "fehler_bild_waehlen": "Please choose an own image.",
        "fehler_bild_lesen": "This image cannot be read.",
        "fehler_speichern": "Saving failed ({grund}).",
        "meldung_gespeichert": "Saved.",
        "meldung_icons_warten": "The icons are still being fetched. It will be saved automatically afterwards.",
    },
}

# Eingabe-Schreibweisen (auch deutsche) -> Name, den tasten() kennt
_TASTEN_ALIAS = {"strg": "ctrl", "control": "ctrl", "umschalt": "shift", "windows": "win"}
_TASTEN_MODIFIER = {"ctrl", "alt", "shift", "win"}
_TASTEN_MEDIEN = {"playpause", "next", "prev", "volup", "voldown"}

_TASTEN = {
    "de": {"ctrl": "Strg", "shift": "Umschalt", "alt": "Alt", "win": "Win"},
    "en": {"ctrl": "Ctrl", "shift": "Shift", "alt": "Alt", "win": "Win"},
}


def t(sprache, schluessel, **werte):
    """Text in der Sprache; unbekannte Sprache fällt auf Deutsch zurück."""
    woerter = TEXTE.get(sprache, TEXTE[STANDARD_SPRACHE])
    return woerter[schluessel].format(**werte)


def _erlaubt(zeichen):
    """Zeichen, die das Display zeigt: U+0020-U+007E und U+00A0-U+00FF."""
    code = ord(zeichen)
    return 0x20 <= code <= 0x7E or 0xA0 <= code <= 0xFF


def display_text(text, laenge):
    """Vereinfacht Text für das Display (Latin-1), höchstens `laenge` Zeichen."""
    text = unicodedata.normalize("NFC", text).replace("|", "/")
    ergebnis = []
    for zeichen in text:
        if ord(zeichen) <= 0xFF:
            ergebnis.append(zeichen)
        else:
            # z. B. ™ -> TM; Zeichen ohne Latin-1-Entsprechung entfallen
            ergebnis.extend(unicodedata.normalize("NFKD", zeichen))
    # Steuerzeichen und Leerraum zu einem Leerzeichen; Unzulässiges entfällt
    gesaeubert = "".join(z if _erlaubt(z) else (" " if z.isspace() else "")
                         for z in ergebnis)
    return " ".join(gesaeubert.split())[:laenge].rstrip()


def kuerzel_normalisieren(kombination):
    """Prüft eine Tastenkombination und gibt sie normalisiert zurück ('strg+Alt+M' -> 'ctrl+alt+m').

    Erlaubt: ctrl/alt/shift/win (auch strg, umschalt, windows), Medientasten,
    ein Buchstabe oder eine Ziffer (a-z, 0-9) und F1 bis F24, getrennt durch '+'.
    Ungültig (leer, '|', unbekannte Taste, leerer Teil): None."""
    if not isinstance(kombination, str):
        return None
    teile = []
    for teil in kombination.split("+"):
        teil = teil.strip().lower()
        teil = _TASTEN_ALIAS.get(teil, teil)
        funktion = re.fullmatch(r"f([1-9]|1\d|2[0-4])", teil)
        if not (teil in _TASTEN_MODIFIER or teil in _TASTEN_MEDIEN or funktion
                or re.fullmatch(r"[a-z0-9]", teil)):
            return None
        teile.append(teil)
    return "+".join(teile)


def kuerzel_anzeige(kombination, sprache):
    """'ctrl+alt+shift+m' -> 'Strg+Alt+Umschalt+M' bzw. 'Ctrl+Alt+Shift+M'."""
    tasten = _TASTEN.get(sprache, _TASTEN[STANDARD_SPRACHE])
    teile = [tasten.get(_TASTEN_ALIAS.get(teil.strip().lower(), teil.strip().lower()), teil.strip().upper())
             for teil in kombination.split("+")]
    return "+".join(teile)
