"""LibraryView desktop view."""

import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk

from yt.presentation.theme import BG, CYAN, MUTED, RED
from yt.presentation.widgets import Button, duration_text, entry, label


class LibraryView(tk.Frame):
    def __init__(self, parent, app, folder):
        super().__init__(parent, bg=BG)
        self.app = app
        self.folder = tk.StringVar(value=folder)
        self.search = tk.StringVar()
        self.token = 0
        self.applied_folder = None
        self.tracks = []
        self.selected_group = None
        self.playback_keys = None
        self.group_buttons = {}
        self.refresh_after = None
        self.revision = -1
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=32, pady=(20, 12))
        header.columnconfigure(0, weight=1)
        label(header, "Моя музыка", size=25, bold=True, anchor="w", width=1).grid(
            row=0, column=0, sticky="ew"
        )
        self.info = label(
            header,
            "Скачанные MP3 · работают без интернета",
            color=MUTED,
            size=10,
            anchor="w",
            width=1,
        )
        self.info.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        controls = tk.Frame(header, bg=BG)
        controls.grid(row=0, column=1, rowspan=2, sticky="e", padx=(20, 0))
        self.play_button = Button(
            controls, "▶  Слушать", self.play_first, fill=CYAN, color=BG, border=CYAN, height=42
        )
        self.play_button.configure(width=140)
        self.play_button.pack(side="left", padx=(0, 12))
        for text, command, width in [
            ("Выбрать папку", self.choose_folder, 155),
            ("Папка загрузки", self.use_download_folder, 155),
            ("Обновить", self.refresh, 115),
        ]:
            button = Button(controls, text, command, height=42)
            button.configure(width=width)
            button.pack(side="left", padx=(0, 10))
        self.path_label = label(
            self, variable=self.folder, color="#658095", size=10, anchor="w", width=1
        )
        self.path_label.pack(fill="x", padx=34, pady=(0, 12))
        border, self.search_entry = entry(self, self.search)
        border.pack(fill="x", padx=32, pady=(0, 12))
        self.search_entry.pack_configure(pady=10)
        self.placeholder = label(border, "Поиск в моей музыке…", color=MUTED, size=10)
        self.placeholder.place(x=13, rely=0.5, anchor="w")
        self.placeholder.bind("<Button-1>", lambda event: self.search_entry.focus_set())
        self.search_entry.bind("<FocusIn>", lambda event: self.update_placeholder(), add="+")
        self.search_entry.bind("<FocusOut>", lambda event: self.update_placeholder(), add="+")
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=32, pady=(0, 12))
        sidebar = tk.Frame(body, bg=BG, width=190)
        sidebar.pack(side="right", fill="y", padx=(16, 0))
        sidebar.pack_propagate(False)
        label(sidebar, "ГРУППЫ", color=CYAN, size=10, bold=True).pack(anchor="w", pady=(0, 10))
        self.groups_canvas = tk.Canvas(sidebar, bg=BG, highlightthickness=0)
        groups_scroll = ttk.Scrollbar(sidebar, orient="vertical", command=self.groups_canvas.yview)
        groups_scroll.pack(side="right", fill="y")
        self.groups_canvas.pack(side="left", fill="both", expand=True)
        self.groups_canvas.configure(yscrollcommand=groups_scroll.set)
        self.groups_panel = tk.Frame(self.groups_canvas, bg=BG)
        groups_window = self.groups_canvas.create_window(
            (0, 0), window=self.groups_panel, anchor="nw"
        )
        self.groups_panel.bind(
            "<Configure>",
            lambda event: self.groups_canvas.configure(scrollregion=self.groups_canvas.bbox("all")),
        )
        self.groups_canvas.bind(
            "<Configure>",
            lambda event: self.groups_canvas.itemconfigure(groups_window, width=event.width),
        )
        table = tk.Frame(body, bg=BG)
        table.pack(side="left", fill="both", expand=True)
        self.tree = ttk.Treeview(
            table,
            columns=("number", "title", "artist", "downloaded", "duration"),
            show="headings",
            selectmode="browse",
            style="Library.Treeview",
        )
        for name, title, width, stretch in [
            ("number", "#", 45, False),
            ("title", "НАЗВАНИЕ", 260, True),
            ("artist", "ГРУППА", 170, True),
            ("downloaded", "ДАТА СКАЧИВАНИЯ", 145, False),
            ("duration", "ВРЕМЯ", 65, False),
        ]:
            self.tree.heading(name, text=title, anchor="w")
            self.tree.column(
                name,
                width=width,
                minwidth=width if not stretch else 120,
                stretch=stretch,
                anchor="w",
            )
        self.tree.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.tag_configure("current", foreground=CYAN)
        self.tree.bind("<Double-1>", self.play_selected)
        self.tree.bind("<Return>", self.play_selected)
        self.empty = label(
            table,
            "Здесь будет ваша музыка\n\nВыберите папку со скачанными MP3\nили скачайте плейлист в разделе «Загрузки».",
            color=MUTED,
            size=13,
            justify="center",
        )
        self.empty.place(relx=0.5, rely=0.45, anchor="center")
        self.hint = label(
            self,
            "Двойной щелчок — слушать группу  ·  Поиск и фильтр не меняют текущую очередь",
            color="#658095",
            size=10,
            anchor="w",
        )
        self.hint.pack(fill="x", padx=34, pady=(0, 20))
        self.search.trace_add("write", lambda *args: self.render())

    def update_placeholder(self):
        if self.search.get() or self.focus_get() == self.search_entry:
            self.placeholder.place_forget()
        else:
            self.placeholder.place(x=13, rely=0.5, anchor="w")

    def choose_folder(self):
        chosen = filedialog.askdirectory(
            initialdir=self.folder.get() if Path(self.folder.get()).is_dir() else Path.home()
        )
        if chosen:
            self.app.library_follow = False
            self.folder.set(chosen)
            self.refresh()
            self.app.request_save()

    def use_download_folder(self):
        self.app.library_follow = True
        self.folder.set(self.app.folder.get())
        self.refresh()
        self.app.request_save()

    def schedule_refresh(self):
        if self.refresh_after:
            self.app.after_cancel(self.refresh_after)
        self.refresh_after = self.app.after(650, self.refresh)

    def refresh(self):
        self.refresh_after = None
        self.token += 1
        token, folder = self.token, self.folder.get()
        same_folder = Path(folder).resolve() == Path(self.app.folder.get()).resolve()
        excluded = [
            row.entry["id"]
            for row in self.app.rows.values()
            if same_folder and row.state in ("downloading", "converting")
        ]
        self.info.configure(text="Обновляю библиотеку…")

        self.app.services.library.load(token, folder, excluded)

    def apply(self, payload):
        token, folder, tracks, unreadable, error = payload
        if token != self.token:
            return
        if error:
            self.info.configure(text="Не удалось прочитать папку", fg=RED)
            self.app.add_log(error)
            return
        changed_folder = self.applied_folder != folder
        if changed_folder:
            self.playback_keys = None
            self.selected_group = None
        queue_tracks = (
            tracks
            if self.playback_keys is None
            else [track for track in tracks if track.key in self.playback_keys]
        )
        self.app.player.set_library(queue_tracks, reset=changed_folder)
        self.applied_folder = folder
        self.tracks = tracks
        self.rebuild_groups()
        duration = sum(track.duration for track in tracks)
        text = f"{len(tracks)} треков  ·  {int(duration // 3600)} ч {int(duration % 3600 // 60):02} мин  ·  На этом компьютере"
        if unreadable:
            text += f"  ·  Не прочитано: {unreadable}"
        self.info.configure(text=text, fg=MUTED)
        self.render()

    def rebuild_groups(self):
        groups = sorted({track.group for track in self.tracks}, key=str.casefold)
        if self.selected_group not in groups:
            self.selected_group = None
        for child in self.groups_panel.winfo_children():
            child.destroy()
        self.group_buttons.clear()
        for group in [None, *groups]:
            text = "Все треки" if group is None else group or "Без группы"
            button = tk.Button(
                self.groups_panel,
                text=text,
                command=lambda value=group: self.toggle_group(value),
                wraplength=150,
                anchor="w",
                justify="left",
                relief="flat",
                bd=0,
                padx=10,
                pady=11,
                cursor="hand2",
                font=("Segoe UI", 10),
                activebackground=CYAN,
                activeforeground=BG,
            )
            button.pack(fill="x", pady=(0, 5))
            button.bind(
                "<MouseWheel>",
                lambda event: self.groups_canvas.yview_scroll(-int(event.delta / 120), "units"),
            )
            self.group_buttons[group] = button
        self.update_group_buttons()

    def update_group_buttons(self):
        for group, button in self.group_buttons.items():
            active = group == self.selected_group
            button.configure(bg=CYAN if active else BG, fg=BG if active else MUTED)

    def toggle_group(self, group):
        self.selected_group = None if self.selected_group == group else group
        self.update_group_buttons()
        self.render()

    def group_tracks(self):
        return [
            track
            for track in self.tracks
            if self.selected_group is None or track.group == self.selected_group
        ]

    def prepare_queue(self):
        tracks = self.group_tracks()
        self.playback_keys = (
            {track.key for track in tracks} if self.selected_group is not None else None
        )
        self.app.player.set_library(tracks, reset=True)

    @staticmethod
    def download_date(track):
        try:
            return (
                datetime.fromtimestamp(track.downloaded_at).strftime("%d.%m.%Y %H:%M")
                if track.downloaded_at
                else "—"
            )
        except (ValueError, OverflowError, OSError):
            return "—"

    def render(self):
        self.update_placeholder()
        selected = self.tree.selection()
        view = self.tree.yview()
        self.tree.delete(*self.tree.get_children())
        query = self.search.get().strip().casefold()
        current = self.app.player.current.key if self.app.player.current else None
        count = 0
        for index, track in enumerate(self.tracks, 1):
            if self.selected_group is not None and track.group != self.selected_group:
                continue
            if query not in f"{track.title} {track.artist} {track.path.name}".casefold():
                continue
            active = track.key == current
            self.tree.insert(
                "",
                "end",
                iid=track.key,
                values=(
                    "▶" if active else index,
                    track.title,
                    track.artist or "—",
                    self.download_date(track),
                    duration_text(track.duration),
                ),
                tags=("current",) if active else (),
            )
            count += 1
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
        if count:
            self.empty.place_forget()
        else:
            text = (
                "Ничего не найдено\n\nПопробуйте другое название."
                if self.tracks
                else "Здесь будет ваша музыка\n\nВыберите папку со скачанными MP3\nили скачайте плейлист в разделе «Загрузки»."
            )
            self.empty.configure(text=text)
            self.empty.place(relx=0.5, rely=0.45, anchor="center")
        self.play_button.configure(state="normal" if self.group_tracks() else "disabled")
        if view:
            self.tree.yview_moveto(view[0])

    def play_selected(self, event=None):
        if event is not None and getattr(event, "num", None) == 1:
            row = self.tree.identify_row(event.y)
            if not row:
                return "break"
            self.tree.selection_set(row)
        selected = self.tree.selection()
        if selected:
            self.prepare_queue()
            self.app.player.play(selected[0])
        return "break"

    def play_first(self):
        if not self.group_tracks():
            return
        self.prepare_queue()
        self.app.player.restart()

    def tick(self):
        if self.revision != self.app.player.revision:
            self.revision = self.app.player.revision
            self.render()
