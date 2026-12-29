<div align="center">

<img src="capturas/logo.svg" width="84" alt="">

# VoltDeck

**Tu fuente de laboratorio, en la PC y el celular**

Voltaje, corriente y potencia en vivo, sin el programa de la marca.

<p>
  <img alt="Windows 10 / 11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-1f7ae0">
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-1f7ae0">
  <a href="LICENSE"><img alt="GPL-3.0" src="https://img.shields.io/badge/Licencia-GPL--3.0-16a07a"></a>
  <img alt="AiXun P3208" src="https://img.shields.io/badge/Compatible%20con-AiXun%20P3208-e2661a">
  <a href="https://ko-fi.com/soulraziel"><img alt="Invítame un café" src="https://img.shields.io/badge/Inv%C3%ADtame%20un%20caf%C3%A9-Ko--fi-ff5e5b?logo=ko-fi&logoColor=white"></a>
</p>

[**Descargar para Windows**](../../releases) · [Qué necesitas](#qué-necesitas) · [English](README.en.md)

<img src="capturas/en-vivo.gif" width="900" alt="Panel de VoltDeck midiendo en vivo, con cambio de tema claro a oscuro">

</div>

## ✨ Novedades de la versión 1.0

<table>
<tr>
<td width="33%" valign="top"><b>🌐 Español e inglés</b><br>Usa el idioma de Windows; si no es español, abre en inglés. Se cambia en Ajustes.</td>
<td width="33%" valign="top"><b>🔌 WiFi o USB</b><br>Busca la fuente sola por los dos caminos. Sin cuentas ni internet.</td>
<td width="33%" valign="top"><b>🪟 Solo los números</b><br>Ventanas mínimas, siempre visibles, para ver el consumo junto al esquemático.</td>
</tr>
<tr>
<td width="33%" valign="top"><b>⚡ Picos que no se pierden</b><br>Unas 96 mediciones por segundo y zoom hasta un cuarto de segundo, para buscar cortos.</td>
<td width="33%" valign="top"><b>↺ Gráficas a tu ritmo</b><br>Reinicia cada gráfica por separado, sin borrar máximos ni consumo.</td>
<td width="33%" valign="top"><b>📱 QR para el celular</b><br>Escanéalo y mira las mediciones en tu misma red, sin instalar nada.</td>
</tr>
<tr>
<td valign="top"><b>🕒 Junto al reloj</b><br>Cierra la ventana y sigue midiendo. Desde su icono la abres, ves las propiedades o sales.</td>
<td valign="top"><b>🏷️ CC, CV y protocolo</b><br>Muestra el modo y el protocolo de carga, con una explicación al pasar el mouse.</td>
<td valign="top"><b>🌗 Claro y oscuro</b><br>Cambia el tema con un clic, también en las ventanas pequeñas.</td>
</tr>
</table>

<table>
<tr>
<td width="62%" valign="top">

### Junto a tu esquemático

Abre cualquier salida en una ventana mínima que siempre queda visible y casi no estorba.

<img src="capturas/ventana-pequena.gif" width="320" alt="Ventana pequeña con voltaje, corriente y potencia en vivo">

### Claro u oscuro

Cambia el tema con un clic. Esta imagen sigue el tema de tu GitHub.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="capturas/panel-oscuro.png">
  <img src="capturas/panel-claro.png" alt="Panel completo de VoltDeck">
</picture>

</td>
<td valign="top">

### En el celular

Escanea el QR y míralo en tu misma red.

<img src="capturas/celular.png" width="260" alt="VoltDeck en un celular">

</td>
</tr>
</table>

> Proyecto no oficial, sin relación con AiXun. Solo se ha probado con **una P3208 con firmware 2.20**. Las capturas usan una fuente simulada.

## Qué hace

- Muestra las cuatro salidas en vivo (unas 96 mediciones por segundo), con gráfica, zoom, máximos, mínimos, mAh y mWh.
- Indica CC o CV y el protocolo de carga al conectar y con un botón, para no interrumpir las mediciones.
- Abre cada salida en una ventana pequeña, siempre visible, para ponerla junto a un esquemático.
- Funciona por WiFi o por USB. Si la fuente cambia de dirección, la busca sola en la red.
- Se abre en el celular escaneando un QR.
- Su icono está junto al reloj mientras VoltDeck está abierto. Al cerrar con la X te pregunta si cerrarlo o dejarlo ahí midiendo, y se cambia en Ajustes. Minimizar lo deja en la barra de tareas.
- Cambia el sonido, el reposo y la zona horaria de la fuente, y prende o apaga su WiFi y su Bluetooth por USB.

**No cambia las salidas:** no envía voltaje, corriente ni encendido o apagado.

## Qué necesitas

- Windows 10 u 11, con [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Windows 11 ya lo trae.
- Una P3208 con firmware 2.20. Se actualiza con el [programa de la marca](https://www.aixuntech.com/download/).
- Por WiFi: la fuente y la PC en la misma red.
- Por USB: el [driver VCP de FTDI](https://ftdichip.com/drivers/vcp-drivers/). Windows suele instalarlo solo.

Cierra el programa AiXun antes de usar VoltDeck.

## Descargar

Baja el archivo `VoltDeck-…-windows.zip` desde [Releases](../../releases), descomprime la carpeta completa y abre `VoltDeck.exe`. El programa no está firmado, así que Windows puede mostrar una advertencia al abrirlo.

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

<img src="capturas/ajustes.png" width="560" alt="Ajustes de la fuente en VoltDeck">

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

## ☕ Invítame un café

VoltDeck es gratis. Si te sirve en el taller, puedes apoyar el proyecto en [ko-fi.com/soulraziel](https://ko-fi.com/soulraziel). ¡Gracias!

## Licencia

[GPL-3.0](LICENSE) © 2026 Mario Torres ([sOulraziel](https://github.com/sOulraziel)). Puedes usarla, cambiarla y compartirla; si repartes una versión, debes entregar también su código con esta misma licencia. Un [permiso adicional](EXCEPCION.txt) cubre los componentes de Microsoft que van en el .exe. Las librerías conservan sus licencias: [AVISOS-DE-TERCEROS.txt](AVISOS-DE-TERCEROS.txt).

AiXun y P3208 se mencionan solo para indicar con qué equipo funciona.
