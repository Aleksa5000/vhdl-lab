import os
import threading
import tkinter as tk
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox, ttk

from simulation import SimulationResult, TOKENS, simulate
from waveforms import TIME_UNITS, Waveform


BG, PANEL, BORDER = "#111827", "#182335", "#2d3b50"
FG, MUTED, ACCENT = "#eef2f8", "#aebdd1", "#78e1dc"
KEYWORDS = set("""
    abs access after alias all and architecture array assert attribute begin block body buffer
    bus case component configuration constant context disconnect downto else elsif end entity
    exit file for function generate generic group guarded if impure in inertial inout is label
    library linkage literal loop map mod nand new next nor not null of on open or others out
    package parameter port postponed procedure process protected pure range record register reject
    rem report return rol ror select severity shared signal sla sll sra srl subtype then to
    transport type unaffected units until use variable wait when while with xnor xor
""".split())


class Editor(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.path = None
        self.saved = ""
        self.pending = None
        self.gutter = tk.Canvas(self, width=53, bg=PANEL, highlightthickness=0)
        self.gutter.grid(row=0, column=0, sticky="ns")
        self.text = tk.Text(self, undo=True, wrap="none", bg=BG, fg=FG, insertbackground=FG,
                            selectbackground="#344e70", font="TkFixedFont", padx=10, pady=8,
                            relief="flat", highlightthickness=0, width=1, height=1)
        self.text.grid(row=0, column=1, sticky="nsew")
        vertical = ttk.Scrollbar(self, command=self.text.yview)
        vertical.grid(row=0, column=2, sticky="ns")
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        horizontal.grid(row=1, column=1, sticky="ew")
        self.text.configure(yscrollcommand=lambda start, end: self.scroll(vertical, start, end),
                            xscrollcommand=horizontal.set)
        self.rowconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        for tag, color in (("keyword", "#91b8ff"), ("comment", "#97abbd"), ("literal", "#ffce91")):
            self.text.tag_configure(tag, foreground=color)
        self.text.tag_configure("diagnostic", background="#563648")
        self.text.bind("<<Modified>>", self.changed)
        self.text.bind("<Configure>", self.draw_numbers)

    def source(self):
        return self.text.get("1.0", "end-1c")

    def scroll(self, bar, first, last):
        bar.set(first, last)
        self.draw_numbers()

    def draw_numbers(self, event=None):
        self.gutter.delete("all")
        index = self.text.index("@0,0")
        while (info := self.text.dlineinfo(index)) is not None:
            self.gutter.create_text(42, info[1] + info[4], text=index.split(".")[0],
                                    fill=MUTED, anchor="se", font="TkFixedFont")
            following = self.text.index(f"{index} +1 line linestart")
            if following == index or following == self.text.index("end"):
                break
            index = following

    def changed(self, event):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self.text.tag_remove("diagnostic", "1.0", "end")
            if self.pending:
                self.after_cancel(self.pending)
            self.pending = self.after(120, self.highlight)

    def highlight(self):
        self.pending = None
        for tag in ("keyword", "comment", "literal"):
            self.text.tag_remove(tag, "1.0", "end")
        for number, line in enumerate(self.source().split("\n"), 1):
            for match in TOKENS.finditer(line):
                token = match[0]
                if token.startswith("--"):
                    tag = "comment"
                elif token.lower() in KEYWORDS:
                    tag = "keyword"
                elif (token.startswith(('"', "'")) and len(token) > 1) or token.isdecimal():
                    tag = "literal"
                else:
                    continue
                self.text.tag_add(tag, f"{number}.{match.start()}", f"{number}.{match.end()}")
        self.draw_numbers()

    def load(self, path, source):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", source)
        self.text.edit_reset()
        self.path, self.saved = path, source

    def jump(self, line, column):
        index = f"{line}.{column - 1}"
        self.text.tag_remove("diagnostic", "1.0", "end")
        self.text.tag_add("diagnostic", f"{line}.0", f"{line + 1}.0")
        self.text.mark_set("insert", index)
        self.text.see(index)
        self.text.focus_set()


class WaveView(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=6)
        self.waveform = None
        self.zoom = 1
        self.cursor = None
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 5))
        ttk.Button(bar, text="−", width=3, command=lambda: self.set_zoom(0.5)).pack(side="left")
        ttk.Button(bar, text="+", width=3, command=lambda: self.set_zoom(2)).pack(side="left", padx=4)
        self.readout = ttk.Label(bar, text="Pokreni simulaciju za prikaz signala.")
        self.readout.pack(side="left", padx=8)
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.signals = tk.Listbox(body, width=27, selectmode="extended", exportselection=False,
                                  bg=PANEL, fg=FG, selectbackground="#344e70", relief="flat",
                                  highlightthickness=0)
        self.signals.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        selector_scroll = ttk.Scrollbar(body, command=self.signals.yview)
        selector_scroll.grid(row=0, column=1, sticky="ns")
        self.signals.configure(yscrollcommand=selector_scroll.set)
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0)
        self.canvas.grid(row=0, column=2, sticky="nsew", padx=(5, 0))
        vertical = ttk.Scrollbar(body, command=self.canvas.yview)
        vertical.grid(row=0, column=3, sticky="ns")
        horizontal = ttk.Scrollbar(body, orient="horizontal", command=self.canvas.xview)
        horizontal.grid(row=1, column=2, sticky="ew")
        self.canvas.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(2, weight=1)
        self.signals.bind("<<ListboxSelect>>", lambda event: self.draw())
        self.canvas.bind("<Configure>", lambda event: self.draw())
        self.canvas.bind("<Button-1>", self.place_cursor)

    def set_waveform(self, waveform: Waveform | None):
        self.waveform, self.zoom, self.cursor = waveform, 1, None
        self.signals.delete(0, "end")
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        if waveform and waveform.signals:
            self.signals.insert("end", *(signal.name for signal in waveform.signals))
            self.signals.selection_set(0, min(5, len(waveform.signals) - 1))
        self.draw()

    def set_zoom(self, factor):
        self.zoom = min(16, max(1, self.zoom * factor))
        self.draw()

    def plot_width(self):
        return max(60, self.canvas.winfo_width() - 26) * self.zoom

    def place_cursor(self, event):
        if self.waveform:
            fraction = (self.canvas.canvasx(event.x) - 12) / self.plot_width()
            self.cursor = round(min(1, max(0, fraction)) * self.waveform.end)
            self.draw()

    def time_label(self, tick):
        fs = tick * self.waveform.tick_fs
        for unit, scale in reversed(TIME_UNITS.items()):
            if fs >= scale or unit == "fs":
                return f"{fs / scale:.5g} {unit}"

    def draw(self):
        canvas = self.canvas
        canvas.delete("all")
        if not self.waveform or not self.waveform.signals:
            self.readout.configure(text="Nema signala za prikaz.")
            return

        selected = self.signals.curselection()
        signals = [self.waveform.signals[i] for i in selected[:16]]
        width = self.plot_width()
        end = max(1, self.waveform.end)
        height = max(58, len(signals) * 41 + 28)
        canvas.configure(scrollregion=(0, 0, width + 26, height))
        for step in range(6 * int(self.zoom) + 1):
            fraction = step / (6 * int(self.zoom))
            x = 12 + width * fraction
            canvas.create_line(x, 22, x, height, fill=BORDER)
            canvas.create_text(x, 11, text=self.time_label(round(self.waveform.end * fraction)),
                               anchor="w" if step == 0 else "e", fill=MUTED)

        cursor_values = []
        for row, signal in enumerate(signals):
            y = 23 + row * 41
            label = signal.name.rsplit(".", 1)[-1]
            canvas.create_text(13, y + 7, text=label, anchor="w", fill=MUTED)
            points = {}
            cursor_value = "?"
            for tick, value in signal.changes:
                points[round(width * tick / end)] = value
                if self.cursor is not None and tick <= self.cursor:
                    cursor_value = value
            changes = sorted(points.items())
            previous = None
            for (offset, value), (next_offset, _) in zip(changes, changes[1:] + [(width, "")]):
                x, stop = 12 + offset, 12 + next_offset
                level = y + {"1": 17, "0": 34}.get(value, 26) if signal.width == 1 else y + 26
                color = ACCENT if signal.width > 1 or value in {"0", "1"} else "#ffce91"
                canvas.create_line(x, level, stop, level, fill=color, width=2)
                if previous is not None and previous != level:
                    canvas.create_line(x, previous, x, level, fill=color, width=2)
                if signal.width > 1 and stop - x >= 12 + len(value) * 7:
                    canvas.create_text(x + 4, y + 32, text=value, anchor="w", fill=FG, font="TkFixedFont")
                previous = level
            cursor_values.append(f"{label}={cursor_value}")

        if self.cursor is not None:
            x = 12 + width * self.cursor / end
            canvas.create_line(x, 22, x, height, fill="#ffce91", dash=(4, 3))
            text = f"{self.time_label(self.cursor)}   " + "   ".join(cursor_values[:5])
        else:
            text = "Izaberi signale levo. Klik na dijagram prikazuje vrednosti."
        if len(selected) > 16:
            text += " Prikazano je prvih 16 izabranih signala."
        self.readout.configure(text=text)


class Lab:
    def __init__(self, root):
        self.root = root
        root.title("VHDL Lab")
        root.geometry("1120x790")
        root.minsize(830, 580)
        root.configure(bg=BG)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background=PANEL, foreground=FG, bordercolor=BORDER,
                        fieldbackground=BG, lightcolor=PANEL, darkcolor=PANEL)
        style.configure("TButton", padding=(9, 5))
        style.configure("Run.TButton", background=ACCENT, foreground=BG)
        style.map("Run.TButton", background=[("active", "#a8f3ef"), ("disabled", BORDER)])
        style.configure("TEntry", insertcolor=FG, padding=4)
        style.configure("Treeview", background=BG, fieldbackground=BG, rowheight=25)
        style.map("Treeview", background=[("selected", "#344e70")])
        style.configure("Title.TLabel", font=("Segoe UI", 17, "bold"))
        style.configure("TNotebook.Tab", padding=(13, 5))
        style.map("TNotebook.Tab", background=[("selected", BG)])

        self.executable = os.environ.get("GHDL", "ghdl")
        self.results = Queue()
        self.running = False
        self.result = SimulationResult("")
        self.snapshot = {}

        header = ttk.Frame(root, padding=(12, 8))
        header.pack(fill="x")
        ttk.Label(header, text="VHDL Lab", style="Title.TLabel").pack(side="left", padx=(0, 12))
        ttk.Button(header, text="Otvori", command=self.open_file).pack(side="left", padx=3)
        ttk.Button(header, text="Sačuvaj", command=self.save_file).pack(side="left", padx=3)
        ttk.Button(header, text="GHDL", command=self.choose_ghdl).pack(side="left", padx=3)
        self.run_button = ttk.Button(header, text="Pokreni  F5", style="Run.TButton", command=self.run)
        self.run_button.pack(side="right")

        settings = ttk.Frame(root, padding=(12, 5))
        settings.pack(fill="x")
        ttk.Label(settings, text="Entitet").pack(side="left")
        self.top = ttk.Entry(settings, width=21)
        self.top.pack(side="left", padx=(5, 8))
        ttk.Label(settings, text="prazno = automatski").pack(side="left", padx=(0, 14))
        ttk.Label(settings, text="Do vremena").pack(side="left")
        self.stop_time = ttk.Entry(settings, width=10)
        self.stop_time.insert(0, "100ns")
        self.stop_time.pack(side="left", padx=5)
        ttk.Label(settings, text="VHDL-2008").pack(side="right")

        panes = ttk.Panedwindow(root, orient="vertical")
        panes.pack(fill="both", expand=True, padx=12, pady=8)
        self.tabs = ttk.Notebook(panes, height=340)
        panes.add(self.tabs, weight=3)
        self.editors = {name: Editor(self.tabs) for name in ("design", "testbench")}
        for name, label in (("design", "Dizajn"), ("testbench", "Testbench")):
            self.tabs.add(self.editors[name], text=label)

        self.outputs = ttk.Notebook(panes, height=245)
        panes.add(self.outputs, weight=2)
        result_tab = ttk.Frame(self.outputs)
        self.outputs.add(result_tab, text="Rezultati")
        self.status = ttk.Label(result_tab, text="Unesi dizajn i testbench, pa pritisni F5.", padding=(7, 5))
        self.status.pack(fill="x")
        table_area = ttk.Frame(result_tab)
        table_area.pack(fill="both", expand=True)
        self.table = ttk.Treeview(table_area, columns=("status", "location", "message"),
                                  show="headings", selectmode="browse")
        for name, label, width in (("status", "Provera", 85), ("location", "Mesto", 120),
                                    ("message", "Poruka", 580)):
            self.table.heading(name, text=label)
            self.table.column(name, width=width, stretch=name == "message")
        scroll = ttk.Scrollbar(table_area, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.tag_configure("passed", foreground="#82e5ad")
        self.table.tag_configure("failed", foreground="#ffa7ac")
        self.table.tag_configure("warning", foreground="#ffce91")
        self.table.bind("<<TreeviewSelect>>", self.show_diagnostic)
        self.table.bind("<ButtonRelease-1>", self.click_diagnostic)
        self.table.bind("<Return>", self.jump)
        self.detail = ttk.Label(result_tab, wraplength=780, padding=(7, 5))
        self.detail.pack(fill="x")
        self.detail.bind("<Configure>", lambda event: self.detail.configure(wraplength=max(80, event.width - 14)))

        self.wave = WaveView(self.outputs)
        self.outputs.add(self.wave, text="Signali")
        log_tab = ttk.Frame(self.outputs)
        self.outputs.add(log_tab, text="GHDL izlaz")
        self.log = tk.Text(log_tab, wrap="word", bg=BG, fg=FG, font="TkFixedFont",
                           height=1, state="disabled", relief="flat", padx=8, pady=5)
        log_scroll = ttk.Scrollbar(log_tab, command=self.log.yview)
        self.log.configure(yscrollcommand=log_scroll.set)
        log_scroll.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)
        root.bind("<F5>", lambda event: self.run())
        root.bind("<Control-o>", lambda event: self.open_file())
        root.bind("<Control-s>", lambda event: self.save_file())
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.editors["design"].text.focus_set()

    def current_editor(self):
        return self.root.nametowidget(self.tabs.select())

    def confirm_discard(self, editor):
        return editor.source() == editor.saved or messagebox.askyesno(
            "Nesačuvane izmene", "Odbaciti nesačuvane izmene?", parent=self.root)

    def close(self):
        if all(self.confirm_discard(editor) for editor in self.editors.values()):
            self.root.destroy()

    def open_file(self):
        editor = self.current_editor()
        name = filedialog.askopenfilename(parent=self.root, filetypes=[("VHDL", "*.vhd *.vhdl"), ("Svi fajlovi", "*")])
        if name and self.confirm_discard(editor):
            path = Path(name)
            try:
                editor.load(path, path.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError) as error:
                messagebox.showerror("Otvaranje fajla", str(error), parent=self.root)

    def save_file(self):
        editor = self.current_editor()
        if editor.path is None:
            name = filedialog.asksaveasfilename(parent=self.root, defaultextension=".vhd",
                                               filetypes=[("VHDL", "*.vhd *.vhdl")])
            if not name:
                return
            path = Path(name)
        else:
            path = editor.path
        source = editor.source()
        try:
            path.write_text(source, encoding="utf-8")
        except OSError as error:
            messagebox.showerror("Čuvanje fajla", str(error), parent=self.root)
        else:
            editor.path, editor.saved = path, source

    def choose_ghdl(self):
        path = filedialog.askopenfilename(parent=self.root, title="Izaberi GHDL")
        if path:
            self.executable = path
            self.status.configure(text=f"GHDL · {path}")

    def run(self):
        if self.running:
            return
        self.running = True
        self.run_button.state(["disabled"])
        self.snapshot = {name: editor.source() for name, editor in self.editors.items()}
        args = (*self.snapshot.values(), self.top.get(), self.stop_time.get(), self.executable)
        self.outputs.select(0)
        self.display(SimulationResult("Simulacija je u toku…"))
        threading.Thread(target=self.worker, args=args, daemon=True).start()
        self.root.after(50, self.poll)

    def worker(self, *args):
        try:
            result = simulate(*args)
        except (OSError, ValueError) as error:
            result = SimulationResult(f"Pokretanje nije uspelo · {error}")
        self.results.put(result)

    def poll(self):
        try:
            result = self.results.get_nowait()
        except Empty:
            self.root.after(50, self.poll)
            return
        self.running = False
        self.run_button.state(["!disabled"])
        self.display(result)

    def display(self, result):
        self.result = result
        self.table.delete(*self.table.get_children())
        self.detail.configure(text="")
        counts = {key: 0 for key in ("passed", "failed", "warning")}
        labels = {"passed": "Prošla", "failed": "Pala", "warning": "Upozorenje"}
        for index, item in enumerate(result.diagnostics):
            location = f"{item.file}:{item.line}" if item.file else ""
            self.table.insert("", "end", iid=str(index), values=(labels.get(item.outcome, ""), location,
                                                                   item.message), tags=(item.outcome,))
            if item.outcome:
                counts[item.outcome] += 1
        summary = "" if not result.output else (
            f"  |  Prijavljeni prolazi {counts['passed']}  ·  Padovi {counts['failed']}"
            f"  ·  Upozorenja {counts['warning']}"
        )
        self.status.configure(text=result.status + summary)
        self.wave.set_waveform(result.waveform)
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("1.0", result.output)
        self.log.configure(state="disabled")

    def selected_diagnostic(self):
        selection = self.table.selection()
        return self.result.diagnostics[int(selection[0])] if selection else None

    def show_diagnostic(self, event):
        item = self.selected_diagnostic()
        if item:
            details = [item.message, item.hint]
            self.detail.configure(text="  ".join(part for part in details if part))

    def click_diagnostic(self, event):
        if self.table.identify_row(event.y):
            self.jump(event)

    def jump(self, event):
        item = self.selected_diagnostic()
        if item and item.file:
            editor = self.editors[item.file]
            if editor.source() != self.snapshot[item.file]:
                self.detail.configure(text="Kod je izmenjen posle simulacije. Pokreni novu proveru.")
                return
            self.tabs.select(editor)
            editor.jump(item.line, item.column)


if __name__ == "__main__":
    root = tk.Tk()
    Lab(root)
    root.mainloop()
