"""Erzeugt die Schriften der Firmware (Montserrat mit Latin-1 + 7 Symbole).

Ruft den LVGL-Schriftkonverter `lv_font_conv` (Node.js, per npx) auf und schreibt
firmware/TouchLauncher/schrift_12/14/16/20/28.c. Die Schrift heißt jeweils
`schrift_<Größe>`; der include-Block wird durch `#include <lvgl.h>` ersetzt.

Aufruf (im Ordner launcher):  py -3.12 werkzeuge/schriften_erzeugen.py
"""
import re
import subprocess
import sys
from pathlib import Path

BASIS = Path(__file__).resolve().parent.parent
ZIEL = BASIS / "firmware" / "TouchLauncher"
QUELLE = BASIS / "firmware" / "libraries" / "lvgl" / "scripts" / "built_in_font"
GROESSEN = (12, 14, 16, 20, 28)
KONVERTER = "lv_font_conv@1.5.2"
# Text: Leerzeichen bis Tilde und Latin-1 (U+00A0-U+00FF)
BEREICH_TEXT = "0x20-0x7E,0xA0-0xFF"
# Symbole: AUDIO, VOLUME_MID, VOLUME_MAX, PREV, PLAY, PAUSE, NEXT
BEREICH_SYMBOLE = "0xF001,0xF027,0xF028,0xF048,0xF04B,0xF04C,0xF051"


def erzeugen(groesse: int) -> Path:
    ausgabe = ZIEL / f"schrift_{groesse}.c"
    befehl = [
        "npx", "--yes", KONVERTER,
        "--no-compress", "--bpp", "4", "--size", str(groesse), "--format", "lvgl",
        "--font", str(QUELLE / "Montserrat-Medium.ttf"), "-r", BEREICH_TEXT,
        "--font", str(QUELLE / "FontAwesome5-Solid+Brands+Regular.woff"), "-r", BEREICH_SYMBOLE,
        "-o", str(ausgabe),
    ]
    # shell=True: unter Windows ist npx ein .cmd-Skript
    subprocess.run(befehl, check=True, shell=(sys.platform == "win32"))
    text = ausgabe.read_text(encoding="utf-8")
    # include-Block (#ifdef LV_LVGL_H_INCLUDE_SIMPLE ... #endif) durch lvgl.h ersetzen
    text = re.sub(r"#ifdef LV_LVGL_H_INCLUDE_SIMPLE.*?#endif", "#include <lvgl.h>", text, count=1, flags=re.S)
    # Opts-Zeile mit den absoluten Pfaden dieses Rechners durch eine neutrale ersetzen
    opts = f"--no-compress --bpp 4 --size {groesse} --format lvgl (Montserrat-Medium + FontAwesome5, siehe werkzeuge/schriften_erzeugen.py)"
    text = re.sub(r"^ \* Opts: .*$", " * Opts: " + opts, text, count=1, flags=re.M)
    # Zeilenenden vereinheitlichen (LF)
    text = text.replace("\r\n", "\n")
    ausgabe.write_text(text, encoding="utf-8", newline="\n")
    return ausgabe


def main() -> None:
    for g in GROESSEN:
        datei = erzeugen(g)
        print(f"{datei.name}: {datei.stat().st_size} Byte")


if __name__ == "__main__":
    main()
