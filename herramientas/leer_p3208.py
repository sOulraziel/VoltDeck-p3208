#!/usr/bin/env python3
# VoltDeck. Copyright (C) 2026 Mario Torres (sOulraziel). GPL-3.0, ver LICENSE y EXCEPCION.txt
"""Lee la AiXun P3208 por WiFi, sin el programa AiXun. Solo Python 3, sin librerias.

Uso:  python leer_p3208.py 192.168.1.50             solo conecta y escucha
      python leer_p3208.py 192.168.1.50  --leer     ademas pide datos (no cambia nada)
      python leer_p3208.py 192.168.1.50  --medir    activa el envio de mediciones, las
                                                    muestra y al terminar lo deja apagado

Con --leer envia unicamente tres peticiones, las mismas que hace AiXun al conectar:
  0x6600 saludo, 0x6610 leer datos del equipo, 0x6611 leer su configuracion.
Con --medir cambia ademas un solo ajuste, el 0x58 (enviar mediciones: 2 si, 1 no).
No contiene ningun comando que cambie voltaje, corriente o salidas.
La clave del WiFi viene en la configuracion: el programa nunca la muestra.
"""
import ipaddress
import re
import socket
import struct
import sys
import time

PUERTO = 6666
SALUDO, LEER_DATOS, LEER_CONFIG = 0x6600, 0x6610, 0x6611
PERMITIDOS = {SALUDO, LEER_DATOS, LEER_CONFIG}
TELEMETRIA = 0xAA20
CLAVE_TELEMETRIA = 0x58          # "2" = la fuente envia mediciones, "1" = no
ATRIBUTOS_VISIBLES = {1, 2, 3, 4, 7}
SEGUNDOS = 20

CANAL = re.compile(r"\{S:(\d+),V:(-?[\d.]+),I:(-?[\d.]+)\}")
MUESTRA = re.compile(r"\{host:\{T:(\d+)\},out:\{((?:\{S:[^{}]*\},?)+)\}")


def trama(tipo, datos=b"\0"):
    if tipo not in PERMITIDOS:
        raise ValueError(f"tipo 0x{tipo:04X} no permitido: este programa solo lee")
    return struct.pack("<HH3x", tipo, 7 + len(datos)) + datos


def trama_mediciones(encender):
    """La unica escritura del programa: ajuste 0x58 = "2" (enviar) o "1" (no enviar)."""
    datos = bytes([CLAVE_TELEMETRIA, 1]) + (b"2" if encender else b"1")
    return struct.pack("<HH3x", 0x6612, 7 + len(datos)) + datos


def apagar_mediciones(s, ip):
    """Vuelve a poner 0x58 en "1"; si la conexion se perdio, abre otra."""
    try:
        s.sendall(trama_mediciones(False))
        print("Envio de mediciones apagado (0x58 = 1).")
        time.sleep(1)
        return
    except OSError:
        pass
    try:
        with socket.create_connection((ip, PUERTO), timeout=5) as otra:
            otra.sendall(trama(SALUDO))
            time.sleep(1)
            otra.sendall(trama_mediciones(False))
            time.sleep(1)
        print("Envio de mediciones apagado (0x58 = 1), con una conexion nueva.")
    except OSError as e:
        print(f"ATENCION: no pude volver a poner 0x58 en 1 ({e}).")


def separar(buf):
    """Devuelve ([(tipo, datos)], resto). Largo total en los bytes 2-3."""
    tramas = []
    while len(buf) >= 4:
        tipo, largo = struct.unpack_from("<HH", buf)
        if tipo >> 8 not in (0xAA, 0xFF, 0x66) or not 8 <= largo <= 4096:
            buf = buf[1:]        # desalineado: buscar el siguiente inicio
            continue
        if len(buf) < largo:
            break
        tramas.append((tipo, buf[7:largo - 1]))
        buf = buf[largo:]
    return tramas, buf


def muestras(datos):
    """[(segundos encendida, [(estado, voltios, amperios), ...])]"""
    texto = datos.decode("latin-1")
    return [(int(t), [(int(s), float(v), float(i)) for s, v, i in CANAL.findall(c)])
            for t, c in MUESTRA.findall(texto)]


def campos(datos):
    """Lista de clave (1 byte), largo (1 byte), valor."""
    pos, lista = 0, []
    while pos + 2 <= len(datos) and datos[pos]:
        clave, largo = datos[pos], datos[pos + 1]
        lista.append((clave, datos[pos + 2:pos + 2 + largo]))
        pos += 2 + largo
    return lista


def puerto_anunciado(ip):
    """Pregunta por mDNS, directamente a la fuente, que puerto anuncia."""
    nombre = b"".join(bytes([len(p)]) + p for p in (b"_http", b"_tcp", b"local")) + b"\0"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        try:
            s.sendto(b"\0\1\0\0\0\1\0\0\0\0\0\0" + nombre + b"\0\x0c\0\1", (ip, 5353))
            r = s.recvfrom(4096)[0]
        except OSError:
            return None
    # Registro SRV: tipo 33, clase IN (con o sin bit de cache), TTL, largo, prioridad, peso, puerto
    m = re.search(rb"\0\x21[\0\x80]\x01.{4}..\0.\0.(..)", r, re.S)
    return int.from_bytes(m[1], "big") if m else None


def mostrar(tipo, datos):
    if tipo == TELEMETRIA:
        lista = muestras(datos)
        if not lista:
            print(f"  0xAA20 con {len(datos)} bytes, formato no reconocido: {datos[:120]!r}")
        for t, canales in lista:
            print(f"  t={t}s  " + "  ".join(
                f"[{n}] S={s} {v:.3f} V {i:.3f} A" for n, (s, v, i) in enumerate(canales, 1)))
    elif tipo == 0xFF10:
        for clave, valor in campos(datos):
            texto = valor.decode("latin-1") if clave in ATRIBUTOS_VISIBLES else "(oculto)"
            print(f"  dato 0x{clave:02X} ({len(valor)} bytes): {texto}")
    elif tipo == 0xFF11:
        for clave, valor in campos(datos):
            texto = valor.decode("latin-1") if clave == CLAVE_TELEMETRIA else "(oculto)"
            print(f"  ajuste 0x{clave:02X} ({len(valor)} bytes): {texto}")
    else:
        print(f"  trama 0x{tipo:04X}, {len(datos)} bytes")


def escuchar(s, buf, segundos, hasta=None):
    """Muestra lo que llega. Termina antes si llega una trama del tipo `hasta`.
    `buf` (bytearray) guarda la trama a medias para la siguiente llamada."""
    total, fin = 0, time.time() + segundos
    s.settimeout(0.5)
    while time.time() < fin:
        try:
            parte = s.recv(4096)
        except socket.timeout:
            continue
        if not parte:
            print("  La fuente cerro la conexion.")
            return total, True
        tramas, buf[:] = separar(bytes(buf) + parte)
        for tipo, datos in tramas:
            total += 1
            mostrar(tipo, datos)
        if any(tipo == hasta for tipo, _ in tramas):
            break
    if not total:
        print(f"  Nada reconocible ({len(buf)} bytes sueltos).")
    return total, False


def main():
    args = sys.argv[1:]
    medir = "--medir" in args
    leer = medir or "--leer" in args
    args = [a for a in args if a not in ("--leer", "--medir")]
    if len(args) != 1:
        sys.exit(__doc__)
    try:
        dir_ip = ipaddress.IPv4Address(args[0])
    except ValueError:
        sys.exit("Esa IP no es valida.")
    if not dir_ip.is_private:
        sys.exit("Usa la IP local de la fuente, no una direccion de internet.")
    ip = str(dir_ip)

    print("Puerto que anuncia la fuente:", puerto_anunciado(ip) or "sin respuesta")
    try:
        s = socket.create_connection((ip, PUERTO), timeout=5)
    except OSError as e:
        sys.exit(f"Puerto {PUERTO}: no conecta ({e})")
    with s:
        print(f"Puerto {PUERTO}: ABIERTO. Escuchando 5 s sin enviar nada...")
        buf = bytearray()
        cerrada = escuchar(s, buf, 5)[1]
        if leer and not cerrada:
            for texto, tipo, espera in (("Saludo", SALUDO, 0xFF00),
                                        ("Datos del equipo", LEER_DATOS, 0xFF10),
                                        ("Configuracion", LEER_CONFIG, 0xFF11)):
                print(f"{texto} (0x{tipo:04X}):")
                s.sendall(trama(tipo))
                if escuchar(s, buf, 4, espera)[1]:
                    return
            try:
                if medir:
                    print("Activando el envio de mediciones (0x58 = 2)")
                    s.sendall(trama_mediciones(True))
                print(f"Escuchando mediciones {SEGUNDOS} s...")
                escuchar(s, buf, SEGUNDOS)
            finally:
                if medir:
                    apagar_mediciones(s, ip)
    print("--- FIN")


if __name__ == "__main__":
    main()
