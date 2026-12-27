#!/usr/bin/env python3
# VoltDeck. Copyright (C) 2026 Mario Torres (sOulraziel). GPL-3.0, ver LICENSE y EXCEPCION.txt
"""VoltDeck, la app de Windows: el mismo panel en su propia ventana.

Al pulsar un canal se abre una ventana pequena solo con sus datos.

Guarda la ultima IP de la fuente y el registro de cortes en
%LOCALAPPDATA%\\VoltDeck. Si la IP cambia, la busca sola en la red.
"""
import argparse
import ctypes
import ctypes.wintypes as w
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

import webview

import panel_p3208 as panel
import wifi_usb

TITULO = "VoltDeck"
NOMBRE_ANTERIOR = "Panel P3208"
PAGINAS = {"marca": "https://www.aixuntech.com/download/",
           "driver": "https://ftdichip.com/drivers/vcp-drivers/"}


TITULOS = {"Tipo C": "Type C", "Tipo A": "Type A", "Batería": "Battery", "Salida DC": "DC output",
           "Ajustes": "Settings", "WiFi y Bluetooth": "WiFi and Bluetooth"}


def titulo(texto):
    """Nombre de una ventana en el idioma de la app."""
    fuente = panel.Web.fuente
    ingles = (fuente.idioma() if fuente else panel.idioma_del_sistema()) == "en"
    return TITULOS.get(texto, texto) if ingles else texto


def aviso(texto):
    print(texto)
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, texto, TITULO, 0x30)


class Marco:
    """Lo que hace el marco de Windows, para los botones de la pagina."""
    def __init__(self, puerto):
        self._puerto = puerto
        self._ventana = self._previa = None
        self._minis, self._turno = {}, threading.Lock()

    def _medidas(self):
        """(identificador, rectangulo de la ventana, area util de su monitor), en pixeles."""
        u = ctypes.windll.user32
        u.MonitorFromWindow.restype = ctypes.c_void_p
        h = w.HWND(self._ventana.native.Handle.ToInt64())
        info = (w.DWORD * 10)(40)     # MONITORINFO: tamano, monitor, area util, opciones
        r = w.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        u.GetMonitorInfoW(ctypes.c_void_p(u.MonitorFromWindow(h, 2)), ctypes.byref(info))
        area = w.RECT.from_buffer(info, 20)
        return h, *((q.left, q.top, q.right - q.left, q.bottom - q.top) for q in (r, area))

    @staticmethod
    def _poner(h, x, y, ancho, alto):
        ctypes.windll.user32.SetWindowPos(h, None, x, y, ancho, alto, 0x14)

    def _redondear(self):             # Windows 11; en Windows 10 no hace nada
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            self._medidas()[0], 33, ctypes.byref(ctypes.c_int(2)), 4)

    def _al_abrir(self):
        self._redondear()
        h, (_, _, ancho, alto), (ax, ay, aan, aal) = self._medidas()
        ancho, alto = min(ancho, aan * 95 // 100), min(alto, aal * 95 // 100)
        self._poner(h, ax + (aan - ancho) // 2, ay + (aal - alto) // 2, ancho, alto)

    def minimizar(self):
        self._ventana.minimize()

    def maximizar(self):
        """Llena la pantalla sin tapar la barra de tareas; si ya la llena, la devuelve."""
        h, actual, area = self._medidas()
        if actual == area and self._previa:
            self._poner(h, *self._previa)
        else:
            self._previa = actual
            self._poner(h, *area)

    def medir(self, ancho, alto):
        self._ventana.resize(int(ancho), int(alto))

    def cerrar(self):
        self._ventana.destroy()

    # --- ventanas pequenas, una por canal -----------------------------------
    def abrir(self, canal, sin_w=False):
        """Abre la ventana del canal (0 a 3) arriba a la derecha, o trae la que ya hay."""
        canal = int(canal)
        with self._turno:
            if canal in self._minis:
                self._minis[canal].restore()
                self._minis[canal].show()
                return
            _, _, (ax, ay, aan, _) = self._medidas()
            escala = self._ventana.native._scale
            mini = Marco(self._puerto)
            # 127.0.0.1 y no localhost: el navegador limita las conexiones por nombre.
            v = mini._ventana = webview.create_window(
                titulo(panel.NOMBRES[canal]), f"http://127.0.0.1:{self._puerto}/#mini-{canal + 1}" + "-va" * bool(sin_w),
                js_api=mini, width=320, height=84, min_size=(90, 26), frameless=True,
                easy_drag=False, on_top=True, x=int((ax + aan) / escala) - 340,
                y=int(ay / escala) + 20 + 94 * len(self._minis.keys() - {"ajustes", "wifi"}))
            self._minis[canal] = v
            v.events.closed += lambda: self._minis.pop(canal, None)
        if v.events.shown.wait(10):
            mini.medir(320, 84)       # Windows la crea sin contar el marco, que no tiene
            mini._redondear()

    def ajustes(self):
        self._sobre("ajustes", "Ajustes", 800, 530)

    def descargas(self, cual):
        webbrowser.open(PAGINAS[cual])   # en el navegador de siempre, no dentro de la app

    def wifi(self):
        self._sobre("wifi", "WiFi y Bluetooth", 440, 680)

    def _sobre(self, cual, nombre, ancho_v, alto_v):
        """Abre una ventana sobre esta, o trae la que ya hay."""
        with self._turno:
            if cual in self._minis:
                self._minis[cual].restore()
                self._minis[cual].show()
                return
            _, (x, y, ancho, alto), _ = self._medidas()
            escala = self._ventana.native._scale
            otra = Marco(self._puerto)
            otra._minis, otra._turno = self._minis, self._turno   # se cierran con el panel
            v = otra._ventana = webview.create_window(
                titulo(nombre), f"http://127.0.0.1:{self._puerto}/#{cual}", js_api=otra,
                width=ancho_v, height=alto_v, min_size=(380, 420), frameless=True, easy_drag=False,
                x=int((x + ancho / 2) / escala) - ancho_v // 2,
                y=int((y + alto / 2) / escala) - alto_v // 2)
            self._minis[cual] = v
            v.events.closed += lambda: self._minis.pop(cual, None)
        if v.events.shown.wait(10):
            otra.medir(ancho_v, alto_v)
            otra._redondear()

    def fijar(self, siempre_visible):
        # Directo a Windows: el on_top de pywebview bloquea la app desde este hilo.
        ctypes.windll.user32.SetWindowPos(
            self._medidas()[0], w.HWND(-1 if siempre_visible else -2), 0, 0, 0, 0, 0x13)

    def _cerrar_minis(self):
        for v in list(self._minis.values()):
            v.destroy()


def probar(ventana, segundos):
    """Prueba automatica: anota lo que muestra la ventana y la cierra."""
    time.sleep(segundos)
    print("PRUEBA:", ventana.evaluate_js("document.body.innerText"))
    ventana.destroy()


def carpeta_de_datos():
    """La carpeta de la app. Si solo existe la del nombre anterior, le cambia el nombre."""
    base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    nueva, anterior = base / TITULO, base / NOMBRE_ANTERIOR
    if anterior.is_dir() and not nueva.exists():
        try:
            anterior.rename(nueva)
        except OSError:               # en uso: por esta vez se sigue en la anterior
            return anterior
    return nueva


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--ip")
    a.add_argument("--puerto", type=int, default=panel.PUERTO_WEB)
    a.add_argument("--carpeta", type=Path)
    a.add_argument("--probar", type=int, metavar="SEGUNDOS")
    args = a.parse_args()
    args.carpeta = args.carpeta or carpeta_de_datos()
    args.carpeta.mkdir(parents=True, exist_ok=True)

    fuente = None
    try:
        web = panel.Servidor(("0.0.0.0", args.puerto), panel.Web)
    except OSError:
        web = None                    # ya hay un panel abierto: solo mostrarlo
    if web:
        # La app no tiene consola: los mensajes van a un archivo.
        sys.stdout = sys.stderr = open(args.carpeta / "panel.log", "w",
                                       encoding="utf-8", buffering=1)
        fuente = panel.Web.fuente = panel.Fuente(args.ip, args.carpeta)
        fuente.puerto_web, fuente.usb = args.puerto, wifi_usb
        panel.Web.asistente = wifi_usb.Asistente(lambda ip: setattr(fuente, "ip", ip))
        try:
            fuente.celular = f"http://{panel.ip_local(fuente.ip)}:{args.puerto}"
        except OSError:
            pass
        threading.Thread(target=fuente.latido, daemon=True).start()
        threading.Thread(target=web.serve_forever, daemon=True).start()
        fuente.start()

    marco = Marco(args.puerto)
    ventana = marco._ventana = webview.create_window(
        TITULO, f"http://localhost:{args.puerto}/", js_api=marco, width=1200, height=760,
        min_size=(720, 460), frameless=True, easy_drag=False)
    if os.name == "nt":
        ventana.events.shown += marco._al_abrir
    ventana.events.closed += marco._cerrar_minis
    try:
        webview.start(probar if args.probar else None,
                      (ventana, args.probar) if args.probar else None,
                      gui="edgechromium" if os.name == "nt" else None,
                      private_mode=False,       # recuerda si se quito W de la grafica
                      storage_path=str(args.carpeta / "ventana"))
    except Exception as e:
        aviso(("No se pudo abrir la ventana. Puede faltar Microsoft Edge WebView2 Runtime."
               if panel.idioma_del_sistema() == "es" else
               "The window could not be opened. Microsoft Edge WebView2 Runtime may be missing.") + f"\n\n{e}")
    finally:
        if fuente:
            fuente.detener()          # deja el ajuste de la fuente como estaba


if __name__ == "__main__":
    main()
