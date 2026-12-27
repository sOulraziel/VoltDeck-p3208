# VoltDeck. Copyright (C) 2026 Mario Torres (sOulraziel). GPL-3.0, ver LICENSE y EXCEPCION.txt
"""Mediciones, WiFi y Bluetooth de la P3208 por su puerto USB, como lo hace el programa AiXun.

La fuente aparece como un puerto serie FTDI y pasa los mensajes a su modulo WiFi (ESP32).
Solo escribe la zona horaria (campo 0x5C), la red elegida (T), encender o apagar el WiFi (P) y el Bluetooth (Q), y
reiniciar el modulo (R). Las claves no se guardan, no se anotan y no salen de este archivo.
"""
import ctypes
import ipaddress
import os
import re
import struct
import threading
import time

import serial
from serial.tools import list_ports

FTDI = (0x0403, 0x6001)          # identificador que da la fuente segun su firmware
IDA, VUELTA = b"JC_to_esp32:", b"JC_from_esp32:"
CLAVES_REDES = bytes(range(0x60, 0x70))    # un campo por cada red encontrada
MAXIMO = 512                     # lo que admite la fuente en un mensaje
CANAL = rb"\{S:\d+,V:[-\d.]+,I:[-\d.]+\}"
MEDICION = re.compile(rb"\{host:\{T:\d+\},out:\{" + rb",".join([CANAL] * 4) + rb"\}\r\n")
PUERTO = threading.Lock()        # el puerto lo usa el panel o la ventana de WiFi, no los dos
CEDER = threading.Event()        # la ventana de WiFi pide al panel que lo suelte


class Falla(Exception):
    """Algo no salio; el texto es para la persona."""


def trama(tipo, datos):
    """Tipo, largo, dos ceros, un 1, datos y CRC-8 (polinomio 7)."""
    t = struct.pack("<HHHB", tipo, 8 + len(datos), 0, 1) + datos
    crc = 0
    for x in t:
        crc ^= x
        for _ in range(8):
            crc = (crc << 1 ^ 7) & 255 if crc & 128 else crc << 1
    return t + bytes([crc])


def respuestas(buf):
    """Separa los mensajes completos del modulo WiFi: [(tipo, datos)], lo que sobra."""
    lista = []
    while (i := buf.find(VUELTA)) >= 0:
        cuerpo = buf[i + len(VUELTA):]
        if len(cuerpo) < 4:
            return lista, buf[i:]
        tipo, largo = struct.unpack_from("<HH", cuerpo)
        if not 8 <= largo <= MAXIMO:
            buf = cuerpo
        elif len(cuerpo) < largo:
            return lista, buf[i:]
        else:
            lista.append((tipo, cuerpo[7:largo - 1]))
            buf = cuerpo[largo:]
    return lista, buf[-len(VUELTA):]


def separar(buf):
    """Mediciones (texto), mensajes JSON [(tipo, datos)] y lo que sobra de lo que llega por USB.

    Las mediciones pueden caer en medio de un mensaje: se sacan primero.
    """
    texto = b"".join(MEDICION.findall(buf))
    buf, mensajes = MEDICION.sub(b"", buf), []
    while (i := buf.find(b"CMD")) >= 0:
        cuerpo = buf[i + 3:]
        otro = cuerpo.find(b"CMD")
        largo = int.from_bytes(cuerpo[2:4], "little") if len(cuerpo) >= 4 else 0
        if len(cuerpo) >= 4 and (cuerpo[1] != 0xAA or not 8 <= largo <= 2 * MAXIMO):
            buf = cuerpo
        elif len(cuerpo) >= 4 and len(cuerpo) >= largo:
            mensajes.append((int.from_bytes(cuerpo[:2], "little"), cuerpo[7:largo - 1]))
            buf = cuerpo[largo:]
        elif otro >= 0:                        # se perdio el final de este mensaje
            buf = cuerpo[otro:]
        else:
            break
    return texto, mensajes, buf[-1500:]


def campos(datos):
    """Valores de una lista de campos clave, largo, valor."""
    i = 0
    while i + 2 <= len(datos):
        yield datos[i + 2:i + 2 + datos[i + 1]]
        i += 2 + datos[i + 1]


def leer_redes(datos):
    """Redes al alcance de la fuente, de mas a menos senal (barras, de 0 a 4).

    Cada una: largo del nombre, nombre, 6 de la MAC, senal, seguridad y un dato sin identificar.
    La fuente real da seguridad 0 en todas: no sirve para saber si piden clave.
    """
    redes = {}
    for r in campos(datos):
        nombre, resto = r[1:1 + r[0]] if r else b"", r[1 + r[0]:] if r else b""
        try:
            red = nombre.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if red and len(resto) >= 8:
            redes[red] = max(redes.get(red, 0), min(resto[6], 4))
    return [{"red": r, "senal": s} for r, s in sorted(redes.items(), key=lambda x: -x[1])]


def orden_red(red, clave, seguridad=0):
    """Campo T: "red;clave;" y el minimo de seguridad; 0 las admite todas, como manda AiXun."""
    r, c = red.encode(), clave.encode()
    if not 1 <= len(r) <= 32 or ";" in red:
        raise Falla("La fuente no admite ese nombre de red.")
    if ";" in clave:
        raise Falla("La fuente no admite claves con punto y coma.")
    if clave and not 8 <= len(c) <= 63:
        raise Falla("La clave de un WiFi tiene entre 8 y 63 caracteres.")
    valor = r + b";" + c + b";" + str(int(seguridad)).encode()
    return b"T" + bytes([len(valor)]) + valor


def puertos():
    return [x.device for x in list_ports.comports() if (x.vid, x.pid) == FTDI]


def conectados():
    """Identificadores de los aparatos USB enchufados ahora, tengan driver o no."""
    if os.name != "nt":
        return []
    cfg, largo = ctypes.WinDLL("cfgmgr32"), ctypes.c_ulong()
    filtro = ctypes.c_wchar_p("USB"), 0x101       # los del USB (1) que estan presentes (0x100)
    if cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(largo), *filtro) or not largo.value:
        return []
    lista = ctypes.create_unicode_buffer(largo.value)
    if cfg.CM_Get_Device_ID_ListW(filtro[0], lista, largo, filtro[1]):
        return []
    return [x for x in lista[:].split("\0") if x]


def falta_driver():
    """Hay un aparato con el identificador de la fuente, pero Windows no le dio puerto."""
    clave = "VID_%04X&PID_%04X" % FTDI
    return not puertos() and any(clave in x.upper() for x in conectados())


def abrir(puerto):
    return serial.serial_for_url(puerto, 115200, timeout=0.1, write_timeout=2)


class Usb:
    """Una conversacion por USB con la fuente."""
    def __init__(self, puerto):
        try:
            self.s = abrir(puerto)
        except (OSError, ValueError):
            raise Falla("Otro programa está usando el USB de la fuente. "
                        "Cierra AiXun y prueba otra vez.") from None
        self.buf = b""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.s.close()

    def comprobar(self):
        """Pregunta quien es antes de nada, por si es otro aparato con el mismo chip."""
        self.s.reset_input_buffer()
        self.s.write(b"JC_version")
        limite, visto = time.monotonic() + 2, b""
        while time.monotonic() < limite:
            visto += self.s.read(256)
            if m := re.search(rb"JCID_P3208_version([\d.]+)", visto):
                self.version = "V" + m[1].decode().zfill(5)
                return
        raise Falla("Lo que está conectado no contestó como la fuente. Revisa que esté "
                    "encendida y que el cable sea de datos.")

    def medir(self, si):
        """La fuente manda (o deja de mandar) sus mediciones por USB. No cambia nada mas."""
        self.s.write(b"JC_cv_upload_open" if si else b"JC_cv_upload_close")

    def preguntar(self, peticion):
        self.s.write(b"CMD" + peticion)

    def recibir(self):
        """Lo que haya llegado: (texto de mediciones, [(tipo, datos)])."""
        texto, mensajes, self.buf = separar(self.buf + self.s.read(2048))
        return texto, mensajes

    def enviar(self, tipo, datos):
        self.s.write(IDA + trama(tipo, datos) + b"\r\n")

    def pedir(self, tipo, datos, campo, espera):
        """Envia y espera la respuesta; None si no llega. Una lista vacia llega sin campo."""
        self.enviar(tipo, datos)
        limite = time.monotonic() + espera
        while time.monotonic() < limite:
            lista, self.buf = respuestas(self.buf + self.s.read(1024))
            for t, d in lista:
                if t == 0xAA00 | tipo and (campo is None or d[:1] == campo):
                    return d
        return None

    def ip(self):
        """IP de la fuente en el WiFi; None si no esta conectada."""
        d = self.pedir(1, b"T", b"T", 2)
        try:
            texto = d[2:2 + d[1]].decode("ascii") if d else ""
            ip = ipaddress.IPv4Address(texto)
            return texto if int(ip) else None
        except (ValueError, IndexError):       # "ip_lost"
            return None

    def zona(self, nueva=None):
        """Zona horaria del modulo WiFi ("1" y su nombre). Con `nueva` la escribe y la vuelve a leer."""
        if nueva:
            self.enviar(4, b"\x5C" + bytes([len(nueva)]) + nueva)
            time.sleep(0.3)
        d = self.pedir(2, b"\x5C", b"\x5C", 2)
        return d[2:2 + d[1]] if d and len(d) > 2 else b""

    def encendido(self, campo):
        """Si el WiFi (P) o el Bluetooth (Q) esta encendido: 1 = apagado, 2 = encendido."""
        d = self.pedir(2, campo, campo, 3)
        return {b"1": False, b"2": True}.get(d[2:3]) if d else None

    def poner(self, campo, si):
        """Enciende o apaga el WiFi o el Bluetooth y lo comprueba."""
        self.enviar(4, campo + (b"\x012" if si else b"\x011"))
        for _ in range(6):
            time.sleep(1)
            if self.encendido(campo) == si:
                return
        raise Falla("La fuente no confirmó el cambio. Mira cómo quedó en su pantalla.")

    def redes(self, espera=0):
        """Redes al alcance. Recien encendido el WiFi tarda unos segundos en tenerlas."""
        limite = time.monotonic() + espera
        while True:
            d = self.pedir(1, CLAVES_REDES, None, 3)
            redes = leer_redes(d or b"")
            if redes or time.monotonic() > limite:
                return redes
            time.sleep(1)

    def guardadas(self):
        """{red: clave} de las que recuerda la fuente. Las claves no salen de esta clase."""
        d = self.pedir(2, CLAVES_REDES, None, 3) or b""
        partes = [v.decode("utf-8", "replace").split(";") for v in campos(d)]
        return {p[0]: p[1] for p in partes if len(p) > 1 and p[0]}

    def actual(self):
        """Nombre de la red que tiene puesta."""
        d = self.pedir(2, b"T", b"T", 3) or b""
        return d[2:].decode("utf-8", "replace").split(";")[0]

    def esperar_ip(self, intentos=30, pausa=1.5):
        """La fuente real tardo entre 20 y 32 segundos en volver a su red."""
        for _ in range(intentos):
            if ip := self.ip():
                return ip
            time.sleep(pausa)
        return None

    def conectar(self, red, clave):
        """Con clave None usa la que la fuente ya tiene guardada para esa red."""
        if clave is None:
            clave = self.guardadas().get(red)
            if clave is None:
                raise Falla("La fuente ya no tiene guardada esa red. Escribe la clave.")
        orden = orden_red(red, clave)
        if self.encendido(b"P") is False:
            self.poner(b"P", True)
        self.enviar(4, orden)
        time.sleep(1)
        self.enviar(4, b"R\x013")              # la red nueva se usa al reiniciar el modulo
        time.sleep(4)
        if ip := self.esperar_ip():
            return ip
        raise Falla("La fuente no pudo entrar a esa red. Revisa la clave y que sea de 2.4 GHz.")


class Asistente:
    """Lo que hay detras de la ventana de WiFi. Una operacion a la vez, en segundo plano."""
    RADIOS = {"wifi": b"P", "bluetooth": b"Q"}

    def __init__(self, al_conectar):
        self.al_conectar = al_conectar
        self.turno = threading.Lock()
        self.paso, self.falla = "", ""         # paso: "", leyendo, conectando, wifi, bluetooth, listo
        self.datos = {"leida": False, "wifi": None, "bluetooth": None, "ip": None,
                      "actual": "", "redes": [], "guardadas": []}
        self.red = ""

    def resumen(self):
        n = None if self.turno.locked() else len(puertos())
        return {"usb": n, "paso": self.paso, "falla": self.falla, "red": self.red, **self.datos}

    def empezar(self, paso, *datos):
        """False si ya hay una operacion en marcha."""
        if not self.turno.acquire(blocking=False):
            return False
        self.paso, self.falla = paso, ""
        threading.Thread(target=self.hacer, args=(paso, *datos), daemon=True).start()
        return True

    def leer(self, u, espera=0):
        wifi = u.encendido(b"P")
        self.datos = {"leida": True, "wifi": wifi, "bluetooth": u.encendido(b"Q"),
                      "ip": u.ip() if wifi else None, "actual": u.actual(),
                      "redes": u.redes(espera) if wifi else [], "guardadas": sorted(u.guardadas())}

    def hacer(self, paso, *datos):
        final = ""
        CEDER.set()
        mio = PUERTO.acquire(timeout=8)
        try:
            if not mio:
                raise Falla("El panel está usando el USB. Prueba otra vez.")
            hay = puertos()
            if not hay:
                raise Falla("No veo la fuente por USB. Conecta el cable y revisa que esté encendida.")
            if len(hay) > 1:
                raise Falla("Hay más de un aparato de este tipo por USB. Deja solo la fuente.")
            with Usb(hay[0]) as u:
                u.comprobar()
                if paso == "conectando":
                    self.red = datos[0]
                    u.conectar(*datos)
                    final = "listo"
                elif paso in self.RADIOS:
                    u.poner(self.RADIOS[paso], datos[0])
                prendido = paso == "wifi" and datos[0]
                self.leer(u, 20 if prendido else 5)
                if prendido and self.datos["actual"]:
                    self.datos["ip"] = self.datos["ip"] or u.esperar_ip()
                    if not self.datos["ip"]:
                        raise Falla("El WiFi está encendido, pero la fuente no entró a su red.")
                if self.datos["ip"] and paso != "leyendo":
                    self.al_conectar(self.datos["ip"])
        except Falla as e:
            self.falla = str(e)
        except (OSError, ValueError):          # sin detalles: podrian llevar la clave
            self.falla = "Se cortó la conexión USB. Revisa el cable y prueba otra vez."
        finally:
            if mio:
                PUERTO.release()
            CEDER.clear()
            self.paso = final
            self.turno.release()
