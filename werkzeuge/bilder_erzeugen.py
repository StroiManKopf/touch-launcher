"""Erzeugt die eingebauten Glyphen (Mikrofon, Kopfhörer) für die Firmware.

Schreibt firmware/TouchLauncher/bilder.c und kacheln.h. Die Kachel-Symbole sind
nicht mehr eingebaut: Sie kommen von der PC-App und liegen im Display-Speicher.

Aufruf (im Ordner launcher):  py -3.12 werkzeuge/bilder_erzeugen.py
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pc"))
from symbol3d import SYMBOL_GROESSE, SYMBOL_RAND, rgb565_alpha  # noqa: E402

BASIS = Path(__file__).resolve().parent.parent
ZIEL = BASIS / "firmware" / "TouchLauncher"


def als_c(name: str, bild: Image.Image) -> str:
    roh = rgb565_alpha(bild)
    zeilen = [", ".join(f"0x{x:02x}" for x in roh[i:i + 24]) for i in range(0, len(roh), 24)]
    return (
        f"static const uint8_t {name}_map[] = {{\n  " + ",\n  ".join(zeilen) + "\n};\n"
        f"const lv_img_dsc_t {name} = {{\n"
        f"  .header = {{ .cf = LV_IMG_CF_TRUE_COLOR_ALPHA, .always_zero = 0, .reserved = 0,"
        f" .w = {bild.width}, .h = {bild.height} }},\n"
        f"  .data_size = {len(roh)},\n  .data = {name}_map,\n}};\n\n"
    )


def glyphe(zeichnen, groesse: int) -> Image.Image:
    """Zeichnet ein weißes Symbol vierfach vergrößert und verkleinert es dann (Kantenglättung)."""
    gross = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    zeichnen(ImageDraw.Draw(gross))
    return gross.resize((groesse, groesse), Image.LANCZOS)


W = (255, 255, 255, 255)


def mikro(d, durchgestrichen=False):
    d.rounded_rectangle((44, 6, 84, 78), radius=20, fill=W)
    d.arc((26, 26, 102, 102), 0, 180, fill=W, width=9)
    d.line((64, 102, 64, 116), fill=W, width=9)
    d.line((42, 118, 86, 118), fill=W, width=9)
    if durchgestrichen:
        d.line((16, 10, 112, 118), fill=(0, 0, 0, 0), width=22)  # Lücke um den Strich
        d.line((16, 10, 112, 118), fill=W, width=10)


def kopfhoerer(d, durchgestrichen=False):
    d.arc((14, 14, 114, 114), 180, 360, fill=W, width=10)
    d.line((19, 64, 19, 80), fill=W, width=10)
    d.line((109, 64, 109, 80), fill=W, width=10)
    d.rounded_rectangle((10, 66, 42, 116), radius=9, fill=W)
    d.rounded_rectangle((86, 66, 118, 116), radius=9, fill=W)
    if durchgestrichen:
        d.line((14, 10, 114, 118), fill=(0, 0, 0, 0), width=22)
        d.line((14, 10, 114, 118), fill=W, width=10)


def main():
    c = ['/* Automatisch erzeugt von werkzeuge/bilder_erzeugen.py, nicht von Hand ändern. */\n'
         '#include <lvgl.h>\n\n']
    for name, fn, aus, groesse in [
        ("glyph_mikro_an", mikro, False, 30), ("glyph_mikro_aus", mikro, True, 30),
        ("glyph_mikro_an_gross", mikro, False, 44), ("glyph_mikro_aus_gross", mikro, True, 44),
        ("glyph_taub_an", kopfhoerer, False, 44), ("glyph_taub_aus", kopfhoerer, True, 44),
    ]:
        c.append(als_c(name, glyphe(lambda d, fn=fn, aus=aus: fn(d, aus), groesse)))
    (ZIEL / "bilder.c").write_text("".join(c), encoding="utf-8")

    glyphen = ["glyph_mikro_an", "glyph_mikro_aus", "glyph_mikro_an_gross",
               "glyph_mikro_aus_gross", "glyph_taub_an", "glyph_taub_aus"]
    h = ("/* Automatisch erzeugt von werkzeuge/bilder_erzeugen.py, nicht von Hand ändern. */\n"
         "#pragma once\n#include <lvgl.h>\n\n#ifdef __cplusplus\nextern \"C\" {\n#endif\n\n"
         f"#define SYMBOL_GROESSE {SYMBOL_GROESSE}  /* Logo in Pixeln */\n"
         f"#define SYMBOL_RAND {SYMBOL_RAND}  /* Schattenrand rundherum im Bild */\n"
         + "".join(f"extern const lv_img_dsc_t {g};\n" for g in glyphen)
         + "\n#ifdef __cplusplus\n}\n#endif\n")
    (ZIEL / "kacheln.h").write_text(h, encoding="utf-8")
    print(f"{len(glyphen)} Symbole geschrieben.")


if __name__ == "__main__":
    main()
