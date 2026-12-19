"""Tests für pc/symbol3d.py (3D-Icons im Display-Format)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw  # noqa: E402

import symbol3d  # noqa: E402


def deckend(bild, schwelle=200):
    return sum(bild.getchannel("A").histogram()[schwelle + 1:])


class Symbol3dTest(unittest.TestCase):
    def test_groesse_und_bytes(self):
        bild = symbol3d.symbol_3d(Image.new("RGBA", (96, 96), (255, 0, 0, 255)), False)
        self.assertEqual(bild.size, (58, 58))
        self.assertEqual(bild.mode, "RGBA")
        self.assertEqual(len(symbol3d.rgb565_alpha(bild)), 10092)

    def test_ganz_durchsichtig(self):
        bild = symbol3d.symbol_3d(Image.new("RGBA", (96, 96), (0, 0, 0, 0)), False)
        self.assertEqual(bild.size, (58, 58))

    def test_winzig_und_riesig(self):
        for groesse in ((1, 1), (4000, 3000)):
            roh = Image.new("RGB", groesse, (10, 120, 200)).convert("RGBA")
            self.assertEqual(symbol3d.symbol_3d(roh, False).size, (58, 58), groesse)

    def test_palette_mit_transparenz(self):
        p = Image.new("P", (32, 32), 0)
        p.putpalette([255, 0, 0, 0, 255, 0] + [0] * 250)
        p.info["transparency"] = 0
        ImageDraw.Draw(p).rectangle((8, 8, 24, 24), fill=1)
        self.assertEqual(symbol3d.symbol_3d(p.convert("RGBA"), False).size, (58, 58))

    def test_hintergrund_weg(self):
        roh = Image.new("RGBA", (96, 96), (0, 60, 200, 255))
        ImageDraw.Draw(roh).ellipse((28, 28, 68, 68), fill=(255, 255, 255, 255))
        mit = deckend(symbol3d.symbol_3d(roh, False))
        ohne = deckend(symbol3d.symbol_3d(roh, True))
        self.assertLess(ohne, 0.8 * mit)

    def test_globus(self):
        bild = symbol3d.globus()
        self.assertEqual(bild.size, (96, 96))
        self.assertEqual(bild.mode, "RGBA")
        self.assertGreater(bild.getchannel("A").histogram()[255], 0)


if __name__ == "__main__":
    unittest.main()
