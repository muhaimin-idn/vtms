# VTMS Installer

Aplikasi Windows x86 berbasis Python dan Tkinter. File EXE berisi APK VTMS
versi 1.00.2501.02 dan runtime Python.

## Penggunaan

1. Pasang Android Platform Tools. Tambahkan ke PATH atau pilih `adb.exe` dari aplikasi.
2. Sambungkan perangkat Android via USB. Aktifkan USB debugging dan setujui izin pada perangkat.
3. Klik **Segarkan** dan pilih perangkat berstatus **Siap**.
4. Klik **Instal VTMS**, lalu cocokkan nomor seri pada dialog konfirmasi.
5. Setelah paket terverifikasi, buka VTMS pada Android. Jika operasi gagal, klik **Salin log** untuk mendapatkan detail ADB.

Pilih opsi pembaruan hanya saat mengganti instalasi VTMS yang sudah ada.
ADB akan memeriksa kompatibilitas dan tanda tangan APK.

## Build Win32

Gunakan Python 3.12 dan PyInstaller 6.17.0. Siapkan runtime CPython **Windows
x86** dengan Tcl/Tk, wheel PyInstaller **win32**, dan APK asli dari ZIP yang
diberikan. Build ini memakai runtime Astral
`cpython-3.12.16+20261201-i686-pc-windows-msvc-install_only.tar.gz`
yang diekstrak ke direktori berisi folder `python`.

```text
python -m pip install pyinstaller==6.17.0
python -m pip download --no-deps --only-binary=:all: --platform win32 pyinstaller==6.17.0
python build_win32.py <runtime/python> <pyinstaller-win32.whl> <vtms.apk> dist/VTMS-Installer-win32.exe
```
