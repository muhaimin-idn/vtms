"""Assemble a Windows x86 one-file build using CPython 3.12 and PyInstaller 6.17."""
import argparse
import shutil
import struct
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from PyInstaller.archive.writers import CArchiveWriter, ZlibArchiveWriter

ROOT = Path(__file__).resolve().parent
BOOTLOADER = "PyInstaller/bootloader/Windows-32bit-intel/runw.exe"
APK_NAME = "vtms_release_1.00.2501.02.PT.MKPsign.apk"


def build(runtime, wheel, package, output):
    if sys.version_info[:2] != (3, 12):
        raise ValueError("Build memerlukan Python 3.12.")
    header = (runtime / "python312.dll").read_bytes()
    pe_offset = struct.unpack_from("<I", header, 60)[0]
    if header[pe_offset:pe_offset + 6] != b"PE\0\0\x4c\x01":
        raise ValueError("Runtime Windows x86 diperlukan.")
    with tempfile.TemporaryDirectory(prefix="build-vtms-") as sandbox:
        work = Path(sandbox)
        library = work / "base_library.zip"
        # The startup codecs must be readable before extension modules can load.
        with ZipFile(library, "w") as archive:
            for path in sorted((runtime / "Lib").rglob("*.py")):
                relative = path.relative_to(runtime / "Lib")
                if relative.parts[0] not in {"site-packages", "test", "idlelib", "ensurepip"}:
                    archive.write(path, relative.as_posix())
        pyz = work / "PYZ.pyz"
        ZlibArchiveWriter(pyz, [])
        startup = work / "startup.py"
        startup.write_text(
            'import os, sys\n'
            'sys.frozen = True\n'
            'os.environ["TCL_LIBRARY"] = os.path.join(sys._MEIPASS, "tcl", "tcl8.6")\n'
            'os.environ["TK_LIBRARY"] = os.path.join(sys._MEIPASS, "tcl", "tk8.6")\n',
            encoding="utf-8",
        )
        entries = [
            ("startup", str(startup), True, "s"),
            ("main", str(ROOT / "main.py"), True, "s"),
            ("PYZ.pyz", str(pyz), False, "z"),
        ]

        def add(name, path, kind="x"):
            windows_name = str(name).replace("/", "\\")
            entries.append((windows_name, str(path), True, kind))

        for name in ("apk.py", "adb.py"):
            add(name, ROOT / name)
        add("base_library.zip", library)
        add(APK_NAME, package)
        add("licenses/Python.txt", runtime / "LICENSE.txt")
        with ZipFile(wheel) as boot:
            license_name = next(name for name in boot.namelist() if name.endswith("/licenses/COPYING.txt"))
            license_file = work / "PyInstaller.txt"
            license_file.write_bytes(boot.read(license_name))
            add("licenses/PyInstaller.txt", license_file)
        for name in ("python312.dll", "vcruntime140.dll"):
            add(name, runtime / name, "b")
        for path in sorted((runtime / "DLLs").iterdir()):
            if path.suffix in {".pyd", ".dll"} and not path.name.startswith(("_test", "_ctypes_test")):
                add(path.name, path, "b")
        tcl = runtime / "tcl"
        for directory in ("tcl8.6", "tk8.6"):
            if not (tcl / directory).is_dir():
                raise ValueError(f"Runtime tidak memiliki direktori {directory}.")
            for path in sorted((tcl / directory).rglob("*")):
                if path.is_file():
                    add(path.relative_to(runtime), path)
        archive = work / "application.pkg"
        CArchiveWriter(archive, entries, "python312.dll")
        output.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(wheel) as boot, boot.open(BOOTLOADER) as exe, output.open("wb") as result:
            shutil.copyfileobj(exe, result)
            with archive.open("rb") as payload:
                shutil.copyfileobj(payload, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime", "wheel", "apk", "output"):
        parser.add_argument(name, type=Path)
    arguments = parser.parse_args()
    build(arguments.runtime, arguments.wheel, arguments.apk, arguments.output)
