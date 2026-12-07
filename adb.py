"""Run ADB and associate every device operation with one serial."""
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class Device:
    serial: str
    state: str
    model: str
    transport: str


def run(adb, *arguments, timeout=20):
    try:
        result = subprocess.run(
            [adb, *arguments], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("ADB tidak merespons dalam batas waktu.") from error
    output = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    if result.returncode:
        raise RuntimeError(output or f"ADB berhenti dengan kode {result.returncode}.")
    return output


def devices(adb):
    output = run(adb, "devices", "-l")
    found = False
    results = []
    for line in output.splitlines():
        if line.strip() == "List of devices attached":
            found = True
            continue
        parts = line.split()
        if not found or len(parts) < 2 or line.startswith(("*", "adb:")):
            continue
        serial, state, *details = parts
        properties = dict(part.split(":", 1) for part in details if ":" in part)
        results.append(Device(serial, state, properties.get("model", "—").replace("_", " "),
                              properties.get("transport_id", "")))
    if not found:
        raise RuntimeError(output or "Daftar perangkat ADB tidak tersedia.")
    return results


def install(adb, device, path, replace, report):
    if device not in devices(adb) or device.state != "device":
        raise RuntimeError("Perangkat berubah atau terputus. Segarkan daftar lalu pilih ulang.")
    target = ("-t", device.transport) if device.transport else ("-s", device.serial)
    report("Memasang APK…")
    flags = ("-r",) if replace else ()
    output = run(adb, *target, "install", *flags, str(path), timeout=300)
    if "Success" not in output.splitlines():
        raise RuntimeError(output or "ADB tidak mengonfirmasi instalasi.")
    report(output)
    report("Memverifikasi paket…")
    try:
        installed = run(adb, *target, "shell", "pm", "path", "com.vtms.client")
        if not any(line.startswith("package:") for line in installed.splitlines()):
            raise RuntimeError("Paket com.vtms.client tidak ditemukan.")
    except (RuntimeError, OSError) as error:
        raise RuntimeError(f"ADB melaporkan pemasangan selesai, tetapi verifikasi gagal. {error}") from error
    return "VTMS terpasang dan terverifikasi. Buka VTMS di perangkat untuk memeriksa aplikasi."
