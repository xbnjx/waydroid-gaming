# Waydroid Gaming

> **Language / Idioma:** [**🇬🇧 English**](#english) | [**🇪🇸 Español**](#español)

---

<a name="english"></a>

## 🇬🇧 English

**Waydroid Gaming** is a native Linux Android gaming emulator built on **Waydroid**, **PyQt6 / QML**, and **scrcpy-server**, featuring a built-in low-latency Keymapper, 16:9 resolution presets, live FPS overlay, APK drag & drop installer, and clean ARM translator management.

> **64-bit Only:** This version is built **exclusively for 64-bit Linux systems** (`x86_64` / `aarch64`). 32-bit architectures are not supported.

### Key Features

- **16-Language Interface (Auto-detected, English by default):** Automatically detects your system language (falling back to **English**) and persists your choice. Available in alphabetical order: `Bahasa Indonesia`, `Deutsch`, `English`, `Español`, `Français`, `Italiano`, `Português`, `Русский`, `اردو`, `العربية`, `हिन्दी`, `বাংলা`, `中文 (简体)`, `中文 (繁體)`, `日本語`, `한국어`.
  - **Note on Android container language:** The language selector applies **only to the Waydroid Gaming UI**. The Android container itself usually starts in **English** by default; you can change Android's system language from inside **Android Settings → System → Languages**.
- **Built-in Keymapper (`scrcpy-server`):**
  - Drag & drop tap buttons, WASD directional pad, and FPS/TPS Aim mode with adjustable X/Y sensitivity.
  - Multiple profiles per game (create, rename, delete, save).
  - **Keyboard note:** When Keymapper is active, keyboard keys are intercepted as touch mappings. To type normally inside Android (e.g., search bars or chat), disable Keymapper from the **KM** button on the sidebar.
- **ARM Translator Management (`x86_64`):**
  - Choose between **Intel Houdini (`libhoudini`)**, **Android NDK (`libndk`)**, or **Native (No ARM)** during container setup or switch cleanly from the sidebar without leaving mixed libraries.
- **Display & Performance:**
  - Strict 16:9 resolution presets (`720p`, `900p`, `1080p`, `1440p`, `4K`) with automatic DPI scaling.
  - Real-time FPS overlay and system info panel (CPU, GPU, driver, active ARM translator).
- **Clean Uninstaller:** Uninstall Waydroid and Waydroid Gaming from System Info while **preserving your Keymapper profiles** (`~/.config/waydroid-gaming/keymaps/`).

### Installation

#### Debian / Ubuntu (`.deb`)
```bash
sudo apt install ./dist/waydroid-gaming_1.0.0_all.deb
```

#### Fedora / openSUSE (`.rpm`)
```bash
sudo dnf install ./dist/waydroid-gaming-1.0.0-1.noarch.rpm
```

#### Universal (`.AppImage`)
```bash
chmod +x dist/Waydroid_Gaming-x86_64.AppImage
./dist/Waydroid_Gaming-x86_64.AppImage
```

### System Requirements

- **OS:** 64-bit Linux (`x86_64` or `aarch64`) with kernel ≥ 5.10 (`binderfs`, `memfd`, `cgroups v2`).
- **Display:** Wayland (GNOME, KDE Plasma, Sway, Hyprland) or X11 / XWayland.
- **GPU:** AMD (`radeonsi`), Intel (`iris` / `crocus`) via Mesa, or compatible Vulkan/OpenGL ES drivers.

---

<a name="español"></a>

## 🇪🇸 Español

**Waydroid Gaming** es un emulador nativo de Android Gaming para Linux basado en **Waydroid**, **PyQt6 / QML** y **scrcpy-server**, con Keymapper integrado de baja latencia, resoluciones 16:9, contador de FPS en vivo, instalador de APKs y gestión limpia de traductores ARM.

> **Solo 64 bits:** Esta versión está diseñada **exclusivamente para sistemas Linux de 64 bits** (`x86_64` / `aarch64`). No es compatible con arquitecturas de 32 bits.

### Características principales

- **Interfaz en 16 idiomas (detección automática, inglés por defecto):** Detecta automáticamente el idioma del sistema (con **English** por defecto) y guarda tu elección en la configuración. Disponible en orden alfabético: `Bahasa Indonesia`, `Deutsch`, `English`, `Español`, `Français`, `Italiano`, `Português`, `Русский`, `اردو`, `العربية`, `हिन्दी`, `বাংলা`, `中文 (简体)`, `中文 (繁體)`, `日本語`, `한국어`.
  - **Nota sobre el idioma de Android:** El selector de idioma aplica **únicamente a la interfaz de Waydroid Gaming**. El contenedor Android por lo general viene en **inglés** por defecto; si deseas cambiar el idioma del sistema Android, hazlo desde **Ajustes → Sistema → Idiomas** dentro del propio contenedor.
- **Keymapper integrado (`scrcpy-server`):**
  - Botones táctiles arrastrables, pad direccional WASD y modo Apuntar (Aim) para shooters con sensibilidad X/Y ajustable.
  - Múltiples perfiles (crear, renombrar, eliminar, guardar).
  - **Nota sobre el teclado:** Si quieres volver a usar el teclado para escribir normalmente dentro del contenedor (buscadores, chat, etc.), desactiva el Keymapper desde el botón **KM** en la barra lateral.
- **Gestión de traductor ARM (`x86_64`):**
  - Elige entre **Intel Houdini (`libhoudini`)**, **Android NDK (`libndk`)** o **Nativo (Sin ARM)** en el instalador inicial o cámbialo limpiamente desde la barra lateral sin dejar residuos.
- **Pantalla y rendimiento:**
  - Resoluciones estrictas 16:9 (`720p`, `900p`, `1080p`, `1440p`, `4K`) con escalado DPI automático.
  - Indicador de FPS en tiempo real y panel de Información del Sistema (CPU, GPU, driver, traductor ARM activo).
- **Desinstalación limpia:** Desinstala Waydroid y Waydroid Gaming desde Información del Sistema **conservando tus perfiles del Keymapper** (`~/.config/waydroid-gaming/keymaps/`).

### Instalación

#### Debian / Ubuntu (`.deb`)
```bash
sudo apt install ./dist/waydroid-gaming_1.0.0_all.deb
```

#### Fedora / openSUSE (`.rpm`)
```bash
sudo dnf install ./dist/waydroid-gaming-1.0.0-1.noarch.rpm
```

#### Universal (`.AppImage`)
```bash
chmod +x dist/Waydroid_Gaming-x86_64.AppImage
./dist/Waydroid_Gaming-x86_64.AppImage
```

### Requisitos del sistema

- **Sistema operativo:** Linux de **64 bits** (`x86_64` o `aarch64`) con kernel ≥ 5.10 (`binderfs`, `memfd`, `cgroups v2`).
- **Entorno gráfico:** Wayland (GNOME, KDE Plasma, Sway, Hyprland) o X11 / XWayland.
- **GPU:** AMD (`radeonsi`), Intel (`iris` / `crocus`) vía Mesa, o controladores compatibles con Vulkan/OpenGL ES.

---

## License / Licencia

- **Waydroid Gaming** is licensed under **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)**. See [LICENSE](LICENSE) and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
- Includes precompiled `scrcpy-server` (Apache 2.0) in [waydroid_gaming/keymapper/third_party/LICENSE](waydroid_gaming/keymapper/third_party/LICENSE).
- Optional ARM translators (`libhoudini` / `libndk`) are not redistributed; if selected, they are downloaded directly via [`waydroid_script`](https://github.com/casualsnek/waydroid_script) (`GPL-3.0`).
