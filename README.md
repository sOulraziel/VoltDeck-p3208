# VoltDeck

Tu fuente de laboratorio, en la PC y el celular. Muestra en vivo voltaje, corriente y potencia, sin el programa de la marca.

Compatible con: AiXun P3208.

[English](README.en.md)

![Panel de VoltDeck](capturas/panel-claro.png)

> Proyecto no oficial, sin relación con AiXun. Solo se ha probado con **una P3208 con firmware 2.20**. Las capturas usan una fuente simulada.

## Qué hace

- Muestra las cuatro salidas en vivo (unas 96 mediciones por segundo), con gráfica, zoom, máximos, mínimos, mAh y mWh.
- Indica CC o CV y el protocolo de carga cuando la fuente los informa.
- Abre cada salida en una ventana pequeña, siempre visible, para ponerla junto a un esquemático.
- Funciona por WiFi o por USB. Si la fuente cambia de dirección, la busca sola en la red.
- Se abre en el celular escaneando un QR.
- Cambia el sonido, el reposo y la zona horaria de la fuente, y prende o apaga su WiFi y su Bluetooth por USB.

**No cambia las salidas:** no envía voltaje, corriente ni encendido o apagado.

## Qué necesitas

- Windows 10 u 11, con [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Windows 11 ya lo trae.
- Una P3208 con firmware 2.20. Se actualiza con el [programa de la marca](https://www.aixuntech.com/download/).
- Por WiFi: la fuente y la PC en la misma red.
- Por USB: el [driver VCP de FTDI](https://ftdichip.com/drivers/vcp-drivers/). Windows suele instalarlo solo.

Cierra el programa AiXun antes de usar VoltDeck.

## Descargar

Baja `VoltDeck-Windows.zip` desde [Releases](../../releases), descomprime la carpeta completa y abre `VoltDeck.exe`. El programa no está firmado, así que Windows puede mostrar una advertencia al abrirlo.

## Crear el programa

Con Python 3.13 en Windows, desde la carpeta del proyecto:

```bat
py -3.13 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python panel\construir.py
```

Queda en `app\VoltDeck\VoltDeck.exe`. Reparte la carpeta completa, con `LICENSE`, `EXCEPCION.txt` y `AVISOS-DE-TERCEROS.txt`.

### Sin crear el programa

`python panel\panel_p3208.py` abre el mismo panel en el navegador, solo por WiFi. No necesita librerías.

## Qué cambia en la fuente

- Mientras está abierto por WiFi, activa el envío de mediciones (ajuste `0x58`) y al cerrar lo deja como estaba.
- El sonido, el reposo, la zona horaria, el WiFi y el Bluetooth solo cambian cuando tú lo pides. El sonido y el reposo solo se pueden cambiar por WiFi.

## Privacidad y seguridad

- No usa cuentas, internet ni servidores externos.
- El panel para el celular no pide contraseña: cualquiera en tu misma red puede ver las mediciones. Úsalo solo en redes de confianza y permítelo en el Firewall de Windows solo en redes privadas. Los ajustes solo se cambian desde la PC.
- La clave del WiFi que escribes va directo a la fuente por USB. VoltDeck no la guarda ni la muestra.
- Los datos locales (IP, identificador de la fuente y cortes) quedan en `%LOCALAPPDATA%\VoltDeck`. Quítales lo personal antes de compartirlos en un reporte.

## Aún sin confirmar

- Conectar la fuente a una red nueva desde VoltDeck solo se probó con un simulador. Si falla, puede quedar sin WiFi hasta configurarla otra vez por USB.
- La lectura de otros modelos o versiones de firmware.

## Licencia

[GPL-3.0](LICENSE) © 2026 Mario Torres ([sOulraziel](https://github.com/sOulraziel)). Puedes usarla, cambiarla y compartirla; si repartes una versión, debes entregar también su código con esta misma licencia. Un [permiso adicional](EXCEPCION.txt) cubre los componentes de Microsoft que van en el .exe. Las librerías conservan sus licencias: [AVISOS-DE-TERCEROS.txt](AVISOS-DE-TERCEROS.txt).

AiXun y P3208 se mencionan solo para indicar con qué equipo funciona.
