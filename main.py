import json
import os
import re
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from timestamp_manager import inspect_timestamps, update_timestamps


SOURCE_DIR = Path(__file__).resolve().parent
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else SOURCE_DIR
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", SOURCE_DIR))
CONFIG_PATH = APP_DIR / "config.json"
TIMESTAMP_NAMES = {
    "created": "Created",
    "modified": "Modified",
    "accessed": "Accessed",
}
DEFAULT_CONFIG = {
    "window_geometry": "900x580",
    "timestamp_format": "%Y-%m-%d %H:%M:%S",
}


def load_config():
    path = CONFIG_PATH if CONFIG_PATH.exists() else BUNDLE_DIR / "config.json"
    if not path.exists():
        return DEFAULT_CONFIG.copy()
    try:
        with path.open("r", encoding="utf-8") as config_file:
            config = json.load(config_file)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read {path}: {error}") from error
    if not isinstance(config, dict):
        raise ValueError(f"Configuration in {path} must be a JSON object.")
    result = DEFAULT_CONFIG.copy()
    result.update({key: value for key, value in config.items() if key in result})
    if (
        not isinstance(result["window_geometry"], str)
        or not re.fullmatch(r"\d+x\d+(?:[+-]\d+[+-]\d+)?", result["window_geometry"])
    ):
        result["window_geometry"] = DEFAULT_CONFIG["window_geometry"]
    if result["timestamp_format"] != DEFAULT_CONFIG["timestamp_format"]:
        result["timestamp_format"] = DEFAULT_CONFIG["timestamp_format"]
    return result


class DateChangerApp:
    def __init__(self, root):
        self.root = root
        try:
            self.config = load_config()
        except ValueError as error:
            self.config = DEFAULT_CONFIG.copy()
            messagebox.showwarning("Configuration", str(error), parent=root)

        self.path = None
        self.current_times = None
        self.path_var = tk.StringVar(value="Choose a file or folder to inspect.")
        self.status_var = tk.StringVar(value="Only the selected item's timestamps are changed.")
        self.selected = {name: tk.BooleanVar(value=False) for name in TIMESTAMP_NAMES}
        self.targets = {name: tk.StringVar() for name in TIMESTAMP_NAMES}

        root.title("Date Changer Utility")
        root.geometry(self.config["window_geometry"])
        root.minsize(760, 500)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._build_ui()

    def _build_ui(self):
        container = ttk.Frame(self.root, padding=16)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(3, weight=1)

        ttk.Label(
            container,
            text="Inspect and update file or folder timestamps",
            font=("Segoe UI", 15, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            container,
            text="Choose the timestamps to change. Unchecked timestamps are left untouched.",
        ).grid(row=1, column=0, sticky="w", pady=(4, 12))

        path_frame = ttk.Frame(container)
        path_frame.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        path_frame.columnconfigure(0, weight=1)
        ttk.Label(path_frame, textvariable=self.path_var, wraplength=500).grid(
            row=0, column=0, sticky="w"
        )
        ttk.Button(path_frame, text="Choose File", command=self.choose_file).grid(
            row=0, column=1, padx=(8, 0)
        )
        ttk.Button(path_frame, text="Choose Folder", command=self.choose_folder).grid(
            row=0, column=2, padx=(8, 0)
        )
        ttk.Button(path_frame, text="Refresh", command=self.refresh).grid(
            row=0, column=3, padx=(8, 0)
        )

        content = ttk.Frame(container)
        content.grid(row=3, column=0, sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(1, weight=1)
        fields = ttk.LabelFrame(content, text="Target timestamps (local time)", padding=10)
        fields.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        fields.columnconfigure(2, weight=1)
        for row, (name, label) in enumerate(TIMESTAMP_NAMES.items()):
            ttk.Checkbutton(
                fields,
                text=f"Update {label}",
                variable=self.selected[name],
                command=self.update_preview,
            ).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=3)
            ttk.Label(fields, text=label).grid(row=row, column=1, sticky="w", padx=(0, 8))
            entry = ttk.Entry(fields, textvariable=self.targets[name])
            entry.grid(row=row, column=2, sticky="ew", pady=3)
            entry.bind("<KeyRelease>", lambda _event: self.update_preview())

        preview = ttk.LabelFrame(content, text="Before / after preview", padding=8)
        preview.grid(row=1, column=0, sticky="nsew")
        preview.columnconfigure(0, weight=1)
        preview.rowconfigure(0, weight=1)
        self.preview = ttk.Treeview(
            preview,
            columns=("current", "target"),
            show="headings",
            height=4,
        )
        self.preview.heading("current", text="Current timestamp")
        self.preview.heading("target", text="After applying selection")
        self.preview.column("current", width=260)
        self.preview.column("target", width=260)
        self.preview.grid(row=0, column=0, sticky="nsew")
        self.preview_scroll = ttk.Scrollbar(
            preview, orient="vertical", command=self.preview.yview
        )
        self.preview_scroll.grid(row=0, column=1, sticky="ns")
        self.preview.configure(yscrollcommand=self.preview_scroll.set)

        footer = ttk.Frame(container)
        footer.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.status_var).grid(row=0, column=0, sticky="w")
        ttk.Button(
            footer,
            text="Apply Selected Changes",
            command=self.apply_changes,
        ).grid(row=0, column=1, sticky="e")

    def choose_file(self):
        path = filedialog.askopenfilename(parent=self.root, title="Choose a file")
        if path:
            self.load_path(path)

    def choose_folder(self):
        path = filedialog.askdirectory(parent=self.root, title="Choose a folder")
        if path:
            self.load_path(path)

    def load_path(self, path):
        self.path = path
        self.path_var.set(path)
        self.refresh()

    def refresh(self):
        if not self.path:
            return
        try:
            self.current_times = inspect_timestamps(self.path)
        except (OSError, OverflowError, ValueError) as error:
            self.current_times = None
            self._clear_preview()
            self.status_var.set(f"Could not inspect the selected item: {error}")
            messagebox.showerror("Inspect failed", str(error), parent=self.root)
            return

        for name, value in self.current_times.items():
            self.targets[name].set(value.strftime(self.config["timestamp_format"]))
            self.selected[name].set(False)
        self.status_var.set("Current timestamps loaded. Select fields to preview and update.")
        self.update_preview()

    def update_preview(self):
        self._clear_preview()
        if not self.current_times:
            return
        fmt = self.config["timestamp_format"]
        for name, label in TIMESTAMP_NAMES.items():
            current = self.current_times[name]
            target = current.strftime(fmt)
            if self.selected[name].get():
                try:
                    target = datetime.strptime(self.targets[name].get().strip(), fmt).strftime(fmt)
                except ValueError:
                    target = "Invalid timestamp"
            self.preview.insert(
                "",
                "end",
                values=(f"{label}: {current.strftime(fmt)}", f"{label}: {target}"),
            )

    def apply_changes(self):
        if not self.path or not self.current_times:
            messagebox.showinfo("Choose an item", "Choose a file or folder first.", parent=self.root)
            return

        updates = {}
        fmt = self.config["timestamp_format"]
        try:
            for name in TIMESTAMP_NAMES:
                if self.selected[name].get():
                    updates[name] = datetime.strptime(self.targets[name].get().strip(), fmt)
            if not updates:
                raise ValueError("Select at least one timestamp to update.")
            update_timestamps(self.path, updates)
        except (OSError, ValueError) as error:
            self.status_var.set(f"Update failed: {error}")
            messagebox.showerror("Update failed", str(error), parent=self.root)
            return

        self.status_var.set("Selected timestamps updated.")
        self.refresh()

    def _clear_preview(self):
        for item in self.preview.get_children():
            self.preview.delete(item)

    def close(self):
        self.config["window_geometry"] = self.root.geometry()
        try:
            with CONFIG_PATH.open("w", encoding="utf-8") as config_file:
                json.dump(self.config, config_file, indent=2)
                config_file.write("\n")
        except OSError as error:
            messagebox.showerror(
                "Could not save settings",
                f"The window settings could not be saved to {CONFIG_PATH}:\n{error}",
                parent=self.root,
            )
            self.root.destroy()
            return
        self.root.destroy()


def main():
    root = tk.Tk()
    if os.name != "nt":
        messagebox.showwarning(
            "Windows utility",
            "Timestamp updates are intended for Windows. Inspection may be incomplete on this system.",
            parent=root,
        )
    DateChangerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
