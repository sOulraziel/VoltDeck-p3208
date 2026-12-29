#!/usr/bin/env python3
# VoltDeck. Copyright (C) 2026 Mario Torres (sOulraziel). GPL-3.0, ver LICENSE y EXCEPCION.txt
"""Panel para la AiXun P3208, sin el programa AiXun. No cambia ninguna salida.

Uso:  python panel_p3208.py [IP_DE_LA_FUENTE] [--solo-pc]
      Sin IP usa la ultima que funciono, y si cambio busca la fuente en la red.
      Con --solo-pc no se abre al celular.

Mientras alguien tiene el panel abierto activa el ajuste 0x58 (enviar mediciones).
Al cerrar la pagina o este programa lo devuelve a como estaba. Tambien le pide su estado
(CC/CV y protocolo de carga) cada poco. Desde la ventana de ajustes, y solo en esta PC, puede
cambiar lo que esta en AJUSTES. Nunca envia voltaje, corriente ni encendido de salidas.
Los cortes quedan en registro_cortes.csv.
"""
import argparse
import csv
import http.server
import ipaddress
import json
import os
import queue
import re
import socket
import struct
import sys
import threading
import time
import traceback
import webbrowser
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import islice
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "herramientas"))
import leer_p3208 as p  # noqa: E402

PUERTO_WEB = 8765
IP_INICIAL = "192.0.2.1"     # reservada, no existe: la primera vez se busca la fuente en la red
CONFIG = 0xFF11
TICK = 0.2               # segundos entre envios a la pantalla
RITMO = 96               # mediciones por segundo que manda la fuente
HISTORIA = RITMO * 125   # mediciones guardadas (algo mas de 2 minutos)
SIN_DATOS = 5            # segundos sin mediciones para darlo por cortado
GRACIA = 10              # segundos de espera al cerrarse la ultima pagina
ESPERAS = (1, 2)         # segundos entre intentos; asi la encuentra pronto al encenderla
AL_CERRAR = ("preguntar", "reloj", "cerrar")
ESTADO = 0xAAC4          # mensaje JSON con lo que muestra la pantalla de la fuente
AVISOS = 0xAAC3          # mensaje JSON con idioma y sonido
IDIOMAS = ("Chino", "Inglés", "Portugués", "Español", "Ruso")   # orden del menu de la fuente
IDIOMAS_APP = ("auto", "es", "en")   # auto: el de Windows; si no es espanol, ingles
# Consultar el estado mientras mide hace que la fuente deje de mandar mediciones, a veces casi un
# minuto (comprobado con la 2.20). Por eso se lee al conectar, antes de medir, y despues solo a pedido.
LECTURA = 7.5            # segundos que dura una lectura; el protocolo se ve 2 s de cada 7
VIGENCIA = 60            # segundos que se muestra lo leido: despues ya pudo cambiar
CALLADA = 2              # segundos sin mediciones para volver a pedirlas sin cortar
# Pantallas de la fuente segun su firmware. El protocolo solo se actualiza en las de USB.
PANTALLAS = {**dict.fromkeys(("1", "2", "3", "9", "10"), "dc"),
             **dict.fromkeys(("4", "5", "6", "11"), "bateria"),
             **dict.fromkeys(("7", "8"), "usb")}
# Nombres de las salidas.
NOMBRES = ["Tipo C", "Tipo A", "Batería", "Salida DC"]
# Lo unico que se puede cambiar: campo y valor exactos que se envian con 0x6612.
# Los campos 3, 4 y 5 de la fuente son las salidas: no deben estar aqui.
AJUSTES = {"sonido": {"si": b"\x40\x01\x03", "no": b"\x40\x01\x04"},
           "reposo": {str(s): b"\x07\x05\x01" + struct.pack("<I", s)
                      for s in (60, 300, 600, 1800, 3600)}}
ZONA = 0x5C              # zona horaria del modulo WiFi: "1" y el nombre de la zona
# Zonas de la lista que ofrece AiXun.
ZONAS = {"America/Mexico_City": "Centro de México", "America/Los_Angeles": "Los Ángeles y Tijuana",
         "America/Phoenix": "Arizona y Sonora", "America/Denver": "Denver",
         "America/Chicago": "Chicago", "America/New_York": "Nueva York",
         "America/Guatemala": "Centroamérica", "America/Bogota": "Bogotá y Lima",
         "America/Caracas": "Caracas", "America/La_Paz": "La Paz",
         "America/Santiago": "Santiago", "America/Argentina/Buenos_Aires": "Buenos Aires",
         "America/Sao_Paulo": "São Paulo", "Etc/GMT": "Hora universal (UTC)"}
AJUSTES["zona"] = {z.replace("/", "-"): bytes([ZONA, len(z) + 1]) + b"1" + z.encode()
                   for z in ZONAS}


def idioma_del_sistema():
    """"es" si Windows (o el sistema) esta en espanol; si no, "en"."""
    if os.name == "nt":
        import ctypes
        return "es" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0A else "en"
    return "es" if os.environ.get("LC_ALL", os.environ.get("LANG", "")).startswith("es") else "en"


class Corte(Exception):
    """Se perdio la conexion o dejaron de llegar mediciones."""


def es_p3208(datos):
    return datos.get(1, b"").startswith(b"P3208")


def pedir_estado(encender, tipo=0x00C2):
    """Peticion 0x00C2: empezar o dejar de enviar el estado. No cambia salidas ni ajustes.

    Con 0x00C3 la fuente contesta una vez con su idioma y si tiene sonido; tampoco cambia nada.
    """
    trama = struct.pack("<HH3x", tipo, 9) + bytes([encender])
    crc = 0
    for x in trama:                  # CRC-8, polinomio 7
        crc ^= x
        for _ in range(8):
            crc = (crc << 1 ^ 7) & 255 if crc & 128 else crc << 1
    return trama + bytes([crc])


class Fuente(threading.Thread):
    def __init__(self, ip, carpeta=AQUI):
        super().__init__(daemon=True)
        self.f_ip = Path(carpeta) / "ip_fuente.txt"
        self.f_id = Path(carpeta) / "id_fuente.txt"
        self.ip = ip or self.ip_guardada()
        self.puerto_web = PUERTO_WEB
        self.conecto = False
        self.f_previo = Path(carpeta) / "ajuste_por_restaurar.txt"
        self.f_cortes = Path(carpeta) / "registro_cortes.csv"
        self.f_idioma = Path(carpeta) / "idioma.txt"    # auto, es o en
        self.idioma_elegido = self.leer_idioma()
        self.f_bandeja = Path(carpeta) / "bandeja.txt"  # lo que hace la X; sin archivo, preguntar
        self.bandeja = None           # uno de AL_CERRAR; None sin la app de Windows
        self.fin = threading.Event()
        self.cambio = threading.Condition()
        self.vistas, self.ultima_vista = 0, 0.0
        self.estado, self.detalle, self.ultima_nota = "espera", "", ""
        self.usb = None               # modulo wifi_usb; solo en la app de Windows
        self.medio, self.ip_por_usb = "", None    # wifi o usb, e IP que dio la fuente por USB
        self.falta_driver = False     # enchufada por USB, pero Windows no tiene su driver
        self.version, self.encendida = "", None
        self.oscuro = False           # tema de las ventanas pequenas
        self.celular = ""             # direccion para abrirlo desde el celular
        self.historia = deque(maxlen=HISTORIA)   # (hora, V1, I1, V2, I2, V3, I3, V4, I4)
        self.total, self.reloj = 0, 0.0          # mediciones recibidas y hora de la ultima
        self.totales = [self.vacio() for _ in range(4)]
        self.limpios = [0.0] * 4      # hora desde la que se dibuja cada canal
        self.cortes = deque(maxlen=50)
        self.corte = None
        self.buf, self.descartar = b"", True
        self.modo, self.visto_modo = None, 0.0
        self.pantalla = None          # la que esta al frente en la fuente: dc, bateria o usb
        self.protocolos = {}          # canal: (nombre, cuando se vio)
        self.cargas = {}              # canal: (mAh que cuenta la fuente, cuando se vio)
        self.equipo = {}              # modelo e identificador, para la ventana de ajustes
        self.ordenes = queue.Queue()  # (ajuste, valor, aviso de que la fuente lo recibio)
        self.enviados = {}            # ultimo valor enviado de cada ajuste
        self.lectura = None           # (inicio, fin) de la lectura del estado en curso
        self.leer = threading.Event() # pidieron leer el estado desde el panel

    # --- idioma -------------------------------------------------------------
    def leer_idioma(self):
        try:
            v = self.f_idioma.read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            v = ""
        return v if v in IDIOMAS_APP else "auto"

    def idioma(self):
        return idioma_del_sistema() if self.idioma_elegido == "auto" else self.idioma_elegido

    def elegir_idioma(self, v):
        self.idioma_elegido = v
        try:
            self.f_idioma.write_text(v, encoding="utf-8")
        except OSError as e:
            print("No pude guardar el idioma:", e)

    # --- lo que hace la X de la ventana principal -----------------------------
    def leer_bandeja(self):
        try:
            v = self.f_bandeja.read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            v = ""
        self.bandeja = v if v in AL_CERRAR else "preguntar"    # "si" y "no" eran de la 1.0

    def elegir_bandeja(self, v):
        self.bandeja = v
        try:
            self.f_bandeja.write_text(v, encoding="utf-8")
        except OSError as e:
            print("No pude guardar lo que hace la X:", e)

    # --- quien esta mirando -------------------------------------------------
    def entrar(self):
        with self.cambio:
            self.vistas += 1

    def salir(self):
        with self.cambio:
            self.vistas -= 1
            self.ultima_vista = time.monotonic()

    def activa(self):
        return not self.fin.is_set() and (
            self.vistas > 0 or time.monotonic() - self.ultima_vista < GRACIA
            and self.ultima_vista > 0)

    # --- encontrar la fuente ------------------------------------------------
    def ip_guardada(self):
        try:
            ip = ipaddress.IPv4Address(self.f_ip.read_text(encoding="utf-8-sig").strip())
            return str(ip) if ip.is_private else IP_INICIAL
        except (OSError, ValueError):
            return IP_INICIAL

    def recordar(self, datos):
        """Guarda donde esta y cual es, para reconocerla si cambia de IP."""
        for archivo, valor in ((self.f_ip, self.ip),
                               (self.f_id, datos.get(2, b"").decode("latin-1"))):
            try:
                if valor and (not archivo.exists() or archivo.read_text("utf-8-sig") != valor):
                    archivo.write_text(valor, encoding="utf-8")
            except OSError as e:
                print(f"No pude guardar {archivo.name}: {e}")

    @staticmethod
    def identificar(ip):
        """Id del equipo si en esa IP hay una P3208; None si no. Solo lee."""
        try:
            with socket.create_connection((ip, p.PUERTO), timeout=0.8) as s:
                s.settimeout(1.5)
                buf, limite = b"", time.monotonic() + 4
                s.sendall(p.trama(p.SALUDO))
                while time.monotonic() < limite:
                    parte = s.recv(4096)
                    if not parte:
                        return None
                    tramas, buf = p.separar(buf + parte)
                    for tipo, datos in tramas:
                        if tipo == 0xFF00:
                            s.sendall(p.trama(p.LEER_DATOS))
                        elif tipo == 0xFF10:
                            d = dict(p.campos(datos))
                            return d.get(2, b"").decode("latin-1") if es_p3208(d) else None
        except OSError:
            pass
        return None

    def buscar(self):
        """Recorre la red local (las 254 direcciones de esta PC) buscando la fuente."""
        self.poner("buscando", "")
        try:
            red = ipaddress.ip_network(ip_local(self.ip) + "/24", strict=False)
        except OSError:
            return False
        ips = [str(h) for h in red.hosts()]
        with ThreadPoolExecutor(64) as grupo:
            halladas = {ip: i for ip, i in zip(ips, grupo.map(self.identificar, ips))
                        if i is not None}
        try:
            conocida = self.f_id.read_text("utf-8-sig")
        except OSError:
            conocida = ""
        elegidas = [ip for ip, i in halladas.items() if i == conocida] or list(halladas)
        if len(elegidas) != 1:
            if elegidas:
                print("Hay varias P3208 en la red:", ", ".join(elegidas))
            return False
        if elegidas[0] != self.ip:
            print(f"La fuente cambio de {self.ip} a {elegidas[0]}")
            self.ip = elegidas[0]
        return True

    # --- conversacion con la fuente -----------------------------------------
    def recibir(self, s, espera):
        """Lee lo que llegue en `espera` s. Guarda mediciones y devuelve las demas tramas."""
        s.settimeout(espera)
        try:
            parte = s.recv(8192)
        except socket.timeout:
            return []
        if not parte:
            raise Corte("la fuente cerró la conexión")
        tramas, self.buf = p.separar(self.buf + parte)
        otras, nuevas = [], []
        for tipo, datos in tramas:
            if tipo != p.TELEMETRIA:
                otras.append((tipo, datos))
                continue
            if self.descartar:        # la primera trama trae restos de la vez anterior
                self.descartar = False
                continue
            for t, canales in p.muestras(datos):
                if len(canales) == 4:
                    self.encendida = t
                    nuevas.append([x for _, v, i in canales for x in (v, i)])
        if nuevas:
            self.ultimo_dato = time.monotonic()
            self.anotar(nuevas)
        return otras

    @staticmethod
    def vacio():
        """V min y max, A min y max, mAh, mWh y segundos medidos de un canal."""
        return [None, None, None, None, 0.0, 0.0, 0.0]

    def reiniciar(self, canal):
        with self.cambio:
            self.totales[canal] = self.vacio()

    def limpiar(self, canal):
        """Empieza de nuevo la grafica de un canal, en todas las ventanas."""
        with self.cambio:
            self.limpios[canal] = round(time.time(), 3)

    def sumar(self, m, paso):
        for c, a in enumerate(self.totales):
            v, i = m[2 * c], m[2 * c + 1]
            if a[0] is None:
                a[:4] = v, v, i, i
            else:
                a[:4] = min(a[0], v), max(a[1], v), min(a[2], i), max(a[3], i)
            a[4] += i * paso / 3.6
            a[5] += v * i * paso / 3.6
            a[6] += paso

    def anotar(self, nuevas):
        """Guarda cada medicion con su hora.

        Llegan en grupos y sin hora propia: se reparten al ritmo de la fuente y se corrige
        poco a poco con el reloj de la PC, para no deformar los picos cortos.
        """
        ahora, n = time.time(), len(nuevas)
        previsto = self.reloj + n / RITMO
        if abs(ahora - previsto) > 0.5:          # primera vez, o hubo una pausa
            self.reloj, final = ahora - n / RITMO, ahora
        else:
            final = previsto + 0.1 * (ahora - previsto)
        paso = (final - self.reloj) / n
        with self.cambio:
            for k, m in enumerate(nuevas, 1):
                self.historia.append((round(self.reloj + k * paso, 3), *m))
                self.sumar(m, paso)
            self.reloj = final
            self.total += n

    def leer_estado(self, datos):
        """CC o CV de la Salida DC y protocolo de los puertos USB, segun la fuente."""
        try:
            e = json.loads(datos.decode("latin-1"))
            ahora = time.monotonic()
            self.modo, self.visto_modo = {"0": "CV", "1": "CC"}.get(e["dcMode"]), ahora
            self.pantalla = PANTALLAS.get(e["pageIndex"])
            # La fuente llama A y C a los canales 1 y 2; van con las mismas mediciones.
            for canal, clave in enumerate(("KCUSB-A", "KCUSB-C")):
                texto = e[clave].split(",")[3].strip()
                if self.pantalla != "usb":
                    self.protocolos.pop(canal, None)
                    self.cargas.pop(canal, None)
                elif m := re.fullmatch(r"(\d+)mAh", texto):   # alterna el protocolo con los mAh
                    self.cargas[canal] = m[1] + " mAh", ahora
                elif texto:
                    self.protocolos[canal] = texto, ahora
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            pass

    def leer_zona(self, config):
        """Zona horaria que tiene la fuente. Del resto de la configuracion no se guarda nada."""
        zona = config.get(ZONA, b"")[1:].decode("latin-1")
        if zona:
            self.enviados["zona"] = zona.replace("/", "-")

    def leer_avisos(self, datos):
        """Idioma y sonido que tiene puestos la fuente."""
        try:
            e = json.loads(datos[datos.index(b"{"):datos.rindex(b"}") + 1])
            self.enviados["sonido"] = "si" if e["volOpenSta"] else "no"
            self.equipo["idioma"] = IDIOMAS[e["lan"]]
        except (ValueError, KeyError, IndexError, TypeError):
            pass

    def etiquetas(self):
        """Lo que se muestra junto al nombre de cada canal; None si no se sabe."""
        ahora, e, mah = time.monotonic(), [None] * 4, [None] * 4
        if self.estado == "conectada":
            for canal, (nombre, visto) in list(self.protocolos.items()):
                if ahora - visto < VIGENCIA:
                    e[canal] = nombre.replace(" HIGH VOLTAGE", " HV")
            for canal, (carga, visto) in list(self.cargas.items()):
                if ahora - visto < VIGENCIA:
                    mah[canal] = carga
            if ahora - self.visto_modo < VIGENCIA:
                e[3] = self.modo
        return {"etiquetas": e, "cargas": mah, "leyendo": self.lectura is not None or self.leer.is_set()}

    def pedir_lectura(self):
        """Lee CC/CV, protocolo y mAh una vez. Puede pausar las mediciones unos segundos."""
        if self.estado == "conectada" and not self.lectura:
            self.leer.set()

    def leyendo(self, enviar):
        """Avanza la lectura pedida: la empieza y la termina en cuanto lo tiene todo. True si sigue."""
        ahora = time.monotonic()
        if self.leer.is_set() and not self.lectura:
            self.lectura = ahora, ahora + LECTURA
            self.leer.clear()
            enviar(pedir_estado(True))
        if self.lectura:
            inicio, fin = self.lectura
            nuevos = [{c for c, (_, visto) in d.items() if visto >= inicio} for d in (self.protocolos, self.cargas)]
            if ahora > fin or self.visto_modo >= inicio and (self.pantalla != "usb" or nuevos[0] & nuevos[1]):
                self.lectura = None
                enviar(pedir_estado(False))
        return self.lectura is not None

    def leer_al_conectar(self, s):
        """Estado, idioma y sonido, una vez y antes de activar las mediciones."""
        for tipo, respuesta, guardar in ((0x00C2, ESTADO, self.leer_estado), (0x00C3, AVISOS, self.leer_avisos)):
            s.sendall(pedir_estado(True, tipo))
            limite, visto = time.monotonic() + 1, False
            while not visto and time.monotonic() < limite:
                for t, datos in self.recibir(s, 0.2):
                    if t == respuesta:
                        visto = True
                        guardar(datos)
            if tipo == 0x00C2:
                s.sendall(pedir_estado(False))

    def ajustar(self, nombre, valor):
        """Envia un ajuste de AJUSTES. True si la fuente contesto que lo recibio."""
        if self.estado != "conectada" or (self.medio == "usb" and nombre != "zona"):
            return False
        recibido = threading.Event()
        self.ordenes.put((nombre, valor, recibido, time.monotonic()))
        return recibido.wait(4)

    def enviar_ajuste(self, s):
        try:
            nombre, valor, recibido, cuando = self.ordenes.get_nowait()
        except queue.Empty:
            return None
        if time.monotonic() - cuando > 3:        # vieja: ya se aviso que no se pudo
            return None
        datos = AJUSTES[nombre][valor]
        s.sendall(struct.pack("<HH3x", 0x6612, 7 + len(datos)) + datos)
        return nombre, valor, recibido, time.monotonic()

    def pedir(self, s, tipo, respuesta):
        s.sendall(p.trama(tipo))
        limite = time.monotonic() + 5
        while time.monotonic() < limite:
            for t, datos in self.recibir(s, 0.5):
                if t == respuesta:
                    return dict(p.campos(datos))
        raise Corte(f"la fuente no contestó a 0x{tipo:04X}")

    def conectar(self):
        s = socket.create_connection((self.ip, p.PUERTO), timeout=2 if self.puerto_usb() else 3)
        s.settimeout(5)
        self.buf, self.descartar = b"", True
        try:
            self.pedir(s, p.SALUDO, 0xFF00)
            return s
        except BaseException:
            s.close()
            raise

    def restaurar(self, s):
        """Devuelve 0x58 a "1" y lo comprueba. El archivo solo se borra si quedo bien."""
        if not self.f_previo.exists():
            return
        s.sendall(p.trama_mediciones(False))
        time.sleep(0.5)
        ajuste = self.pedir(s, p.LEER_CONFIG, CONFIG).get(p.CLAVE_TELEMETRIA)
        if ajuste != b"1":
            raise Corte("el ajuste de mediciones no volvió a su valor")
        self.f_previo.unlink()
        print("Envio de mediciones apagado, como estaba antes.")

    def puerto_usb(self):
        """Puerto de la fuente si esta conectada por USB; None si no, o si hay varios parecidos."""
        hay = self.usb.puertos() if self.usb else []
        return hay[0] if len(hay) == 1 else None

    def sesion_usb(self, puerto):
        """Lo mismo que sesion() pero por el cable. Se usa solo si no se llega por WiFi."""
        if not self.usb.PUERTO.acquire(timeout=1):
            return
        try:
            with self.usb.Usb(puerto) as u:
                u.comprobar()
                ip = u.ip()
                if ip and ip not in (self.ip, self.ip_por_usb):
                    self.ip = self.ip_por_usb = ip     # si esta en el WiFi: probar ahi primero
                    return
                self.version, self.medio = u.version, "usb"
                self.equipo = {"modelo": "P3208"}
                self.ordenes = queue.Queue()
                self.leer_zona({ZONA: u.zona()})
                u.medir(True)
                try:
                    self.medir_usb(u)
                finally:
                    u.medir(False)
                    time.sleep(0.1)
        except self.usb.Falla as e:
            raise Corte(str(e)) from None
        except OSError:
            raise Corte("se cortó la conexión USB") from None
        finally:
            self.usb.PUERTO.release()

    def ajustar_usb(self, u):
        """Cambia la zona horaria. Para las mediciones un momento, para leer bien la respuesta."""
        nombre, valor, recibido, cuando = self.ordenes.get_nowait()
        if nombre != "zona" or time.monotonic() - cuando > 3:
            return
        u.medir(False)
        time.sleep(0.1)
        try:
            leida = u.zona(AJUSTES[nombre][valor][2:])
            self.leer_zona({ZONA: leida})
            if leida == AJUSTES[nombre][valor][2:]:
                recibido.set()
        finally:
            u.medir(True)

    def medir_usb(self, u):
        antes, llegaron = self.total, False
        self.ultimo_dato = envio = time.monotonic()
        self.lectura, avisos, quedo = None, True, False
        self.leer.set()               # una lectura al conectar
        while self.activa() and not self.usb.CEDER.is_set():
            if not self.ordenes.empty():
                self.ajustar_usb(u)
                self.ultimo_dato = time.monotonic()
            texto, mensajes = u.recibir()
            ahora = time.monotonic()
            nuevas = []
            for t, canales in p.muestras(texto):
                self.encendida = t
                nuevas.append([x for _, v, i in canales for x in (v, i)])
            if nuevas:
                self.ultimo_dato = ahora
                self.anotar(nuevas)
            for tipo, datos in mensajes:
                if tipo == ESTADO:
                    self.leer_estado(datos)
                    quedo = not self.lectura
                elif tipo == AVISOS:
                    self.leer_avisos(datos)
            if ahora - envio > 0.2:            # las ordenes seguidas se juntarian
                pendientes = []
                if self.leyendo(pendientes.append):
                    self.ultimo_dato = max(self.ultimo_dato, ahora - CALLADA)
                elif not pendientes and avisos:
                    pendientes, avisos = [pedir_estado(True, 0x00C3)], False
                elif not pendientes and quedo and ahora - envio > 1:
                    pendientes, quedo = [pedir_estado(False)], False
                if pendientes:
                    envio = ahora
                    u.preguntar(pendientes[0])
            if not llegaron and self.total > antes:
                llegaron = self.hubo_conexion = True
                self.cerrar_corte(True)
                self.poner("conectada", "")
            if ahora - self.ultimo_dato > SIN_DATOS:
                raise Corte("dejaron de llegar mediciones por USB")
        u.preguntar(pedir_estado(False))
        time.sleep(0.1)

    def sesion(self):
        self.poner("conectando", "")
        with self.conectar() as s:
            datos = self.pedir(s, p.LEER_DATOS, 0xFF10)
            if not es_p3208(datos):
                raise Corte(f"el equipo en {self.ip} no es la P3208")
            self.conecto, self.medio = True, "wifi"
            self.recordar(datos)
            self.celular = f"http://{ip_local(self.ip)}:{self.puerto_web}" if self.celular else ""
            self.version = datos.get(3, b"").decode("latin-1")
            self.equipo = {"modelo": datos[1].decode("latin-1"),
                           "id": datos.get(2, b"").decode("latin-1")}
            config = self.pedir(s, p.LEER_CONFIG, CONFIG)
            self.leer_zona(config)
            ajuste = config.get(p.CLAVE_TELEMETRIA)
            self.lectura = None
            self.leer.clear()
            if ajuste != b"2":
                if not self.hubo_conexion:
                    self.leer_al_conectar(s)
                # Se anota antes de cambiarlo, por si el programa muere a mitad.
                self.f_previo.write_text("1", encoding="ascii")
                s.sendall(p.trama_mediciones(True))
            self.ultimo_dato = time.monotonic()
            llegaron, antes, activado = False, self.total, time.monotonic()
            orden, apagado = None, 0.0
            while self.activa():
                if llegaron and self.leyendo(s.sendall):
                    self.ultimo_dato = max(self.ultimo_dato, time.monotonic() - CALLADA)   # la pausa es esperada
                if orden and time.monotonic() - orden[3] > 3:
                    orden = None
                if llegaron and not orden:
                    orden = self.enviar_ajuste(s)
                for tipo, datos in self.recibir(s, 0.5):
                    if tipo == 0xFF12 and orden:
                        self.enviados[orden[0]] = orden[1]
                        if orden[0] == "zona":       # comprobar que la guardo
                            s.sendall(p.trama(p.LEER_CONFIG))
                        orden[2].set()
                        orden = None
                    if tipo == CONFIG:
                        self.leer_zona(dict(p.campos(datos)))
                    if tipo == AVISOS and not orden:
                        self.leer_avisos(datos)
                    if tipo == ESTADO:
                        self.leer_estado(datos)
                        if not self.lectura and time.monotonic() - apagado > 1:    # quedo encendido
                            apagado = time.monotonic()
                            s.sendall(pedir_estado(False))
                # Recien encendida, la fuente puede decir que ya las envia sin hacerlo, o perder
                # la orden porque aun arranca. Tambien se calla a mitad. Apagar y encender el envio la despierta.
                if not self.lectura and min(time.monotonic() - x for x in (activado, self.ultimo_dato)) > CALLADA:
                    if ajuste == b"2":
                        self.f_previo.write_text("1", encoding="ascii")
                    self.nota("sin mediciones: se vuelve a activar el envio")
                    s.sendall(p.trama_mediciones(False))
                    time.sleep(0.3)
                    s.sendall(p.trama_mediciones(True))
                    activado = time.monotonic()
                if not llegaron and self.total > antes:
                    llegaron = True
                    self.cerrar_corte(True)
                    self.poner("conectada", "")
                    self.hubo_conexion = True
                if time.monotonic() - self.ultimo_dato > SIN_DATOS:
                    raise Corte("dejaron de llegar mediciones")
            s.sendall(pedir_estado(False))
            self.restaurar(s)

    # --- cortes -------------------------------------------------------------
    def abrir_corte(self, motivo):
        if self.corte is None:
            self.corte = {"inicio": datetime.now(), "motivo": motivo}
            print(f"{self.corte['inicio']:%H:%M:%S} Corte: {motivo}")

    def cerrar_corte(self, recuperado):
        if self.corte is None:
            return
        c, self.corte = self.corte, None
        dura = (datetime.now() - c["inicio"]).total_seconds()
        fila = {"inicio": f"{c['inicio']:%Y-%m-%d %H:%M:%S}", "segundos": round(dura, 1),
                "motivo": c["motivo"], "recuperado": "sí" if recuperado else "no"}
        self.cortes.appendleft(fila)
        nuevo = not self.f_cortes.exists()
        try:
            with open(self.f_cortes, "a", newline="", encoding="utf-8-sig" if nuevo else "utf-8") as f:
                w = csv.DictWriter(f, fila)
                if nuevo:
                    w.writeheader()
                w.writerow(fila)
        except OSError as e:          # p. ej. abierto en Excel
            print("No pude escribir registro_cortes.csv:", e)

    def nota(self, texto):
        """Apunta en panel.log lo que cambia, sin direcciones ni identificadores."""
        texto = re.sub(r"\d+\.\d+\.\d+\.\d+", "(ip)", texto)
        if texto != self.ultima_nota:
            self.ultima_nota = texto
            print(f"{datetime.now():%H:%M:%S} {texto}")

    def poner(self, estado, detalle):
        if estado not in ("buscando", "conectando"):     # se repiten en cada intento
            self.nota(f"{estado} {detalle}".strip())
        with self.cambio:
            self.estado, self.detalle = estado, detalle

    # --- ciclo --------------------------------------------------------------
    def ciclo(self):
        fallos, self.hubo_conexion = 0, False
        while not self.fin.is_set():
            mirando = self.activa()
            if not mirando:
                self.cerrar_corte(False)
                self.hubo_conexion = False
                if not self.f_previo.exists():
                    fallos = 0
                    self.poner("espera", "")
                    self.fin.wait(0.2)
                    continue
            self.conecto = False
            try:
                if mirando:
                    if self.ip == IP_INICIAL and not self.buscar():
                        raise Corte("no encuentro la fuente en la red")
                    self.sesion()
                else:                 # quedo activado por un cierre brusco o un corte
                    with self.conectar() as s:
                        if not es_p3208(self.pedir(s, p.LEER_DATOS, 0xFF10)):
                            raise Corte(f"el equipo en {self.ip} no es la P3208")
                        self.conecto = True
                        self.restaurar(s)
                fallos = 0
            except (OSError, Corte) as e:
                motivo = str(e) if isinstance(e, Corte) else f"red: {e.strerror or e}"
                if self.estado == "conectada":
                    fallos = 0
                if self.hubo_conexion and mirando:
                    self.abrir_corte(motivo)
                self.falta_driver = bool(self.usb) and self.usb.falta_driver()
                if mirando and (puerto := self.puerto_usb()):
                    try:
                        self.sesion_usb(puerto)
                        fallos, self.hubo_conexion = 0, False    # la solto o se cerro: no es un corte
                        continue
                    except Corte as e:
                        motivo = str(e)
                        if self.estado == "conectada":
                            self.abrir_corte(motivo)
                # Segundo fallo seguido, luego uno de cada dos y al final uno de cada seis: quiza cambio de IP.
                if not self.conecto and fallos % (2 if fallos < 6 else 6) == 1 and self.buscar():
                    fallos = 0
                    continue
                self.poner("cortada" if self.hubo_conexion else "sin_conexion", motivo)
                espera = ESPERAS[min(fallos, len(ESPERAS) - 1)]
                fallos += 1
                limite = time.monotonic() + espera
                while time.monotonic() < limite and not self.fin.wait(0.1):
                    if not mirando and self.activa():
                        break

    def run(self):
        """El ciclo de siempre; un error imprevisto se anota y no deja la app sin buscar."""
        while not self.fin.is_set():
            try:
                self.ciclo()
            except Exception:
                traceback.print_exc()
                self.poner("sin_conexion", "")
                self.fin.wait(3)
        self.cerrar_corte(False)
        self.ultimo_intento()

    def ultimo_intento(self):
        """Al cerrar el programa: si el ajuste sigue cambiado, una prueba mas."""
        if self.f_previo.exists():
            try:
                with self.conectar() as s:
                    if es_p3208(self.pedir(s, p.LEER_DATOS, 0xFF10)):
                        self.restaurar(s)
            except (OSError, Corte) as e:
                print(f"ATENCION: el envio de mediciones quedo activado ({e}).\n"
                      "Se apagara solo la proxima vez que abras este programa.")

    def detener(self, espera=12):
        self.fin.set()
        if self.is_alive():
            self.join(espera)

    # --- lo que ve la pantalla ----------------------------------------------
    def latido(self):
        while True:
            time.sleep(TICK)
            with self.cambio:
                self.cambio.notify_all()

    def resumen(self):
        c = self.corte
        return {"hora": round(time.time(), 3), "estado": self.estado, "detalle": self.detalle, "version": self.version,
                "encendida": self.encendida, "celular": self.celular, "enviando": self.f_previo.exists(),
                "oscuro": self.oscuro, "idioma": self.idioma(),
                "idioma_elegido": self.idioma_elegido, "bandeja": self.bandeja, **self.etiquetas(),
                "equipo": {**self.equipo, "ip": self.ip if self.medio == "wifi" else ""},
                "ajustes": self.enviados, "medio": self.medio, "falta_driver": self.falta_driver,
                "pantalla": self.pantalla,
                "corte_desde": f"{c['inicio']:%H:%M:%S}" if c else None,
                "totales": [[x if x is None else round(x, 4) for x in a] for a in self.totales],
                "limpios": list(self.limpios), "cortes": list(self.cortes)}


class Web(http.server.BaseHTTPRequestHandler):
    fuente = None
    mostrar = None                    # trae la ventana al frente; solo en la app de Windows
    asistente = None                  # configura el WiFi por USB; solo en la app de Windows
    protocol_version = "HTTP/1.1"
    timeout = 10

    def permitido(self):
        """Solo la red local, y solo esta pagina (no otras webs abiertas en el navegador)."""
        if not ipaddress.ip_address(self.client_address[0]).is_private:
            return False
        host = self.headers.get("Host", "")
        nombre = host.rsplit(":", 1)[0]
        if nombre != "localhost":
            try:
                ipaddress.IPv4Address(nombre)
            except ValueError:
                return False
        if self.headers.get("Sec-Fetch-Site") == "cross-site" and self.path != "/":
            return False
        return self.headers.get("Origin", f"http://{host}") == f"http://{host}"

    def local(self):
        return ipaddress.ip_address(self.client_address[0]).is_loopback

    def do_GET(self):
        if not self.permitido():
            self.send_error(403)
        elif self.path == "/":
            datos = (AQUI / "panel.html").read_bytes()
            if self.local():          # el celular usa su propio idioma
                datos = datos.replace(b'data-idioma=""', b'data-idioma="%s"' % self.fuente.idioma().encode(), 1)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(datos)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(datos)
        elif self.path == "/datos":
            self.transmitir()
        elif self.path == "/wifi" and self.asistente and self.local():
            datos = json.dumps(self.asistente.resumen()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(datos)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(datos)
        else:
            self.send_error(404)

    def do_POST(self):
        """Reinicia los totales de un canal, cambia el tema o, solo desde esta PC, el idioma o un ajuste."""
        ajuste = self.path.split("/")[1:]
        canal = self.path.removeprefix("/reiniciar/")
        if not self.permitido():
            self.send_error(403)
        elif canal in ("1", "2", "3", "4"):
            self.fuente.reiniciar(int(canal) - 1)
            self.send_response(204)
            self.end_headers()
        elif self.path in ("/limpiar/1", "/limpiar/2", "/limpiar/3", "/limpiar/4"):
            self.fuente.limpiar(int(self.path[-1]) - 1)
            self.send_response(204)
            self.end_headers()
        elif self.path == "/leer":
            self.fuente.pedir_lectura()
            self.send_response(204)
            self.end_headers()
        elif self.path in ("/tema/oscuro", "/tema/claro"):
            self.fuente.oscuro = self.path.endswith("oscuro")
            self.send_response(204)
            self.end_headers()
        elif len(ajuste) == 2 and ajuste[0] == "idioma" and ajuste[1] in IDIOMAS_APP and self.local():
            self.fuente.elegir_idioma(ajuste[1])
            self.send_response(204)
            self.end_headers()
        elif len(ajuste) == 2 and ajuste[0] == "bandeja" and ajuste[1] in AL_CERRAR and self.fuente.bandeja is not None and self.local():
            self.fuente.elegir_bandeja(ajuste[1])
            self.send_response(204)
            self.end_headers()
        elif self.path == "/mostrar" and self.mostrar and self.local():
            self.mostrar()
            self.send_response(204)
            self.end_headers()
        elif len(ajuste) == 3 and ajuste[0] == "ajuste" and ajuste[2] in AJUSTES.get(ajuste[1], ()):
            if not self.local():
                self.send_error(403)
                return
            self.send_response(204 if self.fuente.ajustar(*ajuste[1:]) else 503)
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path.startswith("/wifi/") and self.asistente and self.local():
            self.send_response(self.configurar_wifi())
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            self.send_error(404)

    def configurar_wifi(self):
        """Lee, conecta o cambia WiFi y Bluetooth por USB. La clave no se guarda ni se anota."""
        radio = {f"/wifi/{r}/{v}": (r, v == "si") for r in ("wifi", "bluetooth") for v in ("si", "no")}
        if self.path == "/wifi/leer":
            orden = ("leyendo",)
        elif self.path in radio:
            orden = radio[self.path]
        elif self.path == "/wifi/conectar":
            try:
                d = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 2000)))
                orden = "conectando", str(d["red"]), None if d["clave"] is None else str(d["clave"])
            except (ValueError, KeyError, TypeError):
                return 400
        else:
            return 404
        return 204 if self.asistente.empezar(*orden) else 409

    def transmitir(self):
        f = self.fuente
        propia = self.local()
        # El identificador y los ajustes solo se mandan a esta PC.
        resumen = lambda: f.resumen() if propia else {**f.resumen(), "equipo": {}, "ajustes": {}}
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        f.entrar()
        try:
            with f.cambio:
                primero = {"nombres": NOMBRES, "zonas": ZONAS, "mediciones": list(f.historia), **resumen()}
                visto = f.total
            self.enviar(primero)
            while not f.fin.is_set():
                with f.cambio:
                    if not f.cambio.wait(2):
                        continue
                    n = len(f.historia)
                    msg = {"mediciones": list(islice(f.historia, max(0, n - f.total + visto), n)),
                           **resumen()}
                    visto = f.total
                self.enviar(msg)
        except OSError:
            pass                      # se cerro la pagina
        finally:
            f.salir()

    def enviar(self, obj):
        self.wfile.write(b"data: " + json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode() + b"\n\n")
        self.wfile.flush()

    def log_message(self, *_):
        pass


class Servidor(http.server.ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, reutilizar la direccion permitiria abrir dos paneles a la vez.
    allow_reuse_address = os.name != "nt"


def ip_local(destino):
    """IP de esta PC en la red de la fuente (evita los adaptadores de VMware)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((destino, 9))
        return s.getsockname()[0]


def al_cerrar_ventana(fuente):
    """Windows mata el programa al cerrar la ventana: restaurar antes de que lo haga."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
    def aviso(evento):
        if evento in (2, 5, 6):       # cerrar ventana, cerrar sesion, apagar
            fuente.detener(4)
            return True
        return False

    ctypes.windll.kernel32.SetConsoleCtrlHandler(aviso, True)
    return aviso                      # hay que conservar la referencia


def main():
    a = argparse.ArgumentParser(description="Panel para la AiXun P3208")
    a.add_argument("ip", nargs="?")
    a.add_argument("--solo-pc", action="store_true", help="no abrirlo al celular")
    args = a.parse_args()
    if args.ip:
        try:
            if not ipaddress.IPv4Address(args.ip).is_private:
                sys.exit("Usa la IP local de la fuente, no una direccion de internet.")
        except ValueError:
            sys.exit("Esa IP no es valida.")

    propia = f"http://localhost:{PUERTO_WEB}"
    fuente = Fuente(args.ip)
    Web.fuente = fuente
    try:
        web = Servidor(("127.0.0.1" if args.solo_pc else "0.0.0.0", PUERTO_WEB), Web)
    except OSError:
        webbrowser.open(propia)
        sys.exit(f"El panel ya parece estar abierto en {propia}")
    referencia = al_cerrar_ventana(fuente)  # noqa: F841
    threading.Thread(target=fuente.latido, daemon=True).start()
    fuente.start()
    print(f"Panel en esta PC:  {propia}")
    if not args.solo_pc:
        try:
            fuente.celular = f"http://{ip_local(fuente.ip)}:{PUERTO_WEB}"
            print(f"En el celular:     {fuente.celular}  (misma red WiFi)")
        except OSError:
            print("En el celular:     no hay red ahora mismo")
    print("Para cerrar: Ctrl+C o cierra esta ventana.\n")
    webbrowser.open(propia)
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        print("\nCerrando...")
    finally:
        fuente.detener()


if __name__ == "__main__":
    main()
