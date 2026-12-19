"""3D-Look für Kachel-Symbole und Umwandlung ins Display-Format.

Gemeinsam genutzt von werkzeuge/bilder_erzeugen.py und der PC-App.
Das Display zeigt nur das fertige Bild: 58 x 58 Pixel, RGB565 + Deckkraft.
"""
from PIL import Image, ImageChops, ImageDraw, ImageFilter

SYMBOL_GROESSE = 46  # Pixel, das Logo selbst; passt in eine 60 x 96 Pixel große Kachel
SYMBOL_RAND = 6      # Pixel rundherum für Schatten und Tiefe
BILD_SEITE = SYMBOL_GROESSE + 2 * SYMBOL_RAND  # 58
ICON_BYTES = BILD_SEITE * BILD_SEITE * 3       # 10092: je Pixel RGB565 (2 Byte) + Deckkraft (1 Byte)


def rgb565_alpha(bild: Image.Image) -> bytes:
    """LVGL 8, LV_IMG_CF_TRUE_COLOR_ALPHA bei 16 Bit Farbe ohne Byte-Tausch:
    pro Pixel 2 Byte RGB565 (Little Endian) und 1 Byte Deckkraft."""
    daten = bytearray()
    roh = bild.convert("RGBA").tobytes()
    for i in range(0, len(roh), 4):
        r, g, b, a = roh[i:i + 4]
        wert = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
        daten += bytes((wert & 0xFF, wert >> 8, a))
    return bytes(daten)


def logo_pur(im: Image.Image) -> Image.Image:
    """Farbige Grundfläche entfernen; das helle Zeichen in der (etwas aufgehellten) Flächenfarbe einfärben."""
    im = im.convert("RGBA")
    w, h = im.size
    deckend = [(n, c) for n, c in im.getcolors(w * h) if c[3] > 250]
    if not deckend:  # ganz durchsichtig: nichts zu entfernen
        return im
    flaeche = max(deckend)[1][:3]
    hell = tuple(min(255, int(c + (255 - c) * 0.22)) for c in flaeche)  # besser lesbar auf dunklem Grund
    px = im.load()
    neu = Image.new("RGBA", im.size, (0, 0, 0, 0))
    q = neu.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            # Windows liefert die Kantenpixel vormultipliert (zu dunkel); sie gehören zur Fläche.
            if a < 200:
                continue
            abstand = ((r - flaeche[0]) ** 2 + (g - flaeche[1]) ** 2 + (b - flaeche[2]) ** 2) ** 0.5
            deck = max(0.0, min(1.0, (abstand - 25) / 120))
            if deck > 0:
                q[x, y] = (*hell, int(deck * 255))
    return neu.crop(neu.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox())


def plastisch(logo: Image.Image, s: int) -> Image.Image:
    """Backt einen 3D-Eindruck ins Bild (in s-facher Größe): Verlauf, Lichtkante oben,
    Schattenkante unten, Glanz, Tiefe und weicher Schatten. Das Display zeigt nur das fertige Bild."""
    g = logo.width
    rand = SYMBOL_RAND * s
    feld = Image.new("RGBA", (g + 2 * rand, g + 2 * rand), (0, 0, 0, 0))
    feld.alpha_composite(logo, (rand, rand))
    a = feld.getchannel("A")
    rgb = feld.convert("RGB")
    weiss = Image.new("RGB", feld.size, (255, 255, 255))
    schwarz = Image.new("RGB", feld.size, (0, 0, 0))

    def schieben(bild, dy):  # Rand ist breiter als jede Verschiebung, daher kein Überlauf
        return ImageChops.offset(bild, 0, dy)

    # Verlauf: oben heller, unten dunkler
    verlauf = Image.linear_gradient("L").resize(feld.size)
    vorne = Image.composite(Image.blend(rgb, schwarz, 0.22), Image.blend(rgb, weiss, 0.16), verlauf)
    # Lichtkante oben, Schattenkante unten
    oben = ImageChops.subtract(a, schieben(a, 2 * s)).filter(ImageFilter.GaussianBlur(0.6 * s))
    unten = ImageChops.subtract(a, schieben(a, -2 * s)).filter(ImageFilter.GaussianBlur(0.6 * s))
    vorne = Image.composite(weiss, vorne, oben.point(lambda v: v * 0.55))
    vorne = Image.composite(schwarz, vorne, unten.point(lambda v: v * 0.35))
    # Glanz: weiche helle Ellipse über der oberen Hälfte
    glanz = Image.new("L", feld.size, 0)
    ImageDraw.Draw(glanz).ellipse((rand - g * 0.1, rand - g * 0.55, rand + g * 1.1, rand + g * 0.45), fill=60)
    glanz = ImageChops.multiply(glanz.filter(ImageFilter.GaussianBlur(3 * s)), a)
    vorne = Image.composite(weiss, vorne, glanz).convert("RGBA")
    vorne.putalpha(a)

    # Tiefe: abgedunkelte Kopien, schrittweise nach unten versetzt
    ergebnis = Image.new("RGBA", feld.size, (0, 0, 0, 0))
    schatten_a = schieben(a, 4 * s).filter(ImageFilter.GaussianBlur(3 * s)).point(lambda v: v * 0.7)
    ergebnis.putalpha(schatten_a)
    seite = Image.blend(rgb, schwarz, 0.55).convert("RGBA")
    for d in range(1, int(2.5 * s) + 1):
        lage = schieben(seite, d)
        lage.putalpha(schieben(a, d))
        ergebnis.alpha_composite(lage)
    ergebnis.alpha_composite(vorne)
    return ergebnis


def symbol_3d(roh: Image.Image, hintergrund_weg: bool) -> Image.Image:
    """Beliebiges Bild -> 3D-Logo mit Schatten, BILD_SEITE x BILD_SEITE Pixel groß (RGBA).
    hintergrund_weg: farbige Grundfläche entfernen (siehe logo_pur)."""
    s = 4
    roh = roh.convert("RGBA")
    if hintergrund_weg:
        logo = logo_pur(roh)
    else:
        logo = roh.crop(roh.getbbox() or (0, 0, roh.width, roh.height))
    if logo.width < 1 or logo.height < 1:
        logo = roh
    # Seitenverhältnis behalten, längste Seite = SYMBOL_GROESSE * s, mittig
    ziel = SYMBOL_GROESSE * s
    f = ziel / max(logo.size)
    logo = logo.resize((max(1, round(logo.width * f)), max(1, round(logo.height * f))), Image.LANCZOS)
    quadrat = Image.new("RGBA", (ziel, ziel), (0, 0, 0, 0))
    quadrat.alpha_composite(logo, ((ziel - logo.width) // 2, (ziel - logo.height) // 2))
    return plastisch(quadrat, s).resize((BILD_SEITE, BILD_SEITE), Image.LANCZOS)


def globus() -> Image.Image:
    """Einfacher Globus (96 x 96, RGBA) als Ersatzbild, wenn kein Symbol vorliegt."""
    f = 4
    n = 96 * f
    gross = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(gross)
    rand = 6 * f
    kugel = (rand, rand, n - rand, n - rand)
    d.ellipse(kugel, fill=(40, 120, 210, 255))
    linie = (225, 240, 255, 255)
    breite = 3 * f
    d.ellipse(kugel, outline=linie, width=breite)
    mitte = n // 2
    d.line((mitte, rand, mitte, n - rand), fill=linie, width=breite)       # Nullmeridian
    d.line((rand, mitte, n - rand, mitte), fill=linie, width=breite)       # Äquator
    d.ellipse((n * 0.30, rand, n * 0.70, n - rand), outline=linie, width=breite)  # Längenkreis
    for y in (n * 0.30, n * 0.70):                                         # Breitenkreise
        halb = ((n / 2 - rand) ** 2 - (y - n / 2) ** 2) ** 0.5
        d.line((n / 2 - halb, y, n / 2 + halb, y), fill=linie, width=breite)
    return gross.resize((96, 96), Image.LANCZOS)
