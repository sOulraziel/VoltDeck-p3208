#!/usr/bin/env python3
# VoltDeck. Copyright (C) 2026 Mario Torres (sOulraziel). GPL-3.0, ver LICENSE y EXCEPCION.txt
"""Crea la app de Windows en app/VoltDeck/. Requiere pywebview, pyserial y pyinstaller."""
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
RAYO = [(.56, .12), (.26, .56), (.46, .56), (.40, .88), (.74, .42), (.53, .42)]


def dentro(x, y):
    r = False
    for (x1, y1), (x2, y2) in zip(RAYO, RAYO[1:] + RAYO[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            r = not r
    return r


def png(n):
    filas = b""
    for j in range(n):
        filas += b"\0"
        for i in range(n):
            x, y = (i + .5) / n, (j + .5) / n
            dx, dy = max(.2 - x, x - .8, 0), max(.2 - y, y - .8, 0)
            fondo = dx * dx + dy * dy <= .04      # cuadro con esquinas redondeadas
            filas += (b"\xff\xff\xff\xff" if dentro(x, y) else
                      b"\x25\x7d\xe0\xff" if fondo else b"\0\0\0\0")

    def bloque(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + bloque(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
            + bloque(b"IDAT", zlib.compress(filas)) + bloque(b"IEND", b""))


def icono(ruta):
    imagenes = [(n, png(n)) for n in (16, 32, 48, 256)]
    cab, pos = struct.pack("<HHH", 0, 1, len(imagenes)), 6 + 16 * len(imagenes)
    for n, d in imagenes:
        cab += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(d), pos)
        pos += len(d)
    ruta.write_bytes(cab + b"".join(d for _, d in imagenes))


def main():
    trabajo = Path(tempfile.gettempdir()) / "construccion-voltdeck"
    trabajo.mkdir(exist_ok=True)
    icono(trabajo / "panel.ico")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed",
                    "--name", "VoltDeck", "--icon", str(trabajo / "panel.ico"),
                    "--add-data", f"{AQUI / 'panel.html'}:.",
                    "--paths", str(RAIZ / "herramientas"), "--paths", str(AQUI),
                    "--distpath", str(RAIZ / "app"), "--workpath", str(trabajo),
                    "--specpath", str(trabajo), str(AQUI / "app_p3208.py")], check=True)
    for aviso in ("LICENSE", "EXCEPCION.txt", "AVISOS-DE-TERCEROS.txt"):      # deben ir siempre con el programa
        if (RAIZ / aviso).exists():
            shutil.copy(RAIZ / aviso, RAIZ / "app" / "VoltDeck")


if __name__ == "__main__":
    main()
