# Licencias de Terceros y Avisos Legales

**Waydroid Gaming** se distribuye bajo la licencia **GNU General Public License v3.0 o posterior (`GPL-3.0-or-later`)**. Consulta el archivo completo en [LICENSE](LICENSE).

Este documento detalla los componentes externos integrados o descargados bajo demanda por el usuario:

---

## 1. Componentes incluidos en el paquete

### scrcpy-server
- **Proyecto:** [Genymobile/scrcpy](https://github.com/Genymobile/scrcpy)
- **Uso en Waydroid Gaming:** servidor de inyección táctil y de teclado (`waydroid_gaming/keymapper/third_party/scrcpy-server`).
- **Licencia:** Apache License 2.0 ([waydroid_gaming/keymapper/third_party/LICENSE](waydroid_gaming/keymapper/third_party/LICENSE)).

---

## 2. Herramientas y traductores ARM opcionales descargados bajo demanda

Waydroid Gaming **no redistribuye ni empaqueta** binarios propietarios de traducción ARM. En sistemas `x86_64`, si el usuario elige instalarlos durante la inicialización o cambiar desde la barra lateral (`ARM`), el instalador descarga e instala únicamente el traductor seleccionado utilizando `waydroid_script`:

### waydroid_script
- **Proyecto:** [casualsnek/waydroid_script](https://github.com/casualsnek/waydroid_script)
- **Uso en Waydroid Gaming:** utilitario ejecutado bajo demanda en entorno virtual temporal para descargar/configurar el traductor ARM elegido en `/var/lib/waydroid`.
- **Licencia:** GNU General Public License v3.0 (`GPL-3.0`).

### libhoudini (Intel Houdini Translation Layer)
- **Titular / Origen:** Intel Corporation (binarios precompilados propietarios vía repositorio `supremegamers/vendor_intel_proprietary_houdini`).
- **Licencia:** Software propietario de Intel Corporation; no se redistribuye dentro de Waydroid Gaming y es descargado directamente por el usuario desde su origen para ejecución personal en contenedor Waydroid.

### libndk / libndk_translation (Google Android NDK Translation)
- **Titular / Origen:** Google LLC (binarios precompilados propietarios de traducción ARM de Android NDK vía repositorio `supremegamers/vendor_google_proprietary_ndk_translation-prebuilt`).
- **Licencia:** Binarios propietarios de Google LLC (componentes propietarios de Android TV/ChromeOS/emulador de Android). No se redistribuyen dentro de Waydroid Gaming y son descargados directamente por el usuario bajo su propia responsabilidad para compatibilidad con CPU `x86_64` (especialmente recomendado para procesadores AMD).
