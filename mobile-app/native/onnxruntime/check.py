"""Проверяет собранные библиотеки: страницы 16 КБ, архитектура, символы. check.py <папка>"""

import hashlib
import struct
import sys
import zipfile
from pathlib import Path

PAGE = 16 * 1024
PT_LOAD = 1
AARCH64 = 183


def read_elf(path):
    """Выравнивание загружаемых сегментов, нужные символы, свои символы."""
    data = path.read_bytes()
    assert data[:5] == b"\x7fELF\x02", f"{path.name}: не 64-битный ELF"
    machine = struct.unpack_from("<H", data, 18)[0]
    assert machine == AARCH64, f"{path.name}: не arm64"

    segments, sections = struct.unpack_from("<QQ", data, 32)
    segment_size, segment_count = struct.unpack_from("<HH", data, 54)
    section_size, section_count, names = struct.unpack_from("<HHH", data, 58)
    aligns = []
    for index in range(segment_count):
        kind, _, _, _, _, _, _, align = struct.unpack_from(
            "<IIQQQQQQ", data, segments + index * segment_size
        )
        if kind == PT_LOAD:
            aligns.append(align)

    def text(at):
        return data[at : data.index(b"\0", at)].decode()

    headers = [
        struct.unpack_from("<IIQQQQIIQQ", data, sections + index * section_size)
        for index in range(section_count)
    ]
    by_name = {text(headers[names][4] + header[0]): header for header in headers}
    strings = by_name[".dynstr"][4]
    symbols = by_name[".dynsym"]
    needed, exported = set(), set()
    for at in range(symbols[4], symbols[4] + symbols[5], 24):
        name, _, _, section = struct.unpack_from("<IBBH", data, at)
        (exported if section else needed).add(text(strings + name))
    return aligns, needed, exported


def main(folder):
    runtime, bridge = folder / "libonnxruntime.so", folder / "libonnxruntime4j_jni.so"
    found = {path: read_elf(path) for path in (runtime, bridge)}
    for path, (aligns, _, _) in found.items():
        assert aligns and all(align % PAGE == 0 for align in aligns), (
            f"{path.name}: сегменты не выровнены под страницы 16 КБ: {aligns}"
        )
    exported = found[runtime][2]
    missing = {name for name in found[bridge][1] if name.startswith("Ort")} - exported
    assert not missing, f"В libonnxruntime.so нет {missing}: JNI не загрузится"
    assert "OrtGetApiBase" in exported
    assert any(name.startswith("Java_ai_onnxruntime_OrtSession_") for name in found[bridge][2])
    with zipfile.ZipFile(folder / "onnxruntime.jar") as jar:
        assert "ai/onnxruntime/OrtSession.class" in jar.namelist()
    for path in sorted(folder.iterdir()):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"{digest}  {path.stat().st_size:>9}  {path.name}")


main(Path(sys.argv[1]))
