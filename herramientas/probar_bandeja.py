# VoltDeck. Copyright (C) 2026 Mario Torres (sOulraziel). GPL-3.0, ver LICENSE y EXCEPCION.txt
"""Prueba en Windows que la ventana principal se queda junto al reloj. No necesita la fuente.

Uso:  python herramientas/probar_bandeja.py
"""
import ctypes
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "panel")]
import webview  # noqa: E402

import app_p3208 as app  # noqa: E402
import panel_p3208 as panel  # noqa: E402

PUERTO = 8799
carpeta = tempfile.mkdtemp()
fallas = []


def revisar(nombre, bien):
    print("bien " if bien else "FALLA", nombre, file=sys.__stdout__, flush=True)
    if not bien:
        fallas.append(nombre)


def esperar(condicion, segundos=10):
    fin = time.time() + segundos
    while time.time() < fin:
        try:
            if condicion():
                return True
        except Exception:             # la ventana aun no esta lista
            pass
        time.sleep(.2)
    return False


def guion(marco):
    v, fuente = marco._ventana, panel.Web.fuente
    visible = lambda ventana=v: bool(ctypes.windll.user32.IsWindowVisible(ventana.native.Handle.ToInt64()))
    pregunta = lambda: v.evaluate_js("!document.querySelector('#enbandeja').hidden")
    clic = lambda q: v.evaluate_js(f"document.querySelector('{q}').click()")
    revisar("abre", esperar(lambda: visible() and v.evaluate_js("!!api")))
    clic("#cerrar")
    revisar("la primera vez pregunta al cerrar", esperar(pregunta) and visible())
    v.evaluate_js("document.querySelector('#enbandeja').hidden=true")
    clic("#minimizar")
    revisar("la primera vez pregunta al minimizar", esperar(pregunta) and visible())
    v.evaluate_js("document.querySelector('#enbandeja').hidden=true")
    marco.abrir(3)
    mini = marco._minis[3]
    clic("#cerrar")
    esperar(pregunta)
    clic("#sibandeja")
    revisar("queda junto al reloj", esperar(lambda: not visible() and marco._icono.Visible))
    revisar("la ventana pequena sigue", visible(mini))
    revisar("se guarda la eleccion", (Path(carpeta) / "bandeja.txt").read_text() == "si")
    mini.destroy()
    time.sleep(6)
    revisar("sigue atendiendo a la fuente", fuente.vistas > 0)
    opciones = {o.Name: o for o in marco._icono.ContextMenuStrip.Items}
    revisar("menu", list(opciones) == ["Abrir", "Propiedades", "Salir"])
    marco._en_ventana(opciones["Propiedades"].PerformClick)
    revisar("Propiedades abre los ajustes", esperar(lambda: visible(marco._minis["ajustes"])) and not visible())
    ajustes = marco._minis["ajustes"]
    alto = lambda: ajustes.evaluate_js("(m=>m.scrollHeight<=m.clientHeight)(document.querySelector('main'))")
    revisar("los ajustes caben sin barra", esperar(alto, 6))
    ajustes.destroy()
    marco._en_ventana(opciones["Abrir"].PerformClick)
    revisar("Abrir la trae", esperar(lambda: visible() and not marco._icono.Visible))
    clic("#minimizar")
    revisar("minimizar tambien la guarda", esperar(lambda: not visible()))
    revisar("abrirla otra vez trae la misma", app.ya_abierta(PUERTO) and esperar(visible))
    marco._en_ventana(v.native.Close)      # como la barra de tareas o Alt+F4
    revisar("cerrar desde Windows la guarda", esperar(lambda: not visible()))
    marco._en_ventana(opciones["Salir"].PerformClick)


def main():
    threading.Timer(150, lambda: (print("FALLA no termino", flush=True), os._exit(1))).start()
    original = webview.start
    marcos = []
    crear = app.Principal
    app.Principal = lambda *a: marcos.append(crear(*a)) or marcos[-1]

    def iniciar(*_, **k):
        def seguro():
            try:
                guion(marcos[0])
            except Exception as e:
                revisar(f"sin errores ({type(e).__name__}: {e})", False)
                marcos[0]._salir()
        original(seguro, **k)
    webview.start = iniciar
    sys.argv = ["app", "--puerto", str(PUERTO), "--carpeta", carpeta]
    app.main()
    revisar("Salir cierra todo", marcos[0]._icono is None and not marcos[0]._minis)
    if fallas:
        print(Path(carpeta, "panel.log").read_text(encoding="utf-8"), file=sys.__stdout__)
    sys.__stdout__.flush()
    os._exit(bool(fallas))


main()
