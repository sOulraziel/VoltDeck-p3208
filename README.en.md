<div align="center">

<img src="capturas/logo.svg" width="84" alt="">

# VoltDeck

**Your bench power supply, on your PC and phone**

Live voltage, current and power, without the manufacturer's software.

<p>
  <img alt="Windows 10 / 11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-1f7ae0">
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-1f7ae0">
  <a href="LICENSE"><img alt="GPL-3.0" src="https://img.shields.io/badge/License-GPL--3.0-16a07a"></a>
  <img alt="AiXun P3208" src="https://img.shields.io/badge/Works%20with-AiXun%20P3208-e2661a">
  <a href="https://ko-fi.com/soulraziel"><img alt="Buy me a coffee" src="https://img.shields.io/badge/Buy%20me%20a%20coffee-Ko--fi-ff5e5b?logo=ko-fi&logoColor=white"></a>
</p>

[**Download for Windows**](../../releases) · [Requirements](#requirements) · [Español](README.md)

<img src="capturas/en/en-vivo.gif" width="900" alt="VoltDeck panel reading live, switching from light to dark theme">

</div>

## ✨ What's new in version 1.0

<table>
<tr>
<td width="33%" valign="top"><b>🌐 English and Spanish</b><br>Follows the Windows language; anything other than Spanish opens in English. Change it in Settings.</td>
<td width="33%" valign="top"><b>🔌 WiFi or USB</b><br>Finds the supply by itself either way. No accounts, no internet.</td>
<td width="33%" valign="top"><b>🪟 Numbers only</b><br>Tiny always-on-top windows to watch consumption next to your schematic.</td>
</tr>
<tr>
<td width="33%" valign="top"><b>⚡ Spikes never get lost</b><br>About 96 readings per second and zoom down to a quarter of a second, handy for finding shorts.</td>
<td width="33%" valign="top"><b>↺ Charts at your pace</b><br>Reset each chart on its own, keeping maximums and consumption.</td>
<td width="33%" valign="top"><b>📱 QR for your phone</b><br>Scan it to see the readings on the same network, with nothing to install.</td>
</tr>
<tr>
<td valign="top"><b>🕒 Next to the clock</b><br>Close the window and it keeps measuring. Its icon lets you open it, see the properties or exit.</td>
<td valign="top"><b>🏷️ CC, CV and protocol</b><br>Shows the mode and the charging protocol, explained when you hover over them.</td>
<td valign="top"><b>🌗 Light and dark</b><br>Switch themes with one click, small windows included.</td>
</tr>
</table>

<table>
<tr>
<td width="62%" valign="top">

### Next to your schematic

Open any output in a tiny always-on-top window that stays out of your way.

<img src="capturas/en/ventana-pequena.gif" width="320" alt="Small window with live voltage, current and power">

### Light or dark

Switch themes with one click. This image follows your GitHub theme.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="capturas/en/panel-oscuro.png">
  <img src="capturas/en/panel-claro.png" alt="Full VoltDeck panel">
</picture>

</td>
<td valign="top">

### On your phone

Scan the QR code to view it on the same network.

<img src="capturas/en/celular.png" width="260" alt="VoltDeck on a phone">

</td>
</tr>
</table>

> Unofficial project, not affiliated with AiXun. Tested only with **one P3208 running firmware 2.20**. Screenshots use a simulated supply.

## What it does

- Shows all four outputs live (about 96 readings per second), with a chart, zoom, maximum, minimum, mAh and mWh.
- Shows CC or CV and the charging protocol on connect and with a button, so readings are not interrupted.
- Opens each output in a small always-on-top window, handy next to a schematic.
- Works over WiFi or USB. If the supply's address changes, it finds it again on the network.
- Opens on your phone by scanning a QR code.
- Its icon stays next to the clock while VoltDeck is open. When you close it with the X, it asks whether to exit or keep measuring there, and you can change that in Settings. Minimizing leaves it on the taskbar.
- Changes the supply's sound, sleep time and time zone, and turns its WiFi and Bluetooth on or off over USB.

**It does not control the outputs:** it never sends voltage, current or on/off commands.

## Requirements

- Windows 10 or 11 with the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Windows 11 includes it.
- A P3208 with firmware 2.20. Update it with the [manufacturer's software](https://www.aixuntech.com/download/).
- For WiFi: the supply and the PC on the same network.
- For USB: the [FTDI VCP driver](https://ftdichip.com/drivers/vcp-drivers/). Windows usually installs it by itself.

Close the AiXun software before using VoltDeck.

## Download

Get the `VoltDeck-…-windows.zip` file from [Releases](../../releases), unzip the whole folder and open `VoltDeck.exe`. The program is not signed, so Windows may show a warning when you open it.

## Building it

With Python 3.13 on Windows, from the project folder:

```bat
py -3.13 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python panel\construir.py
```

The result is `app\VoltDeck\VoltDeck.exe`. Distribute the whole folder, including `LICENSE`, `EXCEPCION.txt` and `AVISOS-DE-TERCEROS.txt` (third-party notices).

### Without building

`python panel\panel_p3208.py` opens the same panel in your browser, over WiFi only. It needs no libraries.

## What it changes on the supply

<img src="capturas/en/ajustes.png" width="560" alt="Supply settings in VoltDeck">

- While open over WiFi, it turns on the reading stream (setting `0x58`) and restores it when closed.
- Sound, sleep time, time zone, WiFi and Bluetooth change only when you ask. Sound and sleep time can only be changed over WiFi.

## Privacy and security

- No accounts, internet or external servers.
- The phone panel has no password: anyone on your network can see the readings. Use it only on networks you trust, and allow it in Windows Firewall for private networks only. Settings can only be changed from the PC.
- The WiFi password you type goes straight to the supply over USB. VoltDeck does not store or show it.
- Local data (IP, supply identifier and disconnection log) stays in `%LOCALAPPDATA%\VoltDeck`. Remove personal details before sharing it in a report.

## Not confirmed yet

- Connecting the supply to a new network from VoltDeck has only been tested with a simulator. If it fails, the supply may be left without WiFi until you set it up again over USB.
- Other models or firmware versions.

## ☕ Buy me a coffee

VoltDeck is free. If it helps you at the bench, you can support it at [ko-fi.com/soulraziel](https://ko-fi.com/soulraziel). Thank you!

## Licence

[GPL-3.0](LICENSE) © 2026 Mario Torres ([sOulraziel](https://github.com/sOulraziel)). You may use, change and share it; if you distribute a version, you must also provide its source code under this same licence. An [additional permission](EXCEPCION.txt) covers the Microsoft components bundled with the .exe. Libraries keep their own licences: [AVISOS-DE-TERCEROS.txt](AVISOS-DE-TERCEROS.txt).

AiXun and P3208 are mentioned only to say which device it works with.
