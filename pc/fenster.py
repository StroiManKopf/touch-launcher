"""Fenster "Kacheln einrichten": Kacheln (Name, Aktion, Symbol) und Allgemeines einstellen.

`oeffnen(app)` startet beim ersten Aufruf einen eigenen Thread mit eigenem Tk-Fenster
(das Tray-Symbol belegt den Hauptthread). Weitere Aufrufe holen das Fenster nach vorne.

Regeln:
- Alle Tk-Aufrufe laufen nur im Fenster-Thread. Hintergrundarbeit (Startmenü-Liste,
  Symbol-Abruf) läuft in eigenen Threads und meldet sich über eine Queue zurück,
  die das Fenster alle 200 ms abfragt.
- Symbol-Abrufe schreiben in einen Temp-Ordner des Fensters, nie in `icons/`.
  Erst "Speichern" kopiert die Roh-Icons nach `icons/<kennung>.png`.
  Wer das Fenster ohne Speichern schließt, ändert nichts auf der Platte.
- Der Abruf läuft nur bei neuen Kacheln oder wenn sich Art/Ziel geändert hat.
- `app.cfg` wird nie verändert; `app.config_neu` bekommt eine frische Kopie.
"""
import copy
import gc
import itertools
import logging
import queue
import re
import shutil
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

import kacheln_daten
import symbol3d
import symbol_holen
import texte

ORDNER = Path(__file__).resolve().parent
_LOG = logging.getLogger("touch_launcher")

ROH_MAX = 256          # längste Seite eines eigenen Bildes beim Speichern
LISTE_ICON = 58        # Vorschau in der Liste (Pixel)
VORSCHAU_FAKTOR = 2    # Vorschau neben den Feldern: doppelt so groß
_UHRZEIT = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
_SPRACHEN = (("de", "Deutsch"), ("en", "English"))


def bild_laden(pfad, maximal=ROH_MAX) -> Image.Image:
    """Bild als RGBA; nur verkleinern (längste Seite höchstens `maximal`), nie vergrößern."""
    with Image.open(pfad) as bild:
        bild.load()
        roh = bild.convert("RGBA")
    roh.thumbnail((maximal, maximal), Image.LANCZOS)
    return roh


class _Eintrag:
    """Eine Kachel im Fenster samt Zustand, der nicht in die config.json kommt."""
    _zaehler = itertools.count(1)

    def __init__(self, k: dict, roh=None, icon_ziel=None):
        self.nr = next(self._zaehler)
        self.k = k                    # die Felder der config.json (id "" = noch ohne Kennung)
        self.ziele = {k["art"]: k["ziel"]}   # Ziel je Aktion, damit ein Wechsel nichts verliert
        self.roh = roh                # Roh-Icon (Datei in icons/ oder im Temp-Ordner) oder None
        self.icon_ziel = icon_ziel    # (art, ziel), für das `roh` geholt wurde
        self.holt = None              # (art, ziel) des laufenden Abrufs
        self.eigen = None             # gewähltes eigenes Bild (Pfad), noch nicht gespeichert
        self.war_bild = k.get("icon") == "bild"
        self.timer = None
        self.vorschau = None          # berechnetes 58 x 58 Bild (PIL)
        self.vorschau_schluessel = None
        self.foto = None              # PhotoImage-Verweise: sonst verschwinden die Bilder
        self.foto_gross = None


class KachelFenster:
    def __init__(self, root, app, ordner, anfragen=None):
        self.root = root
        self.app = app
        self.ordner = Path(ordner)
        self.anfragen = anfragen            # Queue mit "vorn" / "zu" von oeffnen()
        self.ergebnisse = queue.Queue()     # Antworten der Hintergrund-Threads
        self.sprache = app.cfg.get("sprache", "de")
        self.temp = Path(tempfile.mkdtemp(prefix="kacheln_"))
        self.geschlossen = False
        self.icon_verzoegerung_ms = 700
        self.offen = 0                      # laufende Symbol-Abrufe
        self.speichern_wartet = False
        self.schliessen_nach_speichern = False
        self.apps = []                      # [(Name, AppID)]
        self.apps_geladen = False
        self.apps_gefiltert = []
        self.aktuell = None
        self._laedt = False
        self._abrufe = itertools.count(1)
        self._uebersetzbar = []             # (Widget, Option, Textschlüssel)

        self.eintraege = [self._eintrag_aus(k) for k in app.cfg.get("kacheln", [])]
        self.alte_ids = {e.k["id"] for e in self.eintraege}

        self._bauen()
        self._allgemein_laden()
        self._liste_neu()
        self.uebersetzen()
        if self.eintraege:
            self.auswaehlen(0)
        else:
            self._bearbeiten_zeigen()
        self._ausgang = self._zustand()     # Stand beim Öffnen bzw. nach dem letzten Speichern
        self.root.protocol("WM_DELETE_WINDOW", self._schliessen_gewuenscht)
        threading.Thread(target=self._apps_holen, daemon=True, name="startmenue-apps").start()
        self.root.after(200, self._takt)

    # ------------------------------------------------------------------ Aufbau
    def _eintrag_aus(self, k: dict) -> _Eintrag:
        k = copy.deepcopy(k)
        for schluessel, standard in (("ausweich", ""), ("icon", "auto"), ("hintergrund_weg", False)):
            k.setdefault(schluessel, standard)
        datei = self.ordner / "icons" / (k["id"] + ".png")
        roh = datei if datei.is_file() else None
        icon_ziel = (k["art"], k["ziel"]) if roh and k["icon"] == "auto" else None
        return _Eintrag(k, roh, icon_ziel)

    def _text(self, widget, schluessel, option="text"):
        """Merkt sich das Widget, damit ein Sprachwechsel seinen Text erneuert."""
        self._uebersetzbar.append((widget, option, schluessel))
        return widget

    def _bauen(self):
        root = self.root
        root.geometry("900x680")
        root.minsize(820, 600)
        stil = ttk.Style(root)
        stil.configure("Kachel.Treeview", rowheight=LISTE_ICON + 6)

        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        self.seite_kacheln = ttk.Frame(self.notebook, padding=8)
        self.seite_allgemein = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(self.seite_kacheln, text="")
        self.notebook.add(self.seite_allgemein, text="")

        self._bauen_kacheln(self.seite_kacheln)
        self._bauen_allgemein(self.seite_allgemein)

        unten = ttk.Frame(root, padding=(8, 0, 8, 8))
        unten.pack(fill="x")
        self.v_status = tk.StringVar()
        self.v_meldung = tk.StringVar()
        ttk.Label(unten, textvariable=self.v_status, foreground="#555555", wraplength=860).pack(anchor="w")
        self.lbl_meldung = ttk.Label(unten, textvariable=self.v_meldung, wraplength=860)
        self.lbl_meldung.pack(anchor="w", pady=(2, 4))
        knoepfe = ttk.Frame(unten)
        knoepfe.pack(fill="x")
        self.btn_schliessen = self._text(
            ttk.Button(knoepfe, command=self._schliessen_gewuenscht), "knopf_schliessen")
        self.btn_schliessen.pack(side="right")
        self.btn_speichern = self._text(
            ttk.Button(knoepfe, command=self.speichern), "knopf_speichern")
        self.btn_speichern.pack(side="right", padx=(0, 8))

    def _bauen_kacheln(self, seite):
        seite.columnconfigure(0, weight=1)
        seite.columnconfigure(1, weight=2)
        seite.rowconfigure(0, weight=1)

        links = ttk.Frame(seite)
        links.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        links.rowconfigure(0, weight=1)
        links.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(links, columns=("ziel",), show="tree headings",
                                 selectmode="browse", style="Kachel.Treeview")
        self.tree.column("#0", width=190, stretch=True)
        self.tree.column("ziel", width=190, stretch=True)
        scroll = ttk.Scrollbar(links, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", self._baum_gewaehlt)

        zeile = ttk.Frame(links)
        zeile.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.btn_hinzu = self._text(ttk.Button(zeile, command=self.hinzufuegen), "knopf_hinzu")
        self.btn_loeschen = self._text(ttk.Button(zeile, command=self.loeschen), "knopf_loeschen")
        self.btn_hoch = self._text(ttk.Button(zeile, command=self.hoch), "knopf_hoch")
        self.btn_runter = self._text(ttk.Button(zeile, command=self.runter), "knopf_runter")
        for knopf in (self.btn_hinzu, self.btn_loeschen, self.btn_hoch, self.btn_runter):
            knopf.pack(side="left", padx=(0, 4))

        rechts = ttk.Frame(seite)
        rechts.grid(row=0, column=1, sticky="nsew")
        rechts.columnconfigure(0, weight=1)
        rechts.rowconfigure(0, weight=1)
        self.lbl_leer = self._text(ttk.Label(rechts, wraplength=360), "leer_hinweis")
        self.lbl_leer.grid(row=0, column=0)
        self.bearbeiten = ttk.Frame(rechts)
        self.bearbeiten.grid(row=0, column=0, sticky="nsew")
        self._bauen_bearbeiten(self.bearbeiten)

    def _bauen_bearbeiten(self, b):
        b.columnconfigure(1, weight=1)
        self.v_name = tk.StringVar()
        self.v_art = tk.StringVar()
        self.v_adresse = tk.StringVar()
        self.v_ausweich = tk.StringVar()
        self.v_datei = tk.StringVar()
        self.v_suche = tk.StringVar()
        self.v_icon = tk.StringVar(value="auto")
        self.v_weg = tk.BooleanVar(value=False)
        self.v_programm = tk.StringVar()

        self._text(ttk.Label(b), "feld_name").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(b, textvariable=self.v_name).grid(row=0, column=1, sticky="ew", pady=3)
        self._text(ttk.Label(b), "feld_aktion").grid(row=1, column=0, sticky="w", pady=3)
        self.cb_art = ttk.Combobox(b, textvariable=self.v_art, state="readonly")
        self.cb_art.grid(row=1, column=1, sticky="ew", pady=3)
        self.cb_art.bind("<<ComboboxSelected>>", lambda _e: self._feld_geaendert())

        # Die drei Bereiche liegen übereinander; sichtbar ist nur der zur Aktion passende.
        platz = ttk.Frame(b)
        platz.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=4)
        platz.columnconfigure(0, weight=1)
        b.rowconfigure(2, weight=1)
        self.f_programm = ttk.Frame(platz)
        self.f_adresse = ttk.Frame(platz)
        self.f_datei = ttk.Frame(platz)
        for rahmen in (self.f_programm, self.f_adresse, self.f_datei):
            rahmen.grid(row=0, column=0, sticky="nsew")
            rahmen.columnconfigure(1, weight=1)
        platz.rowconfigure(0, weight=1)

        # Programm
        self._text(ttk.Label(self.f_programm), "feld_suche").grid(row=0, column=0, sticky="w")
        ttk.Entry(self.f_programm, textvariable=self.v_suche).grid(row=0, column=1, sticky="ew")
        self.f_programm.rowconfigure(1, weight=1)
        liste = ttk.Frame(self.f_programm)
        liste.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=4)
        liste.rowconfigure(0, weight=1)
        liste.columnconfigure(0, weight=1)
        self.lb_apps = tk.Listbox(liste, height=7, exportselection=False, activestyle="none")
        sb = ttk.Scrollbar(liste, orient="vertical", command=self.lb_apps.yview)
        self.lb_apps.configure(yscrollcommand=sb.set)
        self.lb_apps.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.lb_apps.bind("<<ListboxSelect>>", self._programm_gewaehlt)
        ttk.Label(self.f_programm, textvariable=self.v_programm, wraplength=360).grid(
            row=2, column=0, columnspan=2, sticky="w")

        # Adresse
        self._text(ttk.Label(self.f_adresse), "feld_adresse").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(self.f_adresse, textvariable=self.v_adresse).grid(row=0, column=1, sticky="ew", pady=3)
        self._text(ttk.Label(self.f_adresse), "feld_ausweich").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(self.f_adresse, textvariable=self.v_ausweich).grid(row=1, column=1, sticky="ew", pady=3)
        self.f_adresse.rowconfigure(2, weight=1)

        # Datei / Ordner
        self._text(ttk.Label(self.f_datei), "feld_datei").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Entry(self.f_datei, textvariable=self.v_datei).grid(row=1, column=0, columnspan=2, sticky="ew", pady=3)
        zeile = ttk.Frame(self.f_datei)
        zeile.grid(row=2, column=0, columnspan=2, sticky="w")
        self._text(ttk.Button(zeile, command=self._datei_waehlen), "knopf_datei").pack(side="left", padx=(0, 4))
        self._text(ttk.Button(zeile, command=self._ordner_waehlen), "knopf_ordner").pack(side="left")
        self.f_datei.rowconfigure(3, weight=1)

        # Symbol
        symbol = self._text(ttk.LabelFrame(b, padding=8), "gruppe_symbol")
        symbol.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        symbol.columnconfigure(0, weight=1)
        optionen = ttk.Frame(symbol)
        optionen.grid(row=0, column=0, sticky="w")
        self._text(ttk.Radiobutton(optionen, variable=self.v_icon, value="auto",
                                   command=self._feld_geaendert), "icon_auto").grid(row=0, column=0, sticky="w")
        self._text(ttk.Radiobutton(optionen, variable=self.v_icon, value="bild",
                                   command=self._feld_geaendert), "icon_bild").grid(row=1, column=0, sticky="w")
        self._text(ttk.Button(optionen, command=self._bild_waehlen), "knopf_bild").grid(
            row=1, column=1, padx=8)
        self._text(ttk.Checkbutton(optionen, variable=self.v_weg, command=self._feld_geaendert),
                   "haken_hintergrund").grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.lbl_vorschau = ttk.Label(symbol)
        self.lbl_vorschau.grid(row=0, column=1, padx=10)

        for var in (self.v_name, self.v_adresse, self.v_ausweich, self.v_datei):
            var.trace_add("write", lambda *_a: self._feld_geaendert())
        self.v_suche.trace_add("write", lambda *_a: self._apps_filtern())

    def _bauen_allgemein(self, seite):
        seite.columnconfigure(0, weight=1)
        self.v_stumm = tk.StringVar()
        self.v_taub = tk.StringVar()
        self.v_tag = tk.StringVar()
        self.v_nacht = tk.StringVar()
        self.v_von = tk.StringVar()
        self.v_bis = tk.StringVar()
        self.v_gesperrt = tk.BooleanVar()
        self.v_sprache = tk.StringVar()

        discord = self._text(ttk.LabelFrame(seite, padding=10), "gruppe_discord")
        discord.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        discord.columnconfigure(1, weight=1)
        self._text(ttk.Label(discord), "feld_stumm").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(discord, textvariable=self.v_stumm).grid(row=0, column=1, sticky="ew", padx=8)
        self._text(ttk.Label(discord), "feld_taub").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(discord, textvariable=self.v_taub).grid(row=1, column=1, sticky="ew", padx=8)

        hell = self._text(ttk.LabelFrame(seite, padding=10), "gruppe_hell")
        hell.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        hell.columnconfigure(1, weight=1)
        felder = (("feld_tag", self.v_tag), ("feld_nacht", self.v_nacht),
                  ("feld_nacht_von", self.v_von), ("feld_nacht_bis", self.v_bis))
        for zeile, (schluessel, var) in enumerate(felder):
            self._text(ttk.Label(hell), schluessel).grid(row=zeile, column=0, sticky="w", pady=3)
            ttk.Entry(hell, textvariable=var, width=10).grid(row=zeile, column=1, sticky="w", padx=8)
        self._text(ttk.Checkbutton(hell, variable=self.v_gesperrt), "haken_gesperrt").grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))

        sprache = ttk.Frame(seite)
        sprache.grid(row=2, column=0, sticky="w")
        self._text(ttk.Label(sprache), "feld_sprache").pack(side="left")
        self.cb_sprache = ttk.Combobox(sprache, textvariable=self.v_sprache, state="readonly",
                                       values=[name for _, name in _SPRACHEN], width=14)
        self.cb_sprache.pack(side="left", padx=8)
        self.cb_sprache.bind("<<ComboboxSelected>>", self._sprache_gewaehlt)

    # ------------------------------------------------------------------ Sprache
    def _sprache_gewaehlt(self, _ereignis=None):
        name = self.v_sprache.get()
        self.sprache_setzen(next((code for code, n in _SPRACHEN if n == name), "de"))

    def sprache_setzen(self, sprache: str):
        self.sprache = sprache
        self.v_sprache.set(dict(_SPRACHEN)[sprache])
        self.uebersetzen()

    def t(self, schluessel, **werte):
        return texte.t(self.sprache, schluessel, **werte)

    def uebersetzen(self):
        """Alle Fenstertexte in der gewählten Sprache setzen."""
        self.root.title(self.t("fenster_titel"))
        for widget, option, schluessel in self._uebersetzbar:
            widget.configure(**{option: self.t(schluessel)})
        self.notebook.tab(self.seite_kacheln, text=self.t("reiter_kacheln"))
        self.notebook.tab(self.seite_allgemein, text=self.t("reiter_allgemein"))
        self.tree.heading("#0", text=self.t("spalte_name"))
        self.tree.heading("ziel", text=self.t("spalte_ziel"))
        art_index = self._art_index()
        self.cb_art.configure(values=[self.t("art_" + a) for a in kacheln_daten.ARTEN])
        self.cb_art.current(art_index)
        self._apps_anzeigen()
        self._liste_aktualisieren()
        self.v_meldung.set("")

    # ------------------------------------------------------------------ Liste
    def _art_index(self) -> int:
        return kacheln_daten.ARTEN.index(self.aktuell.k["art"]) if self.aktuell else 0

    def _kurz(self, e: _Eintrag) -> str:
        ziel = e.k["ziel"]
        if e.k["art"] == "programm":
            ziel = dict((appid, name) for name, appid in self.apps).get(ziel, ziel)
        ziel = ziel if len(ziel) <= 44 else ziel[:43] + "…"
        return f"{self.t('art_' + e.k['art'])}: {ziel}" if ziel else self.t("art_" + e.k["art"])

    def _foto(self, e: _Eintrag):
        pil = self._vorschau(e)
        e.foto = ImageTk.PhotoImage(pil.resize((LISTE_ICON, LISTE_ICON)), master=self.root)
        return e.foto

    def _vorschau(self, e: _Eintrag) -> Image.Image:
        """3D-Vorschau (58 x 58) aus dem eigenen Bild bzw. dem Roh-Icon; ohne Bild ein Globus."""
        quelle = e.eigen if (e.k["icon"] == "bild" and e.eigen) else e.roh
        weg = bool(e.k["hintergrund_weg"])
        try:
            stempel = (str(quelle), quelle.stat().st_mtime_ns) if quelle else None
        except OSError:
            stempel = None
        schluessel = (stempel, weg)
        if e.vorschau is None or e.vorschau_schluessel != schluessel:
            try:
                roh = bild_laden(quelle) if stempel else symbol3d.globus()
                e.vorschau = symbol3d.symbol_3d(roh, weg)
            except Exception:  # unlesbares Bild: Ersatz zeigen, nicht abstürzen
                e.vorschau = symbol3d.symbol_3d(symbol3d.globus(), False)
            e.vorschau_schluessel = schluessel
        return e.vorschau

    def _liste_neu(self, auswahl=None):
        self._laedt = True
        self.tree.delete(*self.tree.get_children())
        for e in self.eintraege:
            self.tree.insert("", "end", iid=str(e.nr), text=e.k["name"] or self.t("ohne_name"),
                             values=(self._kurz(e),), image=self._foto(e))
        if auswahl is not None and 0 <= auswahl < len(self.eintraege):
            self.tree.selection_set(str(self.eintraege[auswahl].nr))
            self.tree.see(str(self.eintraege[auswahl].nr))
        self._laedt = False
        self._knoepfe_pruefen()

    def _liste_aktualisieren(self):
        """Zeilentexte und Bilder erneuern, ohne die Auswahl zu verlieren."""
        for e in self.eintraege:
            self.tree.item(str(e.nr), text=e.k["name"] or self.t("ohne_name"),
                           values=(self._kurz(e),), image=self._foto(e))

    def _knoepfe_pruefen(self):
        def schalten(knopf, an):
            knopf.state(["!disabled"] if an else ["disabled"])
        i = self._index()
        schalten(self.btn_hinzu, len(self.eintraege) < kacheln_daten.KACHEL_MAX)
        schalten(self.btn_loeschen, i is not None)
        schalten(self.btn_hoch, i is not None and i > 0)
        schalten(self.btn_runter, i is not None and i < len(self.eintraege) - 1)

    def _index(self):
        return self.eintraege.index(self.aktuell) if self.aktuell in self.eintraege else None

    def _baum_gewaehlt(self, _ereignis=None):
        if self._laedt:
            return
        gewaehlt = self.tree.selection()
        if gewaehlt:
            self.auswaehlen(next(i for i, e in enumerate(self.eintraege) if str(e.nr) == gewaehlt[0]))

    def auswaehlen(self, i: int):
        self.aktuell = self.eintraege[i]
        if self.tree.selection() != (str(self.aktuell.nr),):
            self._laedt = True
            self.tree.selection_set(str(self.aktuell.nr))
            self._laedt = False
        self._felder_laden()
        self._bearbeiten_zeigen()
        self._knoepfe_pruefen()

    def _bearbeiten_zeigen(self):
        if self.aktuell:
            self.lbl_leer.grid_remove()
            self.bearbeiten.grid()
        else:
            self.bearbeiten.grid_remove()
            self.lbl_leer.grid()

    def hinzufuegen(self):
        if len(self.eintraege) >= kacheln_daten.KACHEL_MAX:
            return
        neu = _Eintrag({"id": "", "name": "", "art": "programm", "ziel": "", "ausweich": "",
                        "icon": "auto", "hintergrund_weg": False})
        self.eintraege.append(neu)
        self._liste_neu()
        self.auswaehlen(len(self.eintraege) - 1)

    def loeschen(self):
        i = self._index()
        if i is None:
            return
        weg = self.eintraege.pop(i)
        if weg.timer:
            self.root.after_cancel(weg.timer)
        self.aktuell = None
        self._liste_neu()
        if self.eintraege:
            self.auswaehlen(min(i, len(self.eintraege) - 1))
        else:
            self._bearbeiten_zeigen()
            self._knoepfe_pruefen()

    def _verschieben(self, richtung: int):
        i = self._index()
        if i is None or not 0 <= i + richtung < len(self.eintraege):
            return
        self.eintraege[i], self.eintraege[i + richtung] = self.eintraege[i + richtung], self.eintraege[i]
        self._liste_neu(i + richtung)

    def hoch(self):
        self._verschieben(-1)

    def runter(self):
        self._verschieben(1)

    # ------------------------------------------------------------------ Bearbeiten
    def _felder_laden(self):
        e = self.aktuell
        self._laedt = True
        try:
            self.v_name.set(e.k["name"])
            self.cb_art.current(kacheln_daten.ARTEN.index(e.k["art"]))
            self.v_adresse.set(e.ziele.get("adresse", ""))
            self.v_datei.set(e.ziele.get("datei", ""))
            self.v_ausweich.set(e.k["ausweich"])
            self.v_icon.set(e.k["icon"])
            self.v_weg.set(bool(e.k["hintergrund_weg"]))
            self.v_suche.set("")
        finally:
            self._laedt = False
        self._art_zeigen()
        self._apps_anzeigen()
        self._vorschau_zeigen()

    def _art_zeigen(self):
        art = self.aktuell.k["art"]
        for name, rahmen in (("programm", self.f_programm), ("adresse", self.f_adresse),
                             ("datei", self.f_datei)):
            if name == art:
                rahmen.grid()
            else:
                rahmen.grid_remove()

    def _feld_geaendert(self):
        """Übernimmt die Felder in die aktuelle Kachel und stößt Vorschau/Symbol-Abruf an."""
        e = self.aktuell
        if self._laedt or e is None:
            return
        k = e.k
        k["name"] = self.v_name.get()
        art = kacheln_daten.ARTEN[max(0, self.cb_art.current())]
        k["art"] = art
        e.ziele["adresse"] = self.v_adresse.get()
        e.ziele["datei"] = self.v_datei.get()
        k["ziel"] = e.ziele.get(art, "")
        if art == "datei":  # "Als Pfad kopieren" liefert den Pfad in Anführungszeichen
            k["ziel"] = kacheln_daten.ziel_bereinigen(art, k["ziel"])
        k["ausweich"] = self.v_ausweich.get()
        k["icon"] = self.v_icon.get()
        k["hintergrund_weg"] = bool(self.v_weg.get())
        self._art_zeigen()
        self._apps_anzeigen()
        self._vorschau_zeigen()
        self._liste_aktualisieren()
        self._icon_planen(e)

    def _vorschau_zeigen(self):
        e = self.aktuell
        if e is None:
            return
        gross = self._vorschau(e).resize((LISTE_ICON * VORSCHAU_FAKTOR,) * 2, Image.LANCZOS)
        e.foto_gross = ImageTk.PhotoImage(gross, master=self.root)
        self.lbl_vorschau.configure(image=e.foto_gross)

    # --- Programm aus dem Startmenü
    def _apps_holen(self):
        try:
            apps = symbol_holen.startmenue_apps()
        except Exception:
            _LOG.exception("Startmenü-Liste nicht geholt")
            apps = []
        self.ergebnisse.put(("apps", apps))

    def _apps_filtern(self):
        suche = self.v_suche.get().strip().lower()
        self.apps_gefiltert = [a for a in self.apps if suche in a[0].lower()]
        self.lb_apps.delete(0, "end")
        for name, _appid in self.apps_gefiltert:
            self.lb_apps.insert("end", name)

    def _apps_anzeigen(self):
        """Liste füllen und die Zeile unter der Liste (laden / gewählt) setzen."""
        self._apps_filtern()
        e = self.aktuell
        if e is None:
            return
        namen = dict((appid, name) for name, appid in self.apps)
        ziel = e.ziele.get("programm", "")
        if ziel:
            self.v_programm.set(self.t("programm_gewaehlt", name=namen.get(ziel, ziel)))
            for i, (_n, appid) in enumerate(self.apps_gefiltert):
                if appid == ziel:
                    self.lb_apps.selection_set(i)
                    self.lb_apps.see(i)
        elif not self.apps_geladen:
            self.v_programm.set(self.t("apps_laden"))
        elif not self.apps:
            self.v_programm.set(self.t("apps_keine"))
        else:
            self.v_programm.set(self.t("programm_keins"))

    def _programm_gewaehlt(self, _ereignis=None):
        e = self.aktuell
        auswahl = self.lb_apps.curselection()
        if e is None or not auswahl:
            return
        name, appid = self.apps_gefiltert[auswahl[0]]
        e.ziele["programm"] = appid
        if not self.v_name.get().strip():
            self.v_name.set(name[:kacheln_daten.NAME_MAX])  # löst _feld_geaendert aus
        self._feld_geaendert()

    def _datei_waehlen(self):
        pfad = filedialog.askopenfilename(parent=self.root)
        if pfad:
            self.v_datei.set(str(Path(pfad)))

    def _ordner_waehlen(self):
        pfad = filedialog.askdirectory(parent=self.root)
        if pfad:
            self.v_datei.set(str(Path(pfad)))

    # --- Symbol
    def _bild_waehlen(self):
        typen = [(self.t("bild_dateien"), "*.png *.jpg *.jpeg *.ico"), ("*", "*.*")]
        pfad = filedialog.askopenfilename(parent=self.root, filetypes=typen)
        if pfad:
            self.bild_setzen(Path(pfad))

    def bild_setzen(self, pfad):
        """Eigenes Bild für die aktuelle Kachel wählen (lesbar prüfen, dann Vorschau)."""
        e = self.aktuell
        if e is None:
            return
        try:
            bild_laden(pfad)
        except (OSError, ValueError, Image.DecompressionBombError):
            self._meldung(self.t("fehler_bild_lesen"), fehler=True)
            return
        e.eigen = Path(pfad)
        e.vorschau = None
        self.v_icon.set("bild")
        self._meldung("")
        self._feld_geaendert()

    def _icon_planen(self, e: _Eintrag):
        if e.timer:
            self.root.after_cancel(e.timer)
        e.timer = self.root.after(self.icon_verzoegerung_ms, lambda: self._icon_pruefen(e))

    def _icon_pruefen(self, e: _Eintrag):
        """Symbol im Hintergrund holen, wenn die Kachel neu ist oder Art/Ziel sich geändert hat."""
        e.timer = None
        if self.geschlossen or e not in self.eintraege or e.k["icon"] != "auto":
            return
        art, ziel = e.k["art"], e.k["ziel"].strip()
        if not ziel or (art == "adresse" and kacheln_daten.adresse_schema(ziel) is None):
            return
        if e.icon_ziel == (art, ziel) or e.holt == (art, ziel):
            return
        e.holt = (art, ziel)
        self.offen += 1
        kopie = {"id": f"t{e.nr}-{next(self._abrufe)}", "name": e.k["name"], "art": art,
                 "ziel": ziel, "ausweich": "", "icon": "auto", "hintergrund_weg": False}
        threading.Thread(target=self._icon_holen, args=(e.nr, kopie), daemon=True,
                         name="symbol-holen").start()

    def _icon_holen(self, nr, kopie):
        try:
            pfad = symbol_holen.roh_icon_holen(kopie, self.temp)
        except Exception:
            _LOG.exception("Symbol für %s nicht geholt", kopie["id"])
            pfad = None
        self.ergebnisse.put(("icon", nr, kopie["art"], kopie["ziel"], pfad))

    # ------------------------------------------------------------------ Takt
    def _takt(self):
        if self.geschlossen:
            return
        try:
            self.verarbeiten()
        except Exception:
            _LOG.exception("Fenster-Takt fehlgeschlagen")
        if not self.geschlossen:
            self.root.after(200, self._takt)

    def verarbeiten(self):
        """Antworten der Hintergrund-Threads, Anfragen von oeffnen() und die Statuszeile abarbeiten."""
        self.v_status.set(getattr(self.app, "kachel_status", "") or "")
        while self.anfragen is not None and not self.geschlossen:
            try:
                anfrage = self.anfragen.get_nowait()
            except queue.Empty:
                break
            if anfrage == "vorn":
                self._nach_vorn()
            elif anfrage == "zu":
                self.schliessen()
        while not self.geschlossen:
            try:
                ergebnis = self.ergebnisse.get_nowait()
            except queue.Empty:
                break
            if ergebnis[0] == "apps":
                self.apps = sorted(ergebnis[1], key=lambda a: a[0].lower())
                self.apps_geladen = True
                self._apps_anzeigen()
                self._liste_aktualisieren()
            elif ergebnis[0] == "icon":
                self._icon_angekommen(*ergebnis[1:])
        if self.speichern_wartet and self.offen == 0 and not self.geschlossen:
            self.speichern_wartet = False
            ok = self.speichern()
            if self.schliessen_nach_speichern and not self.speichern_wartet:
                self.schliessen_nach_speichern = False
                if ok:
                    self.schliessen()

    def _icon_angekommen(self, nr, art, ziel, pfad):
        self.offen -= 1
        e = next((x for x in self.eintraege if x.nr == nr), None)
        if e is None or e.holt != (art, ziel):
            return
        e.holt = None
        # nur übernehmen, wenn die Kachel noch dasselbe Ziel hat und "automatisch" gilt
        if e.k["icon"] == "auto" and (e.k["art"], e.k["ziel"].strip()) == (art, ziel):
            if pfad is not None:   # gescheitert: kein neuer Versuch bis Art/Ziel sich ändert
                e.roh = pfad
            e.icon_ziel = (art, ziel)
            e.vorschau = None
            if e is self.aktuell:
                self._vorschau_zeigen()
            self._liste_aktualisieren()

    def _nach_vorn(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(300, lambda: None if self.geschlossen else self.root.attributes("-topmost", False))
        self.root.focus_force()

    def _meldung(self, text, fehler=False):
        self.v_meldung.set(text)
        self.lbl_meldung.configure(foreground="#b00020" if fehler else "#1b6e2d")

    # ------------------------------------------------------------------ Allgemein / Speichern
    def _allgemein_laden(self):
        cfg = self.app.cfg
        discord = cfg.get("discord", {})
        hell = cfg.get("helligkeit", {})
        self.v_stumm.set(discord.get("stumm", "ctrl+alt+shift+m"))
        self.v_taub.set(discord.get("taub", "ctrl+alt+shift+d"))
        self.v_tag.set(str(hell.get("tag", 80)))
        self.v_nacht.set(str(hell.get("nacht", 15)))
        self.v_von.set(hell.get("nacht_von", "22:00"))
        self.v_bis.set(hell.get("nacht_bis", "07:00"))
        self.v_gesperrt.set(bool(hell.get("aus_wenn_gesperrt", True)))
        self.v_sprache.set(dict(_SPRACHEN).get(self.sprache, "Deutsch"))

    def _allgemein_lesen(self):
        """(discord, helligkeit, Fehlerliste) aus den Feldern des Reiters Allgemein."""
        fehler = []
        roh = {"stumm": self.v_stumm.get().strip(), "taub": self.v_taub.get().strip()}
        kuerzel = {}
        if not roh["stumm"] or not roh["taub"]:
            fehler.append(self.t("fehler_kuerzel"))
        for schluessel, feld in (("stumm", "feld_stumm"), ("taub", "feld_taub")):
            if not roh[schluessel]:
                continue
            normal = texte.kuerzel_normalisieren(roh[schluessel])
            if normal is None:
                fehler.append(self.t("fehler_kuerzel_ungueltig", feld=self.t(feld).rstrip(":").strip()))
            else:
                kuerzel[schluessel] = normal
        helligkeit = {}
        for schluessel, var in (("tag", self.v_tag), ("nacht", self.v_nacht)):
            text = var.get().strip()
            if text.isdigit() and 0 <= int(text) <= 100:
                helligkeit[schluessel] = int(text)
            elif self.t("fehler_helligkeit") not in fehler:
                fehler.append(self.t("fehler_helligkeit"))
        for schluessel, var in (("nacht_von", self.v_von), ("nacht_bis", self.v_bis)):
            text = var.get().strip()
            if _UHRZEIT.fullmatch(text):
                helligkeit[schluessel] = text
            elif self.t("fehler_zeit") not in fehler:
                fehler.append(self.t("fehler_zeit"))
        helligkeit["aus_wenn_gesperrt"] = bool(self.v_gesperrt.get())
        return kuerzel, helligkeit, fehler

    def _kachel_dict(self, e: _Eintrag) -> dict:
        k = e.k
        return {"id": k["id"], "name": k["name"].strip(), "art": k["art"],
                "ziel": k["ziel"].strip(),
                "ausweich": k["ausweich"].strip() if k["art"] == "adresse" else "",
                "icon": k["icon"], "hintergrund_weg": bool(k["hintergrund_weg"])}

    def speichern(self) -> bool:
        """Prüfen und speichern; bei Fehlern erscheint die Meldung im Fenster und nichts wird geschrieben."""
        self._meldung("")
        kacheln = [self._kachel_dict(e) for e in self.eintraege]
        discord, helligkeit, fehler = self._allgemein_lesen()
        fehler = kacheln_daten.satz_pruefen(kacheln, self.sprache) + fehler
        for e in self.eintraege:
            if e.k["icon"] == "bild" and e.eigen is None and not e.war_bild:
                fehler.append(self.t("fehler_bild_waehlen"))
                break
        if fehler:
            self._meldung("\n".join(dict.fromkeys(fehler)), fehler=True)
            return False
        # Symbole, die noch fehlen oder veraltet sind, jetzt anstoßen; dann warten
        for e in self.eintraege:
            if e.timer:
                self.root.after_cancel(e.timer)
            self._icon_pruefen(e)
        if self.offen:
            self.speichern_wartet = True
            self._meldung(self.t("meldung_icons_warten"))
            return False
        try:
            cfg = self._config_bauen(kacheln, discord, helligkeit)
            self._icons_schreiben(cfg)
            kacheln_daten.config_speichern(cfg, self.ordner / "config.json")
            self._alte_icons_entfernen(cfg)
        except OSError as fehler_os:
            _LOG.exception("Kacheln speichern fehlgeschlagen")
            self._meldung(self.t("fehler_speichern", grund=type(fehler_os).__name__), fehler=True)
            return False
        self.app.config_neu(copy.deepcopy(cfg))
        self._nach_speichern(cfg)
        self.v_stumm.set(discord["stumm"])   # in der gespeicherten (normalisierten) Schreibweise zeigen
        self.v_taub.set(discord["taub"])
        self._ausgang = self._zustand()
        self._meldung(self.t("meldung_gespeichert"))
        return True

    def _config_bauen(self, kacheln, discord, helligkeit) -> dict:
        vergeben = {k["id"] for k in kacheln if k["id"]}
        for e, k in zip(self.eintraege, kacheln):
            if not k["id"]:   # neue Kachel: Kennung einmal vergeben, ändert sich nie wieder
                k["id"] = kacheln_daten.neue_kennung(k["name"], vergeben)
                vergeben.add(k["id"])
            e.k["id"] = k["id"]
        cfg = copy.deepcopy(self.app.cfg)
        cfg["kacheln"] = kacheln
        cfg["sprache"] = self.sprache
        cfg["discord"] = {**cfg.get("discord", {}), **discord}
        cfg["helligkeit"] = {**cfg.get("helligkeit", {}), **helligkeit}
        return cfg

    def _icons_schreiben(self, cfg):
        """Roh-Icons nach icons/<kennung>.png: eigene Bilder verkleinert, geholte aus dem Temp-Ordner."""
        ziel_ordner = self.ordner / "icons"
        ziel_ordner.mkdir(parents=True, exist_ok=True)
        for e, k in zip(self.eintraege, cfg["kacheln"]):
            ziel = ziel_ordner / (k["id"] + ".png")
            if k["icon"] == "bild" and e.eigen is not None:
                bild_laden(e.eigen).save(ziel, "PNG")
            elif k["icon"] == "auto" and e.roh is not None and e.roh.parent != ziel_ordner:
                shutil.copyfile(e.roh, ziel)

    def _alte_icons_entfernen(self, cfg):
        neue = {k["id"] for k in cfg["kacheln"]}
        for kennung in self.alte_ids - neue:
            (self.ordner / "icons" / (kennung + ".png")).unlink(missing_ok=True)

    def _nach_speichern(self, cfg):
        """Das Gespeicherte ist jetzt der Ausgangszustand des Fensters."""
        self.alte_ids = {k["id"] for k in cfg["kacheln"]}
        for e in self.eintraege:
            datei = self.ordner / "icons" / (e.k["id"] + ".png")
            if datei.is_file():
                e.roh = datei
            e.eigen = None
            e.war_bild = e.k["icon"] == "bild"
            e.vorschau = None
            # Nur ein automatisches Symbol zählt als aktuell; ein eigenes Bild nicht.
            e.icon_ziel = (e.k["art"], e.k["ziel"].strip()) if e.k["icon"] == "auto" and datei.is_file() else None
        self._liste_aktualisieren()
        if self.aktuell:
            self._vorschau_zeigen()

    # ------------------------------------------------------------------ Schließen
    def _zustand(self):
        """Alles, was der Nutzer im Fenster ändern kann, als vergleichbarer Wert."""
        return (
            tuple((e.k["id"], e.k["name"].strip(), e.k["art"], e.k["ziel"].strip(),
                   e.k["ausweich"].strip() if e.k["art"] == "adresse" else "",
                   e.k["icon"], bool(e.k["hintergrund_weg"]), e.eigen)
                  for e in self.eintraege),
            (self.v_stumm.get().strip(), self.v_taub.get().strip(), self.v_tag.get().strip(),
             self.v_nacht.get().strip(), self.v_von.get().strip(), self.v_bis.get().strip(),
             bool(self.v_gesperrt.get()), self.sprache),
        )

    def hat_aenderungen(self) -> bool:
        """Gibt es Änderungen, die noch nicht gespeichert sind?"""
        return self._zustand() != self._ausgang

    def _frage_speichern(self):
        """Ja = speichern und schließen (True), Nein = verwerfen (False), Abbrechen = bleiben (None)."""
        return messagebox.askyesnocancel(self.t("frage_titel"), self.t("frage_ungespeichert"),
                                         parent=self.root)

    def _schliessen_gewuenscht(self):
        """Knopf/Kreuz: Wartet gerade ein Speichern auf Symbole, bleibt das Fenster offen
        und schließt nach dem Speichern (ein fehlgeschlagener Abruf zählt als fertig).
        Sonst wird bei ungespeicherten Änderungen gefragt: Ja = speichern, Nein = verwerfen, Abbrechen = bleiben."""
        if self.speichern_wartet:
            self.schliessen_nach_speichern = True
            return
        if self.hat_aenderungen():
            antwort = self._frage_speichern()
            if self.geschlossen or antwort is None:
                return
            if antwort:
                ok = self.speichern()
                if self.speichern_wartet:      # Symbole werden noch geholt: danach speichern und schließen
                    self.schliessen_nach_speichern = True
                    return
                if not ok:                     # Fehler bleiben im Fenster sichtbar
                    return
        self.schliessen()

    def schliessen(self):
        if self.geschlossen:
            return
        self.geschlossen = True
        self.speichern_wartet = False
        shutil.rmtree(self.temp, ignore_errors=True)
        try:
            self.root.destroy()
        except tk.TclError:
            pass


# ---------------------------------------------------------------------- Thread und Einstieg
_sperre = threading.Lock()
_thread = None
_anfragen = queue.Queue()
_fenster_aktuell = None  # das gerade offene Fenster (für Tests)


def _fenster_zeigen(app, ordner):
    """Ein Fenster aufbauen und bis zum Schließen laufen lassen (im Fenster-Thread)."""
    global _fenster_aktuell
    root = tk.Tk()
    fenster = None
    try:
        fenster = KachelFenster(root, app, ordner, _anfragen)
        _fenster_aktuell = fenster
        root.mainloop()
    finally:
        _fenster_aktuell = None
        if fenster is not None:
            fenster.schliessen()
        else:
            root.destroy()
        # Tk-Variablen im Fenster-Thread freigeben (sonst räumt ein fremder Thread sie ab)
        del fenster, root
        gc.collect()


def _thread_lauf(app, ordner):
    global _thread
    while True:
        try:
            _fenster_zeigen(app, ordner)
        except Exception:
            _LOG.exception("Fenster 'Kacheln einrichten' fehlgeschlagen")
        with _sperre:
            if _anfragen.empty():
                _thread = None
                return
            # Ein Aufruf kam, während das Fenster zuging: neu öffnen.
            while not _anfragen.empty():
                _anfragen.get_nowait()


def oeffnen(app, ordner=None) -> None:
    """Fenster öffnen; ist es schon offen, wird es nach vorne geholt."""
    global _thread
    with _sperre:
        if _thread is not None and _thread.is_alive():
            _anfragen.put("vorn")
            return
        while not _anfragen.empty():
            _anfragen.get_nowait()
        _thread = threading.Thread(target=_thread_lauf, args=(app, Path(ordner or ORDNER)),
                                   daemon=True, name="kachelfenster")
        _thread.start()


# ---------------------------------------------------------------------- Vorführung
class _VorfuehrApp:
    """Schein-App für `--demo`: schreibt in einen Temp-Ordner, nicht in die echte config.json."""
    kachel_status = "Demo: Es ist kein Display angeschlossen."

    def __init__(self):
        self.cfg = {
            "version": 2, "sprache": "de", "port": "auto",
            "discord": {"stumm": "ctrl+alt+shift+m", "taub": "ctrl+alt+shift+d"},
            "helligkeit": {"tag": 80, "nacht": 15, "nacht_von": "22:00",
                           "nacht_bis": "07:00", "aus_wenn_gesperrt": True},
            "kacheln": [{"id": "youtube", "name": "YouTube", "art": "adresse",
                         "ziel": "https://www.youtube.com", "ausweich": "",
                         "icon": "auto", "hintergrund_weg": False}],
        }

    def config_neu(self, cfg):
        print("config_neu:", cfg)


def _demo():
    ordner = Path(tempfile.mkdtemp(prefix="kacheln_demo_"))
    try:
        root = tk.Tk()
        KachelFenster(root, _VorfuehrApp(), ordner, None)
        root.mainloop()
    finally:
        shutil.rmtree(ordner, ignore_errors=True)


if __name__ == "__main__":
    if "--demo" in sys.argv:
        _demo()
    else:
        print("Aufruf: py -3.12 fenster.py --demo")
