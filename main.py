"""Desktop interface for installing VTMS on one Android device."""
import os
import queue
import shutil
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import adb
from apk import apk_version


LABELS = {"device": "Siap", "unauthorized": "Menunggu izin", "offline": "Offline"}
APK_NAME = "vtms_release_1.00.2501.02.PT.MKPsign.apk"


class Installer:
    def __init__(self, root):
        self.root = root
        root.title("VTMS Installer")
        root.geometry("770x650")
        root.minsize(640, 560)
        self.events = queue.Queue()
        self.busy = False
        self.path = None
        self.version = ""
        self.devices = {}
        self.adb = None
        self.status = tk.StringVar(value="ADB belum ditemukan")
        self.apk_label = tk.StringVar(value="Pilih file APK VTMS")
        self.target = tk.StringVar(value="Pilih perangkat yang siap.")
        self.replace = tk.BooleanVar()
        self.hint = tk.StringVar(value="Hubungkan Android melalui USB dan aktifkan USB debugging.")

        panel = ttk.Frame(root, padding=22)
        panel.pack(expand=True, fill="both")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(6, weight=2)
        panel.rowconfigure(12, weight=1)
        ttk.Label(panel, text="VTMS Installer", font=("Segoe UI", 20, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        ttk.Label(panel, textvariable=self.status, wraplength=480).grid(row=1, column=0, sticky="w")
        self.choose_adb = ttk.Button(panel, text="Pilih ADB…", command=self.pick_adb)
        self.choose_adb.grid(row=1, column=1, sticky="e")
        ttk.Label(panel, text="File APK").grid(row=2, column=0, sticky="w", pady=(12, 0))
        ttk.Label(panel, textvariable=self.apk_label, wraplength=475).grid(row=3, column=0, sticky="w")
        self.choose_apk = ttk.Button(panel, text="Pilih APK…", command=self.pick_apk)
        self.choose_apk.grid(row=3, column=1, sticky="e")
        ttk.Label(panel, text="Perangkat Android").grid(row=5, column=0, sticky="w", pady=(12, 4))
        self.refresh = ttk.Button(panel, text="Segarkan", command=self.refresh_devices)
        self.refresh.grid(row=5, column=1, sticky="e", pady=(12, 4))

        table = ttk.Frame(panel)
        table.grid(row=6, column=0, columnspan=2, sticky="nsew")
        self.tree = ttk.Treeview(table, columns=("model", "serial", "state"), show="headings",
                                 selectmode="browse", height=4)
        for key, label, width in (("model", "Model", 170), ("serial", "Nomor seri", 200),
                                  ("state", "Status", 140)):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, minwidth=85)
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.tree.pack(side="left", expand=True, fill="both")
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.update_controls())

        ttk.Label(panel, textvariable=self.hint, wraplength=550).grid(row=7, column=0, columnspan=2,
                                                                    sticky="w", pady=(5, 10))
        ttk.Label(panel, textvariable=self.target, wraplength=475).grid(row=8, column=0, sticky="w")
        self.install_button = ttk.Button(panel, text="Instal VTMS", command=self.confirm)
        self.install_button.grid(row=8, column=1, sticky="e")
        self.replace_box = ttk.Checkbutton(panel, text="Perbarui aplikasi yang sudah terpasang",
                                           variable=self.replace)
        self.replace_box.grid(row=9, column=0, sticky="w")
        ttk.Label(panel, text="Hasil instalasi").grid(row=11, column=0, sticky="w", pady=(12, 4))
        ttk.Button(panel, text="Salin log", command=self.copy_log).grid(
            row=11, column=1, sticky="e", pady=(12, 4))
        self.log = tk.Text(panel, height=6, wrap="word", state="disabled",
                           font=("Consolas", 10), padx=8, pady=6)
        self.log.grid(row=12, column=0, columnspan=2, sticky="nsew")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(70, self.poll)
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        if (base / APK_NAME).is_file():
            self.set_apk(base / APK_NAME)
        folder = Path(sys.executable).parent if getattr(sys, "frozen", False) else base
        executable = "adb.exe" if os.name == "nt" else "adb"
        for candidate in (folder / executable, folder / "platform-tools" / executable):
            if candidate.is_file():
                self.set_adb(str(candidate))
                break
        else:
            found = shutil.which(executable)
            if found:
                self.set_adb(found)
        self.update_controls()

    def append(self, message):
        self.log.configure(state="normal")
        self.log.insert("end", f"{message}\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def copy_log(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.log.get("1.0", "end-1c"))

    def selected(self):
        return next((self.devices.get(row) for row in self.tree.selection()), None)

    def update_controls(self):
        device = self.selected()
        self.target.set(f"Tujuan: {device.model} · {device.serial}" if device else
                        "Pilih perangkat yang siap.")
        for control in (self.choose_adb, self.choose_apk, self.replace_box):
            control.configure(state="disabled" if self.busy else "normal")
        self.refresh.configure(state="normal" if self.adb and not self.busy else "disabled")
        ready = self.adb and self.path and device and device.state == "device" and not self.busy
        self.install_button.configure(state="normal" if ready else "disabled")

    def start(self, action, done):
        self.busy = True
        self.update_controls()

        def worker():
            try:
                self.events.put(("done", done, action()))
            except Exception as error:
                self.events.put(("error", str(error)))

        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        while True:
            try:
                kind, *args = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self.append(*args)
                continue
            self.busy = False
            if kind == "error":
                if self.hint.get() == "Memeriksa perangkat…":
                    self.hint.set("Pemeriksaan gagal. Lihat log, lalu segarkan kembali.")
                self.append(f"Gagal: {args[0]}")
            else:
                callback, value = args
                callback(value)
            self.update_controls()
        self.root.after(70, self.poll)

    def pick_adb(self):
        file = filedialog.askopenfilename(parent=self.root, title="Pilih ADB",
                                          filetypes=[("Android Debug Bridge", "adb.exe"), ("Semua file", "*")])
        if file:
            self.set_adb(file)

    def set_adb(self, file):
        def ready(version):
            self.adb = file
            self.status.set(f"ADB terdeteksi · {Path(file).name}")
            self.append(version)
            self.refresh_devices()

        def check():
            version = adb.run(file, "version")
            if not version.startswith("Android Debug Bridge version "):
                raise RuntimeError("File yang dipilih bukan Android Debug Bridge.")
            return version

        self.start(check, ready)

    def pick_apk(self):
        file = filedialog.askopenfilename(parent=self.root, title="Pilih APK VTMS",
                                          filetypes=[("Android APK", "*.apk")])
        if file:
            self.set_apk(Path(file))

    def set_apk(self, path):
        try:
            version = apk_version(path)
        except ValueError as error:
            self.append(f"APK tidak dipilih: {error}")
            return
        self.path, self.version = path, version
        self.apk_label.set(f"{path.name}\ncom.vtms.client · Versi {version}")
        self.update_controls()

    def refresh_devices(self):
        previous = self.selected()
        self.tree.delete(*self.tree.get_children())
        self.devices.clear()
        self.hint.set("Memeriksa perangkat…")
        self.start(lambda: adb.devices(self.adb), lambda found: self.show_devices(found, previous))

    def show_devices(self, found, previous):
        for device in found:
            row = self.tree.insert("", "end", values=(device.model, device.serial,
                                                       LABELS.get(device.state, device.state)))
            self.devices[row] = device
            if device == previous or (len(found) == 1 and device.state == "device"):
                self.tree.selection_set(row)
        if any(device.state == "unauthorized" for device in found):
            self.hint.set("Setujui permintaan USB debugging pada perangkat, lalu segarkan.")
        elif any(device.state == "offline" for device in found):
            self.hint.set("Untuk perangkat offline, sambungkan ulang kabel USB lalu segarkan.")
        elif found:
            self.hint.set("Pilih perangkat tujuan berdasarkan nomor seri.")
        else:
            self.hint.set("Perangkat belum terdeteksi. Periksa kabel dan pengaturan USB debugging.")

    def confirm(self):
        device, source, version = self.selected(), self.path, self.version
        if not (device and source and self.adb) or self.busy or device.state != "device":
            return
        replace = self.replace.get()
        action = "Perbarui" if replace else "Pasang"
        if not messagebox.askokcancel(
            "Konfirmasi instalasi",
            f"{action} VTMS versi {version}?\n\nPerangkat: {device.model}\nNomor seri: {device.serial}",
            parent=self.root,
        ):
            return

        def install():
            with tempfile.TemporaryDirectory(prefix="vtms-apk-") as directory:
                package = Path(directory) / "VTMS.apk"
                shutil.copyfile(source, package)
                if apk_version(package) != version:
                    raise RuntimeError("Versi APK berubah. Pilih kembali APK untuk memeriksanya.")
                return adb.install(self.adb, device, package, replace,
                                   lambda message: self.events.put(("log", message)))

        self.append(f"Target: {device.model} · {device.serial}")
        self.start(install, self.append)

    def close(self):
        if self.busy:
            self.append("Tunggu sampai operasi ADB selesai sebelum menutup aplikasi.")
        else:
            self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Installer(window)
    window.mainloop()
