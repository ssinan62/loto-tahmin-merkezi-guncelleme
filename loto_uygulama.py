import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
import sqlite3
import subprocess
import threading
import queue
import sys

ROOT = Path(__file__).resolve().parent
DB = ROOT / "loto_ARSIV_ENTEGRASYON_TEST_20261123_144828.sqlite3"
GENERATOR = ROOT / "loto_yeni_kupom_uret.py"

GAMES = {
    "Çılgın Sayısal Loto": "sayisal",
    "Süper Loto": "super",
    "Şans Topu": "sans",
    "On Numara": "on_numara",
}


# Oyun adlari: arayuzdeki gorunen adlar
GAME_LABELS = {label: label for label in GAMES}
game_labbels = GAME_LABELS  # Eski yazimla uyumluluk

def python_command(path):
    return [sys.executable, str(path)]

class LotoApp:
    def __init__(self, root):
        self.root = root
        root.title("Loto Tahmin Merkezi")
        root.geometry("1320x860")
        root.minsize(1050, 700)
        root.configure(bg="#101827")

        self.events = queue.Queue()
        self.busy = False

        # PROFESYONEL RENK VE YAZI STILI
        style = ttk.Style(root)
        style.theme_use("clam")

        bg = "#101827"
        panel = "#192538"
        panel2 = "#213149"
        accent = "#19C6B4"
        white = "#F1F5F9"
        muted = "#9AABC0"

        style.configure(
            "TFrame",
            background=bg
        )
        style.configure(
            "Panel.TFrame",
            background=panel
        )
        style.configure(
            "Title.TLabel",
            background=bg,
            foreground=white,
            font=("Segoe UI", 23, "bold")
        )
        style.configure(
            "Subtitle.TLabel",
            background=bg,
            foreground=muted,
            font=("Segoe UI", 10)
        )
        style.configure(
            "Section.TLabel",
            background=panel,
            foreground=white,
            font=("Segoe UI", 12, "bold")
        )
        style.configure(
            "Muted.TLabel",
            background=panel,
            foreground=muted,
            font=("Segoe UI", 9)
        )
        style.configure(
            "Status.TLabel",
            background=panel2,
            foreground=accent,
            font=("Segoe UI", 10, "bold"),
            padding=(12, 8)
        )
        style.configure(
            "Accent.TButton",
            background=accent,
            foreground="#071923",
            font=("Segoe UI", 10, "bold"),
            padding=(17, 11),
            borderwidth=0
        )
        style.map(
            "Accent.TButton",
            background=[("active", "#35DDC9"), ("disabled", "#536779")],
            foreground=[("disabled", "#AAB5C0")]
        )
        style.configure(
            "Secondary.TButton",
            background=panel2,
            foreground=white,
            font=("Segoe UI", 10, "bold"),
            padding=(14, 10),
            borderwidth=0
        )
        style.map(
            "Secondary.TButton",
            background=[("active", "#344962")]
        )
        style.configure(
            "TCombobox",
            fieldbackground=panel2,
            background=panel2,
            foreground=white,
            arrowcolor=accent,
            padding=8
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", panel2)],
            foreground=[("readonly", white)]
        )
        style.configure(
            "Treeview",
            background="#172438",
            fieldbackground="#172438",
            foreground=white,
            rowheight=39,
            borderwidth=0,
            font=("Segoe UI", 10)
        )
        style.configure(
            "Treeview.Heading",
            background="#263A53",
            foreground=accent,
            font=("Segoe UI", 10, "bold"),
            padding=(9, 12),
            relief="flat"
        )
        style.map(
            "Treeview",
            background=[("selected", "#176D70")],
            foreground=[("selected", "#FFFFFF")]
        )
        style.configure(
            "Vertical.TScrollbar",
            background=panel2,
            troughcolor=bg,
            borderwidth=0
        )

        # ANA SAYFA
        main = ttk.Frame(root, padding=(24, 18))
        main.pack(fill="both", expand=True)

        header = ttk.Frame(main)
        header.pack(fill="x", pady=(0, 18))

        heading = ttk.Frame(header)
        heading.pack(side="left", fill="x", expand=True)

        ttk.Label(
            heading,
            text="LOTO TAHM?N MERKEZ?",
            style="Title.TLabel"
        ).pack(anchor="w")

        ttk.Label(
            heading,
            text="Ak?ll? kupon ?retimi  |  Y?ntem analizi  |  ?ekili? ar?ivi",
            style="Subtitle.TLabel"
        ).pack(anchor="w", pady=(5, 0))

        self.status = ttk.Label(
            header,
            text="? S?STEM HAZIR",
            style="Status.TLabel"
        )
        self.status.pack(side="right", padx=(12, 0), pady=8)

        # OYUN VE ??LEM PANEL?
        control = ttk.Frame(main, style="Panel.TFrame", padding=18)
        control.pack(fill="x", pady=(0, 15))

        left = ttk.Frame(control, style="Panel.TFrame")
        left.pack(side="left", fill="x", expand=True)

        ttk.Label(
            left,
            text="?EK?L?? OYUNU",
            style="Muted.TLabel"
        ).pack(anchor="w", pady=(0, 7))

        self.game_var = tk.StringVar(value=next(iter(GAMES)))
        self.game_box = ttk.Combobox(
            left,
            textvariable=self.game_var,
            values=list(GAMES.keys()),
            state="readonly",
            width=27,
            font=("Segoe UI", 11)
        )
        self.game_box.pack(anchor="w", ipady=3)
        self.game_box.bind(
            "<<ComboboxSelected>>",
            lambda e: self.show_tickets()
        )

        actions = ttk.Frame(control, style="Panel.TFrame")
        actions.pack(side="right", padx=(15, 0), pady=8)

        self.refresh_button = ttk.Button(
            actions,
            text="?  KUPONLARI G?STER",
            style="Secondary.TButton",
            command=self.show_tickets
        )
        self.refresh_button.pack(side="left", padx=5)

        self.generate_button = ttk.Button(
            actions,
            text="?  YEN? KUPON ?RET",
            style="Accent.TButton",
            command=self.generate
        )
        self.generate_button.pack(side="left", padx=5)

        # KUPON ?ZET PANEL?
        summary = ttk.Frame(main, style="Panel.TFrame", padding=17)
        summary.pack(fill="x", pady=(0, 15))

        ttk.Label(
            summary,
            text="KUPON MERKEZ?",
            style="Section.TLabel"
        ).pack(anchor="w")

        self.count_label = ttk.Label(
            summary,
            text="Kuponlar y?kleniyor...",
            style="Muted.TLabel",
            font=("Segoe UI", 11)
        )
        self.count_label.pack(anchor="w", pady=(8, 0))

        # KUPON TABLOSU
        table_panel = ttk.Frame(main, style="Panel.TFrame", padding=14)
        table_panel.pack(fill="both", expand=True, pady=(0, 15))

        table_header = ttk.Frame(table_panel, style="Panel.TFrame")
        table_header.pack(fill="x", pady=(0, 12))

        ttk.Label(
            table_header,
            text="?RET?LEN KUPONLAR",
            style="Section.TLabel"
        ).pack(side="left")

        ttk.Label(
            table_header,
            text="Tarih ? Numaralar ? Tahmin y?ntemi",
            style="Muted.TLabel"
        ).pack(side="right")

        frame = ttk.Frame(table_panel, style="Panel.TFrame")
        frame.pack(fill="both", expand=True)

        columns = (
            "date", "ticket", "numbers",
            "extra", "method", "version"
        )

        self.table = ttk.Treeview(
            frame,
            columns=columns,
            show="headings",
            height=13
        )

        headings = {
            "date": ("HEDEF ?EK?L??", 130),
            "ticket": ("KUPON", 75),
            "numbers": ("OYNANACAK ANA NUMARALAR", 350),
            "extra": ("EK NUMARA", 110),
            "method": ("TAHM?N Y?NTEM?", 170),
            "version": ("MODEL S?R?M?", 245)
        }

        for col, (label, width) in headings.items():
            self.table.heading(col, text=label)
            self.table.column(
                col,
                width=width,
                minwidth=65,
                anchor="center",
                stretch=True
            )

        self.table.tag_configure(
            "even",
            background="#192A40",
            foreground="#F1F5F9"
        )
        self.table.tag_configure(
            "odd",
            background="#213149",
            foreground="#F1F5F9"
        )

        yscroll = ttk.Scrollbar(
            frame,
            orient="vertical",
            command=self.table.yview
        )
        xscroll = ttk.Scrollbar(
            frame,
            orient="horizontal",
            command=self.table.xview
        )

        self.table.configure(
            yscrollcommand=yscroll.set,
            xscrollcommand=xscroll.set
        )

        self.table.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")

        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        # ??LEM G?NL???
        log_panel = ttk.Frame(main, style="Panel.TFrame", padding=14)
        log_panel.pack(fill="x")

        ttk.Label(
            log_panel,
            text="??LEM G?NL???",
            style="Section.TLabel"
        ).pack(anchor="w", pady=(0, 8))

        self.log = tk.Text(
            log_panel,
            height=5,
            wrap="word",
            state="disabled",
            bg="#101827",
            fg="#B8C9DC",
            insertbackground="white",
            selectbackground="#176D70",
            font=("Consolas", 9),
            relief="flat",
            padx=10,
            pady=8
        )
        self.log.pack(fill="x")

        footer = ttk.Frame(main)
        footer.pack(fill="x", pady=(9, 0))

        ttk.Label(
            footer,
            text="LOTO TAHM?N MERKEZ?  ?  LAB VER?TABANI",
            style="Subtitle.TLabel"
        ).pack(side="left")

        ttk.Label(
            footer,
            text="Sistem haz?r",
            style="Subtitle.TLabel"
        ).pack(side="right")

        self.write("Profesyonel aray?z a??ld?.")
        self.write("LAB veritaban? kullan?l?yor.")
        self.show_tickets()
        self.root.after(150, self.process_events)

    def write(self, message):
        self.log.configure(state="normal")
        self.log.insert("end", str(message) + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def selected_game(self):
        return GAMES[self.game_var.get().strip()]

    def show_tickets(self):
        self.table.delete(*self.table.get_children())
        if not DB.exists():
            self.status.config(text="LAB veritaban? bulunamad?.")
            return

        game = self.selected_game()
        con = None
        try:
            con = sqlite3.connect(
                DB.resolve().as_uri() + "?mode=ro", uri=True
            )
            con.row_factory = sqlite3.Row

            latest = con.execute("""
                SELECT target_draw_date, model_version
                FROM archive_predictions
                WHERE game=?
                ORDER BY generated_at DESC, id DESC
                LIMIT 1
            """, (game,)).fetchone()

            if latest is None:
                self.count_label.config(text="Hen?z bu oyun i?in kupon bulunamad?.")
                self.status.config(text="Kay?tl? kupon yok.")
                return

            # Ayn? hedef tarihindeki b?t?n model s?r?mlerini g?ster.
            rows = con.execute("""
                SELECT target_draw_date, ticket_no, numbers_json,
                       extra_numbers_json, method, model_version
                FROM archive_predictions
                WHERE game=? AND target_draw_date=? AND model_version=?
                ORDER BY ticket_no, id
            """, (game, latest["target_draw_date"], latest["model_version"])).fetchall()

            for row in rows:
                method = row["method"]
                if method == "MANDEL_QUANTUM":
                    method = "QUANTUM_MANDEL"

                self.table.insert("", "end", values=(
                    row["target_draw_date"],
                    row["ticket_no"],
                    row["numbers_json"],
                    row["extra_numbers_json"] or "-",
                    method,
                    row["model_version"],
                ))

            self.count_label.config(
                text=f'{GAME_LABELS.get(self.game_var.get(), self.game_var.get())} | Hedef: {latest["target_draw_date"]} | '
                     f'G?sterilen kupon: {len(rows)}'
            )
            self.status.config(text=f"{len(rows)} kupon ekranda g?steriliyor.")
            self.write(f"{GAME_LABELS.get(self.game_var.get(), self.game_var.get())}: {len(rows)} kupon listelendi.")

        except Exception as exc:
            self.status.config(text="Kuponlar okunamad?.")
            self.write("OKUMA HATASI: " + repr(exc))
            messagebox.showerror("Veritaban? hatas?", str(exc))
        finally:
            if con:
                con.close()

    def set_busy(self, value):
        self.busy = value
        state = "disabled" if value else "normal"
        self.generate_button.configure(state=state)
        self.refresh_button.configure(state=state)
        self.game_box.configure(state="disabled" if value else "readonly")

    def generate(self):
        if self.busy:
            return
        if not messagebox.askyesno(
            "Yeni kupon üret",
            "V3 motoru dört oyun için yeni model sürümüyle kupon üretecek.\n"
            "Mevcut kuponlar silinmeyecek. Devam edilsin mi?"
        ):
            return
        if not GENERATOR.exists():
            messagebox.showerror("Dosya bulunamadı", str(GENERATOR))
            return

        self.set_busy(True)
        self.status.config(text="V3 motoru çalışıyor...")
        self.write("Yeni kupon üretimi başlatıldı.")

        def worker():
            try:
                process = subprocess.Popen(
                    python_command(GENERATOR),
                    cwd=ROOT,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1
                )
                for line in process.stdout:
                    self.events.put(("line", line.rstrip()))
                code = process.wait()
                self.events.put(("done", code))
            except Exception as exc:
                self.events.put(("error", repr(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def process_events(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "line":
                    self.write(data)
                elif kind == "done":
                    self.set_busy(False)
                    if data == 0:
                        self.status.config(text="Üretim tamamlandı.")
                        self.write("V3 üretimi başarıyla tamamlandı.")
                        self.show_tickets()
                    else:
                        self.status.config(text="Üretim hata ile durdu.")
                        self.write("Motor hata kodu: " + str(data))
                        messagebox.showerror(
                            "Motor hatası",
                            "Üretim tamamlanamadı. İşlem günlüğünü kontrol edin."
                        )
                elif kind == "error":
                    self.set_busy(False)
                    self.status.config(text="Motor başlatılamadı.")
                    self.write("BAŞLATMA HATASI: " + data)
                    messagebox.showerror("Başlatma hatası", data)
        except queue.Empty:
            pass
        self.root.after(150, self.process_events)

if __name__ == "__main__":
    root = tk.Tk()
    app = LotoApp(root)
    root.mainloop()
