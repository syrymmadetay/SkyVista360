# -*- coding: utf-8 -*-
"""
Тұрғын үй кешені калькуляторы + 3D
----------------------------------
Ғимарат: қабат (1–100) × подъезд (1–20) × бір қабаттағы пәтер (1–8).
Әр пәтерде бөлмелер бар (коридор, зал, жатын, балалар, асүй, ванна, әжетхана) —
әрқайсысының ұзындығын, енін, терезе санын және есік енін өзіңіз енгізесіз.

Бағдарлама:
  * бөлме бойынша, пәтер бойынша және бүкіл ғимарат бойынша материалды есептейді;
  * 3D форматта көрсетеді: сыртқы көрініс / пәтер / бөлме / қабат / подъезд / бүкіл ғимарат,
    тышқанмен 360° айналдыруға болады;
  * «Сыртқы көрініс» ең көбі 5 подъезді көрсетеді;
  * «Подъездтерге бөлу» батырмасы ғимаратты подъездтерге ажыратады (және қайта біріктіреді).

Іске қосу:  python app.py
"""

import math
import customtkinter as ctk
from tkinter import messagebox

from matplotlib.figure import Figure
from matplotlib.colors import to_rgba, to_hex
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

# ---------------------------------------------------------------
# Тұрақтылар
# ---------------------------------------------------------------
MAX_FLOORS = 100      # ең көп қабат
MAX_ENTR = 20         # ең көп подъезд
MAX_APTS = 8          # бір қабаттағы ең көп пәтер (бір подъезде)
DETAIL_LIMIT = 3000   # осыдан көп жазықтық болса — жеңіл режим (бөлмесіз қорап)
ENT_GAP = 0.2         # подъездтер арасындағы саңылау (м)

# Бөлмелер: (кілт, атауы, ұзындық, ені, терезе саны, есік ені, түрі, әдепкіде қосулы)
# түрі: "dry" — бояу/тұсқағаз/ламинат, "wet" — плитка (ванна, әжетхана)
ROOM_DEFS = [
    ("hall",    "Коридор",          3.0, 1.4, 0, 1.0, "dry", True),
    ("living",  "Зал",              5.0, 4.0, 2, 0.9, "dry", True),
    ("bedroom", "Жатын бөлме",      4.0, 3.5, 1, 0.9, "dry", False),
    ("kids",    "Балалар бөлмесі",  4.0, 3.5, 1, 0.9, "dry", True),
    ("kitchen", "Асүй (кухня)",     3.5, 3.0, 1, 0.9, "dry", True),
    ("bath",    "Ванна бөлмесі",    2.0, 1.7, 0, 0.7, "wet", True),
    ("wc",      "Әжетхана",         1.2, 1.5, 0, 0.7, "wet", True),
]
# Пәтер жоспары: екі қатар. Алдыңғы қатар — көшеге қараған (терезесі алдыңғы қабырғада),
# артқы қатар — іргелес бөлмелер (асүй терезесі артқы қабырғада).
FRONT_KEYS = ["living", "bedroom", "kids"]
BACK_KEYS = ["kitchen", "hall", "bath", "wc"]

# Сыртқы көрініс (қасбет) түстері
FACADE_COLOR = "#eadfc8"   # қабырға (крем)
BASE_COLOR = "#b9a78b"     # бірінші қабат (цоколь)
CORE_COLOR = "#c98f66"     # подъезд жолағы (терракота)
WIN_COLOR = "#5b9fd0"      # терезе әйнегі
DOOR_COLOR = "#4a3626"     # подъезд есігі
ROOF_COLOR = "#555b61"     # шатыр
CANOPY_COLOR = "#3a3f45"   # подъезд үстіндегі қалқан
EXT_LIMIT = 10000          # жазықтық саны осыдан асса, қасбет жеңілдетіледі
EXT_MAX_ENTR = 5           # сыртқы көріністе көрсетілетін ең көп подъезд
SPLIT_GAP = 6.0            # бөлінген кездегі подъездтер арасы (м)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Тұрғын үй калькуляторы + 3D")
        self.geometry("1340x840")
        self.minsize(1140, 740)

        self.entries = {}        # жалпы енгізу өрістері
        self.room_rows = {}      # бөлме кестесінің өрістері
        self.zoom = 1.0
        self.aspect = (1, 1, 1)
        self._spinning = False
        self._pending = None
        self._slider_max = 0
        self.zoom_base = 1.0     # режимге байланысты бастапқы жақындату
        self.last_error = ""
        self.split_gap = 0.0     # подъездтер арасындағы ағымдағы саңылау
        self.split_target = 0.0  # мақсатты саңылау
        self._animating = False

        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_input_panel()
        self._build_result_panel()
        self.draw_scene()

    # ===========================================================
    # ИНТЕРФЕЙС
    # ===========================================================
    def _build_input_panel(self):
        panel = ctk.CTkScrollableFrame(self, width=450, label_text="Деректерді енгізу")
        panel.grid(row=0, column=0, sticky="nsew", padx=(12, 6), pady=12)

        # --- Ғимарат ---
        self._section(panel, "Ғимарат")
        self._field(panel, "floors", f"Қабат саны (1–{MAX_FLOORS})", "10")
        self._field(panel, "entr", f"Подъезд саны (1–{MAX_ENTR})", "5")
        self._field(panel, "apts", f"Бір қабаттағы пәтер (1–{MAX_APTS})", "4")
        self._field(panel, "height", "Қабат биіктігі (м)", "2.7")
        self._field(panel, "core_w", "Баспалдақ торы ені (м)", "3")

        # --- Пәтер бөлмелері: кесте ---
        self._section(panel, "Пәтер бөлмелері (өз өлшеміңізді енгізіңіз)")
        tbl = ctk.CTkFrame(panel, fg_color="transparent")
        tbl.pack(fill="x", padx=4)
        for c, h in enumerate(["Бөлме", "Ұзын. (м)", "Ені (м)", "Терезе", "Есік (м)"]):
            ctk.CTkLabel(tbl, text=h, font=ctk.CTkFont(size=12, weight="bold")
                         ).grid(row=0, column=c, padx=3, pady=2)
        for i, (key, name, L, W, win, door, kind, on) in enumerate(ROOM_DEFS, 1):
            sw = ctk.CTkSwitch(tbl, text=name, width=150, command=self.draw_scene)
            if on:
                sw.select()
            sw.grid(row=i, column=0, sticky="w", padx=3, pady=3)
            row = {"on": sw}
            for c, (k, val) in enumerate((("L", L), ("W", W), ("win", win), ("door", door)), 1):
                e = ctk.CTkEntry(tbl, width=62, justify="center")
                e.insert(0, f"{val:g}")
                e.grid(row=i, column=c, padx=3, pady=3)
                row[k] = e
            self.room_rows[key] = row
        ctk.CTkLabel(panel, text="Қосқыш өшірулі бөлме пәтерге кірмейді.",
                     font=ctk.CTkFont(size=11), text_color="gray").pack(anchor="w", padx=10)

        # --- Терезе / есік ---
        self._section(panel, "Терезе және есік өлшемі (барлығына ортақ)")
        self._field(panel, "win_w", "Терезе ені (м)", "1.4")
        self._field(panel, "win_h", "Терезе биіктігі (м)", "1.4")
        self._field(panel, "door_h", "Есік биіктігі (м)", "2.1")

        # --- Материал ---
        self._section(panel, "Материал параметрлері")
        self._field(panel, "coverage", "Бояу шығыны (м² / литр)", "10")
        self._field(panel, "coats", "Бояу қабаты", "2")
        self._field(panel, "roll_len", "Тұсқағаз ұзындығы (м)", "10.05")
        self._field(panel, "roll_wid", "Тұсқағаз ені (м)", "0.53")
        self._field(panel, "pack_area", "Ламинат қаптамасы (м²)", "2.4")
        self._field(panel, "waste", "Қор / қалдық (%)", "10")
        self.paint_ceiling = ctk.CTkSwitch(panel, text="Төбені де бояу")
        self.paint_ceiling.pack(anchor="w", padx=10, pady=(10, 4))

    def _build_result_panel(self):
        right = ctk.CTkFrame(self)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(right, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 0))
        ctk.CTkLabel(top, text="Тақырып:").pack(side="left")
        ctk.CTkOptionMenu(top, values=["Қараңғы", "Жарық", "Жүйе"], width=110,
                          command=self.change_theme).pack(side="left", padx=8)

        self.tabs = ctk.CTkTabview(right)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)
        self.tabs.add("Нәтиже")
        self.tabs.add("3D көрініс")

        self.result_box = ctk.CTkTextbox(
            self.tabs.tab("Нәтиже"), font=("Consolas", 13), wrap="none")
        self.result_box.pack(fill="both", expand=True)
        self._set_text(self.result_box, "Деректерді енгізіп, «Есептеу» батырмасын басыңыз.")

        self._build_3d_tab(self.tabs.tab("3D көрініс"))

        btns = ctk.CTkFrame(right, fg_color="transparent")
        btns.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))
        ctk.CTkButton(btns, text="Есептеу", command=self.show_result).pack(side="left", padx=4)
        ctk.CTkButton(btns, text="3D көрсету", command=self.show_3d,
                      fg_color="#8a5cc2", hover_color="#6d479b").pack(side="left", padx=4)

    def _build_3d_tab(self, tab):
        ctrl = ctk.CTkFrame(tab, fg_color="transparent")
        ctrl.pack(fill="x", pady=(0, 4))

        # 1-жол: режим
        ctk.CTkLabel(ctrl, text="Көрсету:").grid(row=0, column=0, padx=4)
        modes = ["Сыртқы көрініс", "Пәтер", "Бір қабат", "Подъезд", "Бүкіл ғимарат"]
        modes += [f"Бөлме: {d[1]}" for d in ROOM_DEFS]
        self.view_menu = ctk.CTkOptionMenu(ctrl, values=modes, width=190,
                                           command=lambda _v: self.draw_scene())
        self.view_menu.set("Сыртқы көрініс")
        self.view_menu.grid(row=0, column=1, padx=4)
        self.ceiling_switch = ctk.CTkSwitch(ctrl, text="Төбесімен", command=self.draw_scene)
        self.ceiling_switch.grid(row=0, column=2, padx=10)
        self.spin_switch = ctk.CTkSwitch(ctrl, text="360° автоайналу", command=self.toggle_spin)
        self.spin_switch.grid(row=0, column=3, padx=10)
        ctk.CTkButton(ctrl, text="Қалпына келтіру", width=110,
                      command=self.reset_view).grid(row=0, column=4, padx=4)
        self.split_btn = ctk.CTkButton(ctrl, text="Подъездтерге бөлу", width=150,
                                       fg_color="#c27a3a", hover_color="#9c6130",
                                       command=self.toggle_split)
        self.split_btn.grid(row=0, column=5, padx=4)

        # 2-жол: айналу жүгірткілері
        ctk.CTkLabel(ctrl, text="Айналу 360°:").grid(row=1, column=0, padx=4, pady=2)
        self.azim_slider = ctk.CTkSlider(ctrl, from_=0, to=360, width=260, command=self._on_slider)
        self.azim_slider.set(300)
        self.azim_slider.grid(row=1, column=1, columnspan=2, padx=4, sticky="w")
        ctk.CTkLabel(ctrl, text="Биіктік бұрышы:").grid(row=1, column=3, padx=4)
        self.elev_slider = ctk.CTkSlider(ctrl, from_=0, to=90, width=160, command=self._on_slider)
        self.elev_slider.set(25)
        self.elev_slider.grid(row=1, column=4, padx=4, sticky="w")

        # 3-жол: жоғарғы қабат (подъезд және ғимарат режимінде)
        self.floor_label = ctk.CTkLabel(ctrl, text="Жоғарғы қабат: 10", width=140, anchor="w")
        self.floor_label.grid(row=2, column=0, padx=4, pady=2)
        self.floor_slider = ctk.CTkSlider(ctrl, from_=1, to=2, number_of_steps=1, width=420,
                                          command=self._on_floor_slider)
        self.floor_slider.set(1)
        self.floor_slider.grid(row=2, column=1, columnspan=4, padx=4, sticky="w")

        self.fig = Figure(figsize=(6, 5), dpi=110)
        self.ax = self.fig.add_subplot(111, projection="3d")
        # ось бүкіл кадрды алады: жақындатқанда ғимарат қиылмайды
        self.fig.subplots_adjust(left=0, right=1, bottom=0, top=0.96)
        self.canvas = FigureCanvasTkAgg(self.fig, master=tab)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.canvas.mpl_connect("button_release_event", self._sync_sliders)
        self.canvas.mpl_connect("scroll_event", self._on_scroll)

    # --- Көмекші функциялар ---
    def _section(self, parent, text):
        ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=15, weight="bold")
                     ).pack(anchor="w", padx=10, pady=(14, 4))

    def _field(self, parent, key, label, default):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=6, pady=2)
        ctk.CTkLabel(row, text=label, anchor="w").pack(side="left", padx=4)
        entry = ctk.CTkEntry(row, width=90, justify="right")
        entry.insert(0, default)
        entry.pack(side="right", padx=4)
        self.entries[key] = entry

    @staticmethod
    def _set_text(box, text):
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", text)
        box.configure(state="disabled")

    def change_theme(self, value):
        ctk.set_appearance_mode({"Қараңғы": "dark", "Жарық": "light", "Жүйе": "system"}[value])
        self.draw_scene()

    # ===========================================================
    # ДЕРЕКТЕРДІ ОҚУ
    # ===========================================================
    @staticmethod
    def _num_from(entry, label, allow_zero=True):
        """Енгізу өрісінен санды оқиды (үтір де, нүкте де болады)."""
        raw = entry.get().strip().replace(",", ".")
        try:
            v = float(raw)
        except ValueError:
            raise ValueError(f"«{label}» өрісіне сан енгізіңіз.")
        if v < 0 or (v == 0 and not allow_zero):
            raise ValueError(f"«{label}» мәні дұрыс емес (оң сан болуы керек).")
        return v

    def _num(self, key, label, allow_zero=True):
        return self._num_from(self.entries[key], label, allow_zero)

    def _int(self, key, label, lo, hi):
        v = self._num(key, label, False)
        if v != int(v) or not lo <= v <= hi:
            raise ValueError(f"«{label}» {lo}–{hi} аралығындағы бүтін сан болуы керек.")
        return int(v)

    def read_inputs(self, silent=False):
        """Барлық өрісті оқиды. Қате болса None (silent=False болса — хабарлама шығарады)."""
        try:
            P = {
                "floors": self._int("floors", "Қабат саны", 1, MAX_FLOORS),
                "entr": self._int("entr", "Подъезд саны", 1, MAX_ENTR),
                "apts": self._int("apts", "Пәтер саны", 1, MAX_APTS),
                "H": self._num("height", "Қабат биіктігі", False),
                "core_w": self._num("core_w", "Баспалдақ торы ені"),
            }
            H = P["H"]
            m = {
                "win_w": self._num("win_w", "Терезе ені", False),
                "win_h": self._num("win_h", "Терезе биіктігі", False),
                "door_h": self._num("door_h", "Есік биіктігі", False),
                "coverage": self._num("coverage", "Бояу шығыны", False),
                "coats": self._num("coats", "Бояу қабаты", False),
                "roll_len": self._num("roll_len", "Орам ұзындығы", False),
                "roll_wid": self._num("roll_wid", "Орам ені", False),
                "pack_area": self._num("pack_area", "Ламинат қаптамасы", False),
                "waste": self._num("waste", "Қор (%)") / 100,
                "paint_ceiling": bool(self.paint_ceiling.get()),
            }
            if int(m["roll_len"] // H) < 1:
                raise ValueError("Тұсқағаз орамының ұзындығы қабат биіктігінен қысқа.")

            rooms = []
            for key, name, *_rest in ROOM_DEFS:
                row = self.room_rows[key]
                if not row["on"].get():
                    continue
                kind = next(d[6] for d in ROOM_DEFS if d[0] == key)
                win = self._num_from(row["win"], f"{name}: терезе саны")
                if win != int(win):
                    raise ValueError(f"«{name}: терезе саны» бүтін сан болуы керек.")
                front = key in FRONT_KEYS
                rooms.append({
                    "key": key, "name": name, "kind": kind, "H": H,
                    "L": self._num_from(row["L"], f"{name}: ұзындық", False),
                    "W": self._num_from(row["W"], f"{name}: ені", False),
                    "win_n": int(win),
                    "door_w": self._num_from(row["door"], f"{name}: есік ені", False),
                    "win_w": m["win_w"], "win_h": m["win_h"], "door_h": m["door_h"],
                    # терезе мен есік қай қабырғада (front: y=0 жағы, back: қарсы жағы)
                    "win_side": "front" if front else "back",
                    "door_side": "back" if (front or key == "hall") else "front",
                })
            if not rooms:
                raise ValueError("Кемінде бір бөлмені қосыңыз.")
        except ValueError as err:
            self.last_error = str(err)
            if not silent:
                messagebox.showerror("Қате", str(err))
            return None
        P["mat"], P["rooms"] = m, rooms
        return P

    # ===========================================================
    # ЖОСПАР (ЛЭЙАУТ)
    # ===========================================================
    @staticmethod
    def layout_apartment(rooms):
        """
        Пәтер жоспары екі қатармен: алдыңғы (зал, жатын, балалар) және артқы
        (асүй, коридор, ванна, әжетхана). Қайтарады: ([(бөлме, x, y)], ені, тереңдігі).
        """
        front = sorted((r for r in rooms if r["key"] in FRONT_KEYS),
                       key=lambda r: FRONT_KEYS.index(r["key"]))
        back = sorted((r for r in rooms if r["key"] in BACK_KEYS),
                      key=lambda r: BACK_KEYS.index(r["key"]))
        d1 = max((r["W"] for r in front), default=0.0)
        placed, x = [], 0.0
        for r in front:
            placed.append((r, x, 0.0))
            x += r["L"]
        w1, x = x, 0.0
        for r in back:
            placed.append((r, x, d1))
            x += r["L"]
        d2 = max((r["W"] for r in back), default=0.0)
        return placed, max(w1, x), d1 + d2

    @staticmethod
    def layout_entrance(apts, aw, ad, core_w):
        """
        Бір подъездтің қабаты: пәтерлер екі қатарға, баспалдақ торы ортасында.
        Қайтарады: ([(x, y)] пәтерлер, торның x-і, ені, тереңдігі).
        """
        cols = apts if apts <= 2 else math.ceil(apts / 2)
        rows = math.ceil(apts / cols)
        left = cols // 2
        pos = []
        for k in range(apts):
            c, rw = k % cols, k // cols
            pos.append((c * aw + (core_w if c >= left else 0.0), rw * ad))
        return pos, left * aw, cols * aw + core_w, rows * ad

    # ===========================================================
    # МАТЕРИАЛ ЕСЕБІ
    # ===========================================================
    @staticmethod
    def room_materials(r, m):
        """Бір бөлменің материалы (бөлшек сандармен; бүтінге ең соңында дөңгелектейміз)."""
        L, W, H = r["L"], r["W"], r["H"]
        area = L * W
        perim = 2 * (L + W)
        openings = r["door_w"] * m["door_h"] + r["win_n"] * m["win_w"] * m["win_h"]
        walls = max(0.0, perim * H - openings)
        k = 1 + m["waste"]
        ceil_paint = area * m["coats"] / m["coverage"] * k if m["paint_ceiling"] else 0.0
        out = {"area": area, "walls": walls, "vol": area * H, "paint": ceil_paint,
               "rolls": 0.0, "packs": 0.0, "plinth": 0.0, "tile": 0.0}
        if r["kind"] == "wet":      # ванна, әжетхана: қабырға мен еденге плитка
            out["tile"] = (walls + area) * k
            return out
        strips = math.ceil(perim / m["roll_wid"])
        per_roll = int(m["roll_len"] // H)
        out["paint"] += walls * m["coats"] / m["coverage"] * k
        out["rolls"] = strips / per_roll
        out["packs"] = area * k / m["pack_area"]
        out["plinth"] = max(0.0, perim - r["door_w"])
        return out

    def show_result(self):
        P = self.read_inputs()
        if P is None:
            return
        m, rooms = P["mat"], P["rooms"]
        E, F, A, H = P["entr"], P["floors"], P["apts"], P["H"]
        placed, aw, ad = self.layout_apartment(rooms)
        _, _, EW, ED = self.layout_entrance(A, aw, ad, P["core_w"])

        rows = [(r, self.room_materials(r, m)) for r in rooms]
        keys = ("area", "walls", "paint", "rolls", "packs", "plinth", "tile", "vol")
        tot = {k: sum(x[k] for _, x in rows) for k in keys}

        hdr = (f"{'Бөлме':<17}{'Еден':>7}{'Қабыр.':>8}{'Бояу':>7}{'Тұсқ.':>7}"
               f"{'Ламин.':>8}{'Плинт.':>8}{'Плитк.':>8}")
        unit = (f"{'':<17}{'м²':>7}{'м²':>8}{'литр':>7}{'орам':>7}"
                f"{'қапт.':>8}{'м':>8}{'м²':>8}")
        line = "-" * len(hdr)
        t = [f"БІР ПӘТЕР ({len(rooms)} бөлме)", line, hdr, unit, line]
        for r, x in rows:
            t.append(f"{r['name']:<17}{x['area']:>7.1f}{x['walls']:>8.1f}{x['paint']:>7.1f}"
                     f"{x['rolls']:>7.1f}{x['packs']:>8.1f}{x['plinth']:>8.1f}{x['tile']:>8.1f}")
        t += [line,
              f"{'БАРЛЫҒЫ':<17}{tot['area']:>7.1f}{tot['walls']:>8.1f}{tot['paint']:>7.1f}"
              f"{tot['rolls']:>7.1f}{tot['packs']:>8.1f}{tot['plinth']:>8.1f}{tot['tile']:>8.1f}",
              "",
              f"Пәтер габариті: {aw:.1f} × {ad:.1f} м ({aw * ad:.1f} м²), "
              f"бөлмелер ауданы: {tot['area']:.1f} м²"]

        N = E * F * A
        b_len = E * EW + (E - 1) * ENT_GAP
        t += ["", "ҒИМАРАТ", line,
              f"Құрамы: {E} подъезд × {F} қабат × {A} пәтер = {N} пәтер",
              f"Габарит: {b_len:.1f} × {ED:.1f} м, биіктігі {F * H:.1f} м",
              f"Пәтерлердің жалпы ауданы: {tot['area'] * N:,.0f} м²".replace(",", " "),
              f"Көлемі (пәтерлер): {tot['vol'] * N:,.0f} м³".replace(",", " "),
              "",
              "МАТЕРИАЛ (барлық пәтерге, бүтінге дөңгелектелген)", line,
              f"Бояу:        {math.ceil(tot['paint'] * N):,} литр".replace(",", " "),
              f"Тұсқағаз:    {math.ceil(tot['rolls'] * N):,} орам".replace(",", " "),
              f"Ламинат:     {math.ceil(tot['packs'] * N):,} қаптама".replace(",", " "),
              f"Плинтус:     {tot['plinth'] * N:,.0f} м "
              f"(~{math.ceil(tot['plinth'] * N / 2.5):,} тақтай по 2.5 м)".replace(",", " "),
              f"Плитка:      {tot['tile'] * N:,.0f} м²".replace(",", " "),
              "",
              "Ескерту: бояу мен тұсқағазды қабырғаға қайсысын қолдансаңыз, соны алыңыз",
              "(екеуі де есептеледі). Баспалдақ торы материалға кірмейді."]
        self._set_text(self.result_box, "\n".join(t))
        self.tabs.set("Нәтиже")

    # ===========================================================
    # 3D КӨРІНІС
    # ===========================================================
    def show_3d(self):
        if self.read_inputs() is None:
            return
        self.tabs.set("3D көрініс")
        self.draw_scene()

    def _floor_value(self):
        return int(round(self.floor_slider.get()))

    def _update_floor_label(self):
        self.floor_label.configure(text=f"Жоғарғы қабат: {self._floor_value()}")

    def _sync_floor_slider(self, P):
        """Жүгірткі диапазонын қабат санына сәйкестендіру."""
        hi = max(2, P["floors"])
        if hi != self._slider_max:
            self._slider_max = hi
            self.floor_slider.configure(to=hi, number_of_steps=hi - 1)
            self.floor_slider.set(hi)
        self._update_floor_label()

    def _on_floor_slider(self, _v=None):
        """Қайта салуды кідіртеміз: жүгірткіні жылдам сүйреген кезде қатпау үшін."""
        self._update_floor_label()
        if self._pending:
            self.after_cancel(self._pending)
        self._pending = self.after(120, self.draw_scene)

    @staticmethod
    def _items_on_wall(n, wall_len, item_w):
        """Есік/терезелерді қабырға бойымен тең орналастыру: [(a, b), ...]."""
        if n <= 0:
            return []
        slot = wall_len / (n + 1)
        w = min(item_w, slot * 0.9)
        return [(slot * (i + 1) - w / 2, slot * (i + 1) + w / 2) for i in range(n)]

    def _draw_box(self, add, ox, oy, oz, L, W, H, floor_color="#c8a97e", wall_color="#9ec5e8"):
        """Еден + төрт қабырға."""
        edge = "#555555"
        add([(ox, oy, oz), (ox + L, oy, oz), (ox + L, oy + W, oz), (ox, oy + W, oz)],
            floor_color, 0.95, edge)
        for w in (
            [(ox, oy, oz), (ox + L, oy, oz), (ox + L, oy, oz + H), (ox, oy, oz + H)],
            [(ox, oy + W, oz), (ox + L, oy + W, oz), (ox + L, oy + W, oz + H), (ox, oy + W, oz + H)],
            [(ox, oy, oz), (ox, oy + W, oz), (ox, oy + W, oz + H), (ox, oy, oz + H)],
            [(ox + L, oy, oz), (ox + L, oy + W, oz), (ox + L, oy + W, oz + H), (ox + L, oy, oz + H)],
        ):
            add(w, wall_color, 0.28, edge)

    def _draw_room(self, add, r, ox, oy, oz, show_ceiling):
        """Бөлме: қорап + бір есік + терезелер."""
        L, W, H = r["L"], r["W"], r["H"]
        self._draw_box(add, ox, oy, oz, L, W, H)
        if show_ceiling:
            z = oz + H
            add([(ox, oy, z), (ox + L, oy, z), (ox + L, oy + W, z), (ox, oy + W, z)],
                "#dddddd", 0.55, "#555555")

        dh = min(r["door_h"], H * 0.95)
        y = oy - 0.01 if r["door_side"] == "front" else oy + W + 0.01
        for a, b in self._items_on_wall(1, L, r["door_w"]):
            add([(ox + a, y, oz), (ox + b, y, oz), (ox + b, y, oz + dh), (ox + a, y, oz + dh)],
                "#8b5a2b", 0.95, "#3d2812")

        wh = min(r["win_h"], H * 0.8)
        z0 = oz + min(0.9, max(0.0, H - wh - 0.1))
        y = oy - 0.01 if r["win_side"] == "front" else oy + W + 0.01
        for a, b in self._items_on_wall(r["win_n"], L, r["win_w"]):
            add([(ox + a, y, z0), (ox + b, y, z0), (ox + b, y, z0 + wh), (ox + a, y, z0 + wh)],
                "#58b8ff", 0.75, "#1f6fa8")

    # ------------------- СЫРТҚЫ КӨРІНІС (ЖК қасбеті) -------------------
    @staticmethod
    def _shade(color, f):
        """Түсті жарықтандыру коэффициентіне (f) көбейту: қабырғалар бағытына қарай күңгірттенеді."""
        r, g, b, _ = to_rgba(color)
        return to_hex((min(1.0, r * f), min(1.0, g * f), min(1.0, b * f)))

    def _solid_box(self, add, x, y, z, L, W, Hh, color):
        """Бүтін (мөлдір емес) қорап: төбесі және төрт қабырғасы."""
        faces = [
            ([(x, y, z + Hh), (x + L, y, z + Hh), (x + L, y + W, z + Hh), (x, y + W, z + Hh)], 1.1),
            ([(x, y, z), (x + L, y, z), (x + L, y, z + Hh), (x, y, z + Hh)], 1.0),
            ([(x, y + W, z), (x + L, y + W, z), (x + L, y + W, z + Hh), (x, y + W, z + Hh)], 0.9),
            ([(x, y, z), (x, y + W, z), (x, y + W, z + Hh), (x, y, z + Hh)], 0.8),
            ([(x + L, y, z), (x + L, y + W, z), (x + L, y + W, z + Hh), (x + L, y, z + Hh)], 0.8),
        ]
        for v, f in faces:
            c = self._shade(color, f)
            add(v, c, 1.0, c, 0.6)

    def _balcony(self, add, xa, xb, oz):
        """Балкон: плита + шыны қоршау (алдыңғы қасбетке шығып тұрады)."""
        d = 1.2
        slab = self._shade("#d8d0c0", 1.0)
        add([(xa, -d, oz), (xb, -d, oz), (xb, 0, oz), (xa, 0, oz)], slab, 1.0, "#8d8575")
        add([(xa, -d, oz - 0.15), (xb, -d, oz - 0.15), (xb, -d, oz), (xa, -d, oz)],
            self._shade("#d8d0c0", 0.9), 1.0, "#8d8575")
        for v in ([(xa, -d, oz), (xb, -d, oz), (xb, -d, oz + 1.0), (xa, -d, oz + 1.0)],
                  [(xa, -d, oz), (xa, 0, oz), (xa, 0, oz + 1.0), (xa, -d, oz + 1.0)],
                  [(xb, -d, oz), (xb, 0, oz), (xb, 0, oz + 1.0), (xb, -d, oz + 1.0)]):
            add(v, "#8ecae6", 0.45, "#4f8aa8")

    def _facade_floor(self, add, y, dx, EW, oz, H, wins, core, f, win_h):
        """
        Бір қабаттың бір қасбеті. Қабырға мен терезе бір-бірін жаппайтын
        төртбұрыштардан құралады (мөлдір емес беттердің сұрыпталу қатесін болдырмау үшін).
        wins: [(a, b, "win"|"door")] — подъезд ішіндегі x аралықтары.
        """
        z0, z1 = oz, oz + H
        wh = min(win_h, H * 0.55)
        w0 = oz + max(0.3, (H - wh) / 2)
        w1 = w0 + wh
        dh = min(2.2, H * 0.85)
        base = BASE_COLOR if oz == 0 else FACADE_COLOR

        def put(xa, xb, za, zb, color, edge=None, lw=None):
            c = self._shade(color, f)
            add([(dx + xa, y, za), (dx + xb, y, za), (dx + xb, y, zb), (dx + xa, y, zb)],
                c, 1.0, edge or c, lw)

        def wall(xa, xb, za, zb):
            # подъезд жолағын басқа түспен бояу үшін шекарада бөлеміз
            cuts = [xa] + [c for c in (core or ()) if xa < c < xb] + [xb]
            for i in range(len(cuts) - 1):
                a, b = cuts[i], cuts[i + 1]
                inside = core and core[0] <= (a + b) / 2 <= core[1]
                put(a, b, za, zb, CORE_COLOR if inside else base)

        segs, cur = [], 0.0
        for a, b, kind in sorted(wins):
            a = max(a, cur)
            if b <= a:
                continue
            if a > cur:
                segs.append(("wall", cur, a))
            segs.append((kind, a, b))
            cur = b
        if cur < EW:
            segs.append(("wall", cur, EW))

        for kind, xa, xb in segs:
            if kind == "wall":
                wall(xa, xb, z0, z1)
            elif kind == "door":
                put(xa, xb, z0, z0 + dh, DOOR_COLOR)
                wall(xa, xb, z0 + dh, z1)
            else:
                wall(xa, xb, z0, w0)
                put(xa, xb, w0, w1, WIN_COLOR, self._shade("#f2efe6", f), 1.4)
                wall(xa, xb, w1, z1)

    def _draw_exterior(self, add, fg_labels, P, placed, pos, core_x, EW, ED):
        """
        Тұрғын кешеннің сыртқы көрінісі: мөлдір емес қасбет, терезелер, балкондар,
        подъезд есіктері мен қалқандары, шатыр. Ең көбі EXT_MAX_ENTR подъезд.
        Қайтарады: жеңіл режим қосылды ма.
        """
        H, F, core_w = P["H"], P["floors"], P["core_w"]
        ents = min(P["entr"], EXT_MAX_ENTR)
        gap = self.split_gap
        split = gap > 0.01
        Ht = F * H
        cx = core_x + core_w / 2
        core = (core_x, core_x + core_w) if core_w > 0 else None
        rows = len({py for _, py in pos})

        # Қасбеттегі терезелердің x аралықтары (пәтер жоспарынан алынады)
        front_w, back_w, balconies = [], [], []
        for px, py in pos:
            for r, ox, oy in placed:
                if r["key"] == "living" and py == 0:
                    balconies.append((px + ox + 0.4, px + ox + r["L"] - 0.4))
                if r["win_n"] <= 0:
                    continue
                for a, b in self._items_on_wall(r["win_n"], r["L"], r["win_w"]):
                    seg = (px + ox + a, px + ox + b, "win")
                    if py == 0 and r["win_side"] == "front":
                        front_w.append(seg)
                    if rows == 1 and r["win_side"] == "back":
                        back_w.append(seg)
                    elif rows > 1 and py > 0 and r["win_side"] == "front":
                        back_w.append(seg)    # артқы қатар пәтерлері артқы қасбетке қарайды

        n_f, n_b = len(front_w) + 1, len(back_w) + 1
        est = (4 * (n_f + n_b) + 2 + 5 * len(balconies)) * F * ents
        lite = est > EXT_LIMIT

        zone = [(0.3, EW - 0.3)]
        for e in range(ents):
            dx = e * (EW + gap)
            # ішкі қатты дене (жеке қабат): қасбет жіктерінен қара фон көрінбеу үшін
            self._back.append((dx + 0.04, 0.04, 0.0, EW - 0.08, ED - 0.08, Ht - 0.05))
            for lv in range(F):
                oz = lv * H
                for side in ("front", "back"):
                    y = 0.0 if side == "front" else ED
                    f = 1.0 if side == "front" else 0.9
                    if lite:      # жеңіл режим: бүкіл ені бойынша бір терезе жолағы
                        if side == "front" and lv == 0:
                            ws = [(0.3, cx - 1.2, "win"), (cx - 0.9, cx + 0.9, "door"),
                                  (cx + 1.2, EW - 0.3, "win")]
                        else:
                            ws = [(a, b, "win") for a, b in zone]
                        self._facade_floor(add, y, dx, EW, oz, H, ws, None, f, P["mat"]["win_h"])
                    else:
                        ws = list(front_w if side == "front" else back_w)
                        if side == "front" and lv == 0:
                            ws.append((cx - 0.9, cx + 0.9, "door"))     # подъезд есігі
                        else:
                            ws.append((cx - 0.45, cx + 0.45, "win"))    # баспалдақ терезесі
                        self._facade_floor(add, y, dx, EW, oz, H, ws, core, f, P["mat"]["win_h"])
                        if side == "front" and lv >= 1:
                            for xa, xb in balconies:
                                self._balcony(add, dx + xa, dx + xb, oz)

                # жақ қабырғалар: бөлінгенде әр подъездтің екі жағы да жабылады
                col = self._shade(BASE_COLOR if lv == 0 else FACADE_COLOR, 0.8)
                if split or e == 0:
                    add([(dx, 0, oz), (dx, ED, oz), (dx, ED, oz + H), (dx, 0, oz + H)], col, 1.0, col)
                if split or e == ents - 1:
                    x = dx + EW
                    add([(x, 0, oz), (x, ED, oz), (x, ED, oz + H), (x, 0, oz + H)], col, 1.0, col)

            # шатыр, төбе қаптамасы, лифт бөлмесі, подъезд қалқаны
            roof = self._shade(ROOF_COLOR, 1.0)
            add([(dx, 0, Ht), (dx + EW, 0, Ht), (dx + EW, ED, Ht), (dx, ED, Ht)], roof, 1.0, roof)
            if split:
                self._solid_box(add, dx - 0.15, -0.15, Ht, EW + 0.3, ED + 0.3, 0.3, ROOF_COLOR)
            elif e == 0:
                self._solid_box(add, -0.15, -0.15, Ht, ents * EW + 0.3, ED + 0.3, 0.3, ROOF_COLOR)
            self._solid_box(add, dx + core_x + 0.2, ED / 2 - 1.2, Ht + 0.3,
                            max(0.5, core_w - 0.4), 2.4, 2.6, FACADE_COLOR)
            self._solid_box(add, dx + cx - 1.8, -1.3, min(2.5, H * 0.9), 3.6, 1.3, 0.15, CANOPY_COLOR)
            fg_labels.append((dx + cx, -3.0, 0.2, f"{e + 1}-подъезд"))
        return lite

    def _setup_ground(self, ax, color):
        """Ғимарат астына жер (шалғын): ең төменгі панельді бояймыз, қалған осьтерді жасырамыз."""
        ax.set_axis_on()
        ax.grid(False)
        for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
            axis.set_ticks([])
            axis.set_pane_color((0, 0, 0, 0))
            try:
                axis.line.set_visible(False)
            except AttributeError:
                pass
        ax.zaxis.set_pane_color(to_rgba(color, 1.0))

    def draw_scene(self):
        """3D көріністі қайта салу."""
        self._pending = None
        P = self.read_inputs(silent=True)

        dark = ctk.get_appearance_mode() == "Dark"
        bg, fg = ("#242424", "#e6e6e6") if dark else ("#f2f2f2", "#222222")
        self.fig.patch.set_facecolor(bg)
        ax = self.ax
        ax.clear()
        ax.set_facecolor(bg)
        ax.set_axis_off()

        if P is None:
            ax.set_title("Деректерде қате: " + self.last_error, color=fg, fontsize=9)
            self.canvas.draw_idle()
            return
        self._sync_floor_slider(P)

        mode = self.view_menu.get()
        H, rooms = P["H"], P["rooms"]
        placed, aw, ad = self.layout_apartment(rooms)
        show_ceiling = bool(self.ceiling_switch.get())

        verts, fcs, ecs, lws, labels, fg_labels = [], [], [], [], [], []
        exterior = mode == "Сыртқы көрініс"
        self._back = []
        ax.computed_zorder = not exterior   # сыртқы көрініста қабаттар реті қатаң
        xlo = ylo = 0.0         # сыртқы көрініста шалғын үшін өріс қосылады
        extra_z = 0.0

        def add(v, color, alpha, edge, lw=None):
            verts.append(v)
            fcs.append(to_rgba(color, alpha))
            ecs.append(edge)
            lws.append(lw)

        title, note = mode, ""
        levels, envelope = 1, False
        xmax = ymax = 1.0

        if exterior:
            ents, levels = min(P["entr"], EXT_MAX_ENTR), P["floors"]
            pos, core_x, EW, ED = self.layout_entrance(P["apts"], aw, ad, P["core_w"])
            lite = self._draw_exterior(add, fg_labels, P, placed, pos, core_x, EW, ED)
            self._setup_ground(ax, "#3d5a36" if dark else "#a6d48f")
            margin = 10.0
            xlo = ylo = -margin
            xmax = ents * EW + (ents - 1) * self.split_gap + margin
            ymax = ED + margin
            extra_z = 3.0
            title = f"Сыртқы көрініс: {ents} подъезд × {levels} қабат, биіктігі {levels * H:.1f} м"
            if P["entr"] > EXT_MAX_ENTR:
                title += f" (барлығы {P['entr']}, {EXT_MAX_ENTR} көрсетілген)"
            if self.split_gap > 0.01:
                title += " | подъездтер бөлінген"
            if lite:
                note = " | жеңіл режим (терезелер жолақ болып көрсетіледі)"

        elif mode == "Пәтер":
            for r, ox, oy in placed:
                self._draw_room(add, r, ox, oy, 0.0, show_ceiling)
                labels.append((ox + r["L"] / 2, oy + r["W"] / 2, 0.02,
                               f"{r['name']}\n{r['L']:g}×{r['W']:g} м"))
            xmax, ymax = aw, ad
            title = f"Пәтер: {aw:.1f} × {ad:.1f} м"

        elif mode.startswith("Бөлме: "):
            name = mode[len("Бөлме: "):]
            r = next((x for x in rooms if x["name"] == name), None)
            if r is None:
                ax.set_title(f"«{name}» өшірулі — сол жақтағы қосқышты қосыңыз", color=fg, fontsize=10)
                self.canvas.draw_idle()
                return
            self._draw_room(add, r, 0.0, 0.0, 0.0, show_ceiling)
            labels.append((r["L"] / 2, r["W"] / 2, 0.02,
                           f"{r['name']}\n{r['L'] * r['W']:.1f} м²"))
            xmax, ymax = r["L"], r["W"]
            title = f"{name}: {r['L']:g} × {r['W']:g} м"

        else:   # "Бір қабат", "Подъезд", "Бүкіл ғимарат"
            ents = 1 if mode == "Подъезд" else P["entr"]
            levels = 1 if mode == "Бір қабат" else min(self._floor_value(), P["floors"])
            pos, core_x, EW, ED = self.layout_entrance(P["apts"], aw, ad, P["core_w"])

            apt_polys = sum(1 + 4 + 1 + r["win_n"] for r in rooms)
            est = (P["apts"] * apt_polys + 5) * ents * levels
            envelope = mode in ("Подъезд", "Бүкіл ғимарат") and est > DETAIL_LIMIT
            label_apts = (not envelope) and ents * levels * P["apts"] <= 40

            for e in range(ents):
                dx = e * (EW + ENT_GAP)
                for lv in range(levels):
                    oz = lv * H
                    if envelope:
                        # жеңіл режим: бір қабат = бір қорап + терезе жолағы
                        self._draw_box(add, dx, 0.0, oz, EW, ED, H)
                        for y in (-0.01, ED + 0.01):
                            add([(dx + 0.3, y, oz + 0.9), (dx + EW - 0.3, y, oz + 0.9),
                                 (dx + EW - 0.3, y, oz + 2.1), (dx + 0.3, y, oz + 2.1)],
                                "#58b8ff", 0.7, "#1f6fa8")
                        continue
                    # баспалдақ торы
                    self._draw_box(add, dx + core_x, 0.0, oz, P["core_w"], ED, H,
                                   "#b9b9b9", "#d8b4b4")
                    for k, (px, py) in enumerate(pos):
                        for r, ox, oy in placed:
                            self._draw_room(add, r, dx + px + ox, py + oy, oz, show_ceiling)
                        if label_apts:
                            num = e * P["floors"] * P["apts"] + lv * P["apts"] + k + 1
                            labels.append((dx + px + aw / 2, py + ad / 2, oz + 0.02, f"№{num}"))

            xmax, ymax = ents * EW + (ents - 1) * ENT_GAP, ED
            title = {"Бір қабат": f"Типтік қабат ({P['entr']} подъезд)",
                     "Подъезд": f"1 подъезд (1–{levels} қабат)",
                     "Бүкіл ғимарат": f"Бүкіл ғимарат: {P['entr']} подъезд, 1–{levels} қабат"}[mode]
            if envelope:
                note = " | жеңіл режим: бөлмелерді көру үшін «Бір қабат» немесе «Пәтер» таңдаңыз"

        if self._back:
            bv, bf = [], []
            for x, y, z, L, W, Hh in self._back:
                for v in ([(x, y, z), (x + L, y, z), (x + L, y + W, z), (x, y + W, z)],
                          [(x, y, z + Hh), (x + L, y, z + Hh), (x + L, y + W, z + Hh), (x, y + W, z + Hh)],
                          [(x, y, z), (x + L, y, z), (x + L, y, z + Hh), (x, y, z + Hh)],
                          [(x, y + W, z), (x + L, y + W, z), (x + L, y + W, z + Hh), (x, y + W, z + Hh)],
                          [(x, y, z), (x, y + W, z), (x, y + W, z + Hh), (x, y, z + Hh)],
                          [(x + L, y, z), (x + L, y + W, z), (x + L, y + W, z + Hh), (x + L, y, z + Hh)]):
                    bv.append(v)
                    bf.append(to_rgba(self._shade(FACADE_COLOR, 0.85), 1.0))
            back = Poly3DCollection(bv, facecolors=bf, edgecolors=bf, linewidths=0.5)
            back.set_zorder(1)
            ax.add_collection3d(back)
        if verts:
            base_lw = 0.6 if exterior else (0.3 if envelope else 0.7)
            main = Poly3DCollection(
                verts, facecolors=fcs, edgecolors=ecs,
                linewidths=[base_lw if w is None else w for w in lws])
            main.set_zorder(2)
            ax.add_collection3d(main)
        for x, y, z, t in labels:
            ax.text(x, y, z, t, ha="center", va="center", color="#222222",
                    fontsize=8, fontweight="bold")
        for x, y, z, t in fg_labels:
            ax.text(x, y, z, t, ha="center", va="center", color=fg, fontsize=9, fontweight="bold")
        # қабат нөмірлері (әр 10-шы қабат)
        if levels > 1:
            for lv in range(levels):
                if lv == 0 or (lv + 1) % 10 == 0:
                    ax.text(-0.8, -0.8, lv * H, f"{lv + 1}", color=fg, fontsize=8)

        # шекаралар және пропорция
        zmax = levels * H + extra_z
        ax.set_xlim(xlo, xmax)
        ax.set_ylim(ylo, ymax)
        ax.set_zlim(0, zmax)
        plan = max(xmax - xlo, ymax - ylo)
        zasp = zmax
        if zmax > 3 * plan:      # өте биік ғимаратты көруге ыңғайлы ету үшін сығамыз
            zasp, note = 3 * plan, note + " | биіктік сығылған"
        self.aspect = (xmax - xlo, ymax - ylo, zasp)
        # ұзын ғимаратты кадрда үлкенірек көрсетеміз, ал өте биік (сығылған) ғимаратты — жоқ
        self.zoom_base = 1.6 if (exterior and zmax * 3 < plan) else 1.0
        ax.set_box_aspect(self.aspect, zoom=self.zoom * self.zoom_base)

        ax.set_title(title + note, color=fg, fontsize=10)
        ax.view_init(elev=self.elev_slider.get(), azim=self.azim_slider.get())
        self.canvas.draw_idle()

    # --- Подъездтерге бөлу ---
    def toggle_split(self):
        """Бүтін қаптама <-> бөлек подъездтер (анимациямен)."""
        if self.read_inputs() is None:
            return
        self.view_menu.set("Сыртқы көрініс")
        self.tabs.set("3D көрініс")
        if self.split_target > 0:
            self.split_target = 0.0
            self.split_btn.configure(text="Подъездтерге бөлу")
        else:
            self.split_target = SPLIT_GAP
            self.split_btn.configure(text="Біріктіру (бүтін қаптау)")
        if not self._animating:
            self._animating = True
            self._animate_split()

    def _animate_split(self):
        step = SPLIT_GAP / 8
        d = self.split_target - self.split_gap
        if abs(d) <= step:
            self.split_gap = self.split_target
            self._animating = False
            self.draw_scene()
            return
        self.split_gap += step if d > 0 else -step
        self.draw_scene()
        self.after(30, self._animate_split)

    # --- Айналдыру / жақындату ---
    def _on_slider(self, _value=None):
        self.ax.view_init(elev=self.elev_slider.get(), azim=self.azim_slider.get())
        self.canvas.draw_idle()

    def _sync_sliders(self, _event=None):
        self.azim_slider.set(self.ax.azim % 360)
        self.elev_slider.set(max(0, min(90, self.ax.elev)))

    def _on_scroll(self, event):
        self.zoom *= 1.1 if event.button == "up" else 1 / 1.1
        self.zoom = max(0.4, min(self.zoom, 2.5))
        self.ax.set_box_aspect(self.aspect, zoom=self.zoom * self.zoom_base)
        self.canvas.draw_idle()

    def reset_view(self):
        self.zoom = 1.0
        self.azim_slider.set(300)
        self.elev_slider.set(25)
        self.draw_scene()

    def toggle_spin(self):
        if self.spin_switch.get() and not self._spinning:
            self._spinning = True
            self._spin()

    def _spin(self):
        """Әр 40 мс сайын 2° бұру."""
        if not self.spin_switch.get():
            self._spinning = False
            return
        az = (self.ax.azim + 2) % 360
        self.ax.view_init(elev=self.ax.elev, azim=az)
        self.azim_slider.set(az)
        self.canvas.draw_idle()
        self.after(40, self._spin)


if __name__ == "__main__":
    App().mainloop()