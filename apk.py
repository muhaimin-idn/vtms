"""Read VTMS package metadata from the Android binary XML manifest."""
import re
import struct
from zipfile import ZipFile


def apk_version(path):
    try:
        with ZipFile(path) as archive:
            manifest = archive.getinfo("AndroidManifest.xml")
            if manifest.file_size > 2_000_000 or "classes.dex" not in archive.namelist():
                raise ValueError("Struktur APK tidak valid.")
            data = archive.read(manifest)

        def word(offset):
            return struct.unpack_from("<H", data, offset)[0]

        def integer(offset):
            return struct.unpack_from("<I", data, offset)[0]

        def utf8_length(offset):
            first = data[offset]
            if first & 0x80:
                return ((first & 0x7f) << 8) | data[offset + 1], offset + 2
            return first, offset + 1

        if word(0) != 3 or integer(4) != len(data):
            raise ValueError("Manifest Android tidak valid.")
        strings = []
        pos = word(2)
        if pos < 8:
            raise ValueError("Manifest Android tidak valid.")
        while pos + 8 <= len(data):
            kind, header, size = struct.unpack_from("<HHI", data, pos)
            if not 8 <= header <= size <= len(data) - pos:
                raise ValueError("Bagian manifest tidak valid.")
            if kind == 1:
                count = integer(pos + 8)
                if count > (size - header) // 4:
                    raise ValueError("Daftar string manifest tidak valid.")
                base = pos + integer(pos + 20)
                utf8 = integer(pos + 16) & 0x100
                for index in range(count):
                    start = base + integer(pos + header + 4 * index)
                    if utf8:
                        _, cursor = utf8_length(start)
                        length, cursor = utf8_length(cursor)
                        strings.append(data[cursor:cursor + length].decode("utf-8", "replace"))
                    else:
                        length, cursor = word(start), start + 2
                        if length & 0x8000:
                            length = ((length & 0x7fff) << 16) | word(cursor)
                            cursor += 2
                        strings.append(data[cursor:cursor + 2 * length].decode("utf-16-le", "replace"))
            if kind == 0x102:
                element = pos + header
                if strings[integer(element + 4)] == "manifest":
                    start, stride, count = struct.unpack_from("<HHH", data, element + 8)
                    attributes = {}
                    if stride < 20 or element + start + stride * count > pos + size:
                        raise ValueError("Atribut manifest tidak valid.")
                    for index in range(count):
                        offset = element + start + stride * index
                        key = strings[integer(offset + 4)]
                        value = integer(offset + 8)
                        if value != 0xffffffff:
                            attributes[key] = strings[value]
                        elif data[offset + 15] == 3:
                            attributes[key] = strings[integer(offset + 16)]
                    if attributes.get("package") != "com.vtms.client":
                        raise ValueError("Pilih APK dengan ID paket com.vtms.client.")
                    version = attributes.get("versionName", "")
                    if not re.fullmatch(r"[A-Za-z0-9._+ -]{1,80}", version):
                        raise ValueError("Versi APK tidak dapat dibaca.")
                    return version
            pos += size
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("File APK tidak dapat dibaca.") from error
    raise ValueError("Manifest APK tidak ditemukan.")
