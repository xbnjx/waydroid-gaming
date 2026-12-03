"""
Waydroid Controller Service
Handles process execution, status detection, and lifecycle management for Waydroid.
"""

import glob
import os
import shlex
import shutil
import subprocess
import logging
import threading
import time
from typing import Optional, Dict, Any, Callable

logger = logging.getLogger("WaydroidGaming.WaydroidService")
ISOLATED_XDG_DATA_HOME = os.path.expanduser("~/.local/share/waydroid-gaming/isolated-xdg")


class WaydroidStatus:
    NOT_INSTALLED = "NOT_INSTALLED"
    NOT_INITIALIZED = "NOT_INITIALIZED"
    STOPPED = "STOPPED"
    FROZEN = "FROZEN"
    RUNNING = "RUNNING"
    STARTING = "STARTING"
    STOPPING = "STOPPING"
    ERROR = "ERROR"


class WaydroidService:
    def __init__(self, custom_waydroid_bin: Optional[str] = None):
        self._waydroid_bin = custom_waydroid_bin or self._find_waydroid_bin()
        self._status = WaydroidStatus.STOPPED
        self._session_info: Dict[str, Any] = {}
        self._listeners: list[Callable[[str, Dict[str, Any]], None]] = []
        self._monitor_thread: Optional[threading.Thread] = None
        self._stop_monitor = threading.Event()
        self.refresh_status()

    def _find_waydroid_bin(self) -> Optional[str]:
        """Locate waydroid executable in PATH or fallback to local script if functional."""
        path = shutil.which("waydroid")
        if path:
            return path
        
        # Check workspace or local path only if functional
        local_py = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "waydroid.py"))
        if os.path.exists(local_py) and os.access(local_py, os.X_OK):
            try:
                res = subprocess.run([local_py, "status"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=2)
                if "ModuleNotFoundError" not in res.stderr and "gbinder" not in res.stderr:
                    return local_py
            except Exception:
                pass
        return None

    @property
    def is_installed(self) -> bool:
        return self._waydroid_bin is not None or os.path.exists("/var/lib/waydroid")

    @property
    def is_container_installed(self) -> bool:
        """Check if Android container images (system.img) or rootfs are initialized."""
        images_path = "/var/lib/waydroid/images/system.img"
        rootfs_path = "/var/lib/waydroid/rootfs"
        cfg_path = "/var/lib/waydroid/waydroid.cfg"
        return os.path.exists(cfg_path) and (os.path.exists(images_path) or os.path.isdir(rootfs_path))

    @property
    def status(self) -> str:
        return self._status

    @property
    def session_info(self) -> Dict[str, Any]:
        return self._session_info

    def add_listener(self, listener: Callable[[str, Dict[str, Any]], None]):
        self._listeners.append(listener)

    def _notify(self):
        for listener in self._listeners:
            try:
                listener(self._status, self._session_info)
            except Exception as e:
                logger.error(f"Error in status listener: {e}")

    def refresh_status(self) -> str:
        """Query actual status from waydroid status command and D-Bus."""
        if not self._waydroid_bin and not os.path.exists("/var/lib/waydroid"):
            self._status = WaydroidStatus.NOT_INSTALLED
            self._session_info = {"error": "El comando 'waydroid' no se encuentra instalado en el sistema."}
            self._notify()
            return self._status

        if os.path.exists("/var/lib/waydroid") and not os.path.exists("/var/lib/waydroid/images/system.img"):
            self._status = WaydroidStatus.NOT_INITIALIZED
            self._session_info = {"error": "Waydroid no ha sido inicializado aún. Ejecuta 'sudo waydroid init'."}
            self._notify()
            return self._status

        try:
            cmd = [self._waydroid_bin or "waydroid", "status"]
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            output = result.stdout + result.stderr
            
            info = {}
            for line in output.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    info[k.strip().lower()] = v.strip()

            session_state = info.get("session", "STOPPED").upper()
            container_state = info.get("container", "STOPPED").upper()

            if "RUNNING" in session_state or "RUNNING" in container_state:
                self._status = WaydroidStatus.RUNNING
            elif "FROZEN" in container_state:
                self._status = WaydroidStatus.FROZEN
            elif "not initialized" in output.lower():
                self._status = WaydroidStatus.NOT_INITIALIZED
            else:
                self._status = WaydroidStatus.STOPPED

            self._session_info = info
        except subprocess.TimeoutExpired:
            logger.warning("waydroid status timed out")
            self._status = WaydroidStatus.ERROR
            self._session_info = {"error": "Tiempo de espera agotado al consultar el estado de Waydroid."}
        except Exception as e:
            logger.debug(f"Status check exception: {e}")
            if not self._waydroid_bin:
                self._status = WaydroidStatus.NOT_INSTALLED
            else:
                self._status = WaydroidStatus.STOPPED
            self._session_info = {"error": str(e)}

        self._notify()
        return self._status

    def detect_arm_translator(self) -> str:
        """Detect active ARM translator cleanly: 'libndk', 'libhoudini', or 'none'."""
        cfg_bridge = ""
        cfg_path = "/var/lib/waydroid/waydroid.cfg"
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if "ro.dalvik.vm.native.bridge" in line and "=" in line:
                            cfg_bridge = line.split("=", 1)[1].strip().lower()
                            break
            except OSError:
                pass
        if not cfg_bridge:
            cfg_bridge = (self.get_prop("ro.dalvik.vm.native.bridge") or "").strip().lower()

        ndk_files = (
            "/var/lib/waydroid/overlay/system/lib/libndk_translation.so",
            "/var/lib/waydroid/overlay/system/lib64/libndk_translation.so",
            "/var/lib/waydroid/overlay/vendor/lib/libndk_translation.so",
            "/var/lib/waydroid/overlay/vendor/lib64/libndk_translation.so",
        )
        houdini_files = (
            "/var/lib/waydroid/overlay/system/lib/libhoudini.so",
            "/var/lib/waydroid/overlay/system/lib64/libhoudini.so",
            "/var/lib/waydroid/overlay/vendor/lib/libhoudini.so",
            "/var/lib/waydroid/overlay/vendor/lib64/libhoudini.so",
        )
        if "libndk" in cfg_bridge or any(os.path.exists(p) for p in ndk_files):
            return "libndk"
        if "libhoudini" in cfg_bridge or any(os.path.exists(p) for p in houdini_files):
            return "libhoudini"
        return "none"

    def _arm_cleanup_shell_snippet(self) -> str:
        """Return a root shell command that purges BOTH libhoudini and libndk cleanly without residue."""
        arm_props = (
            "ro.product.cpu.abilist",
            "ro.product.cpu.abilist32",
            "ro.product.cpu.abilist64",
            "ro.dalvik.vm.native.bridge",
            "ro.enable.native.bridge.exec",
            "ro.vendor.enable.native.bridge.exec",
            "ro.vendor.enable.native.bridge.exec64",
            "ro.ndk_translation.version",
            "ro.dalvik.vm.isa.arm",
            "ro.dalvik.vm.isa.arm64",
        )
        strip_cfg_py = (
            "import configparser, os; "
            "p = '/var/lib/waydroid/waydroid.cfg'; "
            "c = configparser.ConfigParser(); c.optionxform = str; "
            "os.path.isfile(p) and c.read(p); "
            f"[c.remove_option('properties', k) for k in {arm_props!r} if c.has_section('properties') and c.has_option('properties', k)]; "
            "os.path.isfile(p) and open(p, 'w').write(''.join(f'[{s}]\\n' + ''.join(f'{k} = {v}\\n' for k, v in c.items(s)) + '\\n' for s in c.sections()))"
        )
        rel_targets = (
            "bin/arm",
            "bin/arm64",
            "bin/houdini",
            "bin/houdini64",
            "bin/ndk_translation_program_runner_binfmt_misc",
            "bin/ndk_translation_program_runner_binfmt_misc_arm64",
            "etc/binfmt_misc",
            "etc/init/houdini.rc",
            "etc/init/ndk_translation.rc",
            "etc/ld.config.arm.txt",
            "etc/ld.config.arm64.txt",
            "lib/arm",
            "lib64/arm64",
            "lib/libhoudini.so",
            "lib64/libhoudini.so",
        )
        rm_cmds = []
        for base in ("/var/lib/waydroid/overlay/system", "/var/lib/waydroid/overlay/vendor"):
            for rel in rel_targets:
                rm_cmds.append(shlex.quote(f"{base}/{rel}"))
            rm_cmds.append(f"{shlex.quote(base)}/lib/libndk*")
            rm_cmds.append(f"{shlex.quote(base)}/lib64/libndk*")

        return (
            "if [ -x /tmp/waydroid_script/venv/bin/python3 ] && [ -f /tmp/waydroid_script/main.py ]; then "
            "/tmp/waydroid_script/venv/bin/python3 /tmp/waydroid_script/main.py remove libhoudini >/dev/null 2>&1 || true; "
            "/tmp/waydroid_script/venv/bin/python3 /tmp/waydroid_script/main.py remove libndk >/dev/null 2>&1 || true; "
            "fi; "
            f"rm -rf {' '.join(rm_cmds)} /tmp/houdiniunpack /tmp/libndkunpack; "
            f"python3 -c {shlex.quote(strip_cfg_py)} || true; "
            "waydroid upgrade -o >/dev/null 2>&1 || true"
        )

    def run_container_installer_terminal(
        self,
        system_type: str = "VANILLA",
        system_ota: str = "",
        vendor_ota: str = "",
        language: str = "es",
        arm_translator: str = "libhoudini",
    ) -> bool:
        """
        Launch the container installation in a terminal with a SINGLE pkexec prompt
        for Waydroid install/init, selected ARM translator (x86_64: libhoudini or libndk), and Polkit rule.
        """
        arm_choice = (arm_translator or "libhoudini").lower().strip()
        if arm_choice == "native":
            arm_choice = "none"
        if arm_choice not in ("libhoudini", "libndk", "none"):
            arm_choice = "libhoudini"
        lang = (language or "es").lower()
        if lang not in ("es", "en", "pt"):
            lang = "es"
        term_msgs = {
            "es": {
                "install_host": "=== Se instalará Waydroid en el sistema host ===",
                "prep": f"=== Preparando contenedor Android ({system_type.upper()} + {arm_choice}) ===",
                "sudo": "=== Solicitando permisos de administrador (una sola vez) ===",
                "done": "=== Instalación finalizada. Presiona ENTER para cerrar esta ventana ===",
            },
            "en": {
                "install_host": "=== Installing Waydroid on host system ===",
                "prep": f"=== Preparing Android container ({system_type.upper()} + {arm_choice}) ===",
                "sudo": "=== Requesting administrator privileges (one-time prompt) ===",
                "done": "=== Installation finished. Press ENTER to close this window ===",
            },
            "pt": {
                "install_host": "=== Instalando Waydroid no sistema host ===",
                "prep": f"=== Preparando contêiner Android ({system_type.upper()} + {arm_choice}) ===",
                "sudo": "=== Solicitando permissões de administrador (uma única vez) ===",
                "done": "=== Instalação concluída. Pressione ENTER para fechar esta janela ===",
            },
        }[lang]

        ptyxis = shutil.which("ptyxis")
        gnome_terminal = shutil.which("gnome-terminal")
        xterm = shutil.which("xterm")
        term_bin = ptyxis or gnome_terminal or xterm

        system_type = system_type.upper() if system_type.upper() in ["VANILLA", "GAPPS"] else "VANILLA"
        user_steps = []
        root_steps = []

        if not shutil.which("waydroid"):
            user_steps.append(f"echo {shlex.quote(term_msgs['install_host'])}")
            root_steps.append("apt update && apt install -y waydroid")

        init_cmd = f"waydroid init -s {shlex.quote(system_type)}"
        if system_ota:
            init_cmd += f" -c {shlex.quote(system_ota)}"
        if vendor_ota:
            init_cmd += f" -v {shlex.quote(vendor_ota)}"
        root_steps.append(init_cmd)

        adb_dir = os.path.expanduser("~/.android")
        adb_priv = os.path.join(adb_dir, "adbkey")
        adb_pub_path = os.path.join(adb_dir, "adbkey.pub")
        isolated_data = os.path.join(ISOLATED_XDG_DATA_HOME, "waydroid", "data")
        default_data = os.path.expanduser("~/.local/share/waydroid/data")
        uid = os.getuid()
        gid = os.getgid()

        user_steps.append(f"echo {shlex.quote(term_msgs['prep'])}")
        user_steps.append(
            f"mkdir -p {shlex.quote(adb_dir)} {shlex.quote(isolated_data)} {shlex.quote(default_data)} && "
            f"if [ ! -f {shlex.quote(adb_pub_path)} ] && command -v adb >/dev/null 2>&1; then "
            f"adb start-server >/dev/null 2>&1 || adb keygen {shlex.quote(adb_priv)} >/dev/null 2>&1 || true; "
            "fi"
        )
        if arm_choice != "none":
            user_steps.append(
                "if [ \"$(uname -m)\" = \"x86_64\" ]; then "
                "if [ ! -d /tmp/waydroid_script ]; then "
                "git clone --depth 1 https://github.com/casualsnek/waydroid_script.git /tmp/waydroid_script; "
                "fi && "
                "python3 -m venv /tmp/waydroid_script/venv && "
                "/tmp/waydroid_script/venv/bin/pip install -q -r /tmp/waydroid_script/requirements.txt; "
                "fi"
            )
            root_steps.append(
                # Wait for waydroid init to fully settle, then stop any auto-started session
                # before the ARM installer runs. Without this pause the container may still be
                # starting up and container.upgrade() inside waydroid_script will fail silently.
                "if [ \"$(uname -m)\" = \"x86_64\" ] && [ -x /tmp/waydroid_script/venv/bin/python3 ]; then "
                "sleep 5; "
                "waydroid session stop >/dev/null 2>&1 || true; "
                f"{self._arm_cleanup_shell_snippet()}; "
                f"cd /tmp/waydroid_script && /tmp/waydroid_script/venv/bin/python3 main.py -a 13 install {shlex.quote(arm_choice)}; "
                "fi"
            )
        polkit_rule = (
            'polkit.addRule(function(action, subject) {\n'
            '    if (action.id == "org.freedesktop.systemd1.manage-units" &&\n'
            '        action.lookup("unit") == "waydroid-container.service" &&\n'
            '        subject.local && subject.active &&\n'
            '        (subject.isInGroup("sudo") || subject.isInGroup("adm") || subject.isInGroup("wheel"))) {\n'
            '        return polkit.Result.YES;\n'
            '    }\n'
            '});\n'
        )
        xdg_override = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Waydroid\n"
            "Hidden=true\n"
            "NoDisplay=true\n"
            "X-Waydroid-Gaming-Override=true\n"
        )
        adb_seed_step = (
            f"if [ -f {shlex.quote(adb_pub_path)} ]; then "
            f"KEY=$(cat {shlex.quote(adb_pub_path)}); "
            f"for DATA_DIR in {shlex.quote(isolated_data)} {shlex.quote(default_data)}; do "
            "PARENT=$(dirname \"$DATA_DIR\"); "
            f"install -d -m 755 -o {uid} -g {gid} \"$PARENT\" \"$DATA_DIR\"; "
            "install -d -m 1771 -o 1000 -g 9998 \"$DATA_DIR/misc\"; "
            "install -d -m 2750 -o 1000 -g 2000 \"$DATA_DIR/misc/adb\"; "
            "touch \"$DATA_DIR/misc/adb/adb_keys\"; "
            "grep -qxF \"$KEY\" \"$DATA_DIR/misc/adb/adb_keys\" || printf '%s\\n' \"$KEY\" >> \"$DATA_DIR/misc/adb/adb_keys\"; "
            "chown 1000:2000 \"$DATA_DIR/misc/adb/adb_keys\"; "
            "chmod 0640 \"$DATA_DIR/misc/adb/adb_keys\"; "
            "done; "
            "fi"
        )
        root_steps.append(
            "install -d -m 755 /etc/polkit-1/rules.d && "
            f"printf %s {shlex.quote(polkit_rule)} > /etc/polkit-1/rules.d/50-waydroid-gaming.rules && "
            "chmod 644 /etc/polkit-1/rules.d/50-waydroid-gaming.rules && "
            "install -d -m 755 /usr/local/share/applications && "
            f"printf %s {shlex.quote(xdg_override)} > /usr/local/share/applications/Waydroid.desktop && "
            "chmod 644 /usr/local/share/applications/Waydroid.desktop && "
            "(update-desktop-database -q /usr/local/share/applications || true) && "
            f"{adb_seed_step}"
        )

        root_script = "set -e; " + " && ".join(root_steps)
        full_parts = user_steps + [
            "echo ''",
            f"echo {shlex.quote(term_msgs['sudo'])}",
            f"pkexec bash -c {shlex.quote(root_script)}",
            "echo ''",
            f"echo {shlex.quote(term_msgs['done'])}",
            "read",
        ]
        full_script = " && ".join(full_parts)

        try:
            if term_bin:
                subprocess.Popen([term_bin, "--", "bash", "-c", full_script])
                return True
            else:
                subprocess.Popen(["pkexec", "bash", "-c", root_script])
                return True
        except Exception as e:
            logger.error(f"Failed to launch terminal installer: {e}")
            return False

    def switch_arm_translator_terminal(
        self,
        target_translator: str,
        language: str = "es",
        on_complete: Optional[Callable[[], None]] = None,
    ) -> bool:
        """
        Cleanly purge any existing ARM translator (libhoudini / libndk) and install the chosen one
        in a terminal with a single pkexec prompt, without mixing libraries or properties.
        """
        target = (target_translator or "").lower().strip()
        if target == "native":
            target = "none"
        if target not in ("libhoudini", "libndk", "none"):
            return False

        lang = (language or "es").lower()
        if lang not in ("es", "en", "pt"):
            lang = "es"
        msgs = {
            "es": {
                "prep": f"=== Preparando cambio limpio de traductor ARM a {target} ===",
                "sudo": f"=== Solicitando permisos para limpiar traductor previo e instalar {target} ===",
                "done": f"=== Traductor ARM cambiado a {target} sin residuos. Presiona ENTER para cerrar ===",
            },
            "en": {
                "prep": f"=== Preparing clean ARM translator switch to {target} ===",
                "sudo": f"=== Requesting administrator privileges to purge previous translator and install {target} ===",
                "done": f"=== Cleanly switched ARM translator to {target}. Press ENTER to close ===",
            },
            "pt": {
                "prep": f"=== Preparando troca limpa de tradutor ARM para {target} ===",
                "sudo": f"=== Solicitando permissão para limpar tradutor anterior e instalar {target} ===",
                "done": f"=== Tradutor ARM alterado para {target} sem resíduos. Pressione ENTER para fechar ===",
            },
        }[lang]

        self.stop_session_sync(timeout=6)

        ptyxis = shutil.which("ptyxis")
        gnome_terminal = shutil.which("gnome-terminal")
        xterm = shutil.which("xterm")
        term_bin = ptyxis or gnome_terminal or xterm

        if target == "none":
            user_steps = [f"echo {shlex.quote(msgs['prep'])}"]
            root_script = (
                "set -e; "
                "systemctl stop waydroid-container >/dev/null 2>&1 || true; "
                f"{self._arm_cleanup_shell_snippet()}; "
                "systemctl start waydroid-container >/dev/null 2>&1 || true"
            )
        else:
            user_steps = [
                f"echo {shlex.quote(msgs['prep'])}",
                "if [ ! -d /tmp/waydroid_script ]; then "
                "git clone --depth 1 https://github.com/casualsnek/waydroid_script.git /tmp/waydroid_script; "
                "fi && "
                "python3 -m venv /tmp/waydroid_script/venv && "
                "/tmp/waydroid_script/venv/bin/pip install -q -r /tmp/waydroid_script/requirements.txt",
            ]
            root_script = (
                "set -e; "
                "systemctl stop waydroid-container >/dev/null 2>&1 || true; "
                f"{self._arm_cleanup_shell_snippet()}; "
                # cd into the script dir so relative imports in main.py resolve correctly,
                # and pass -a 13 explicitly to avoid relying on the CLI default.
                f"cd /tmp/waydroid_script && /tmp/waydroid_script/venv/bin/python3 main.py -a 13 install {shlex.quote(target)}; "
                "systemctl start waydroid-container >/dev/null 2>&1 || true"
            )
        full_parts = user_steps + [
            "echo ''",
            f"echo {shlex.quote(msgs['sudo'])}",
            f"pkexec bash -c {shlex.quote(root_script)}",
            "echo ''",
            f"echo {shlex.quote(msgs['done'])}",
            "read",
        ]
        full_script = " && ".join(full_parts)

        try:
            if term_bin:
                proc = subprocess.Popen([term_bin, "--", "bash", "-c", full_script])
            else:
                proc = subprocess.Popen(["pkexec", "bash", "-c", root_script])
        except Exception as e:
            logger.error(f"Failed to launch ARM translator switcher: {e}")
            return False

        if on_complete is not None:
            def _wait_cb():
                try:
                    proc.wait()
                finally:
                    try:
                        on_complete()
                    except Exception as cb_err:
                        logger.error(f"ARM switch completion callback failed: {cb_err}")

            threading.Thread(target=_wait_cb, daemon=True).start()
        return True

    def uninstall_emulator_keep_keymaps(self) -> bool:
        """
        Completely uninstall Waydroid and Waydroid Gaming from the system
        while preserving user Keymapper profiles (~/.config/waydroid-gaming/keymaps).
        """
        self.stop_session_sync(timeout=6)

        user_waydroid = os.path.expanduser("~/.local/share/waydroid")
        user_wg = os.path.expanduser("~/.local/share/waydroid-gaming")
        user_apps = os.path.expanduser("~/.local/share/applications")

        root_script = (
            "systemctl stop waydroid-container >/dev/null 2>&1 || true; "
            "systemctl disable waydroid-container >/dev/null 2>&1 || true; "
            "for m in $(mount | awk '/\\/var\\/lib\\/waydroid/ {print $3}' | sort -r); do umount -lf \"$m\" || true; done; "
            "if command -v apt-get >/dev/null 2>&1; then "
            "apt-get purge -y waydroid-gaming waydroid >/dev/null 2>&1 || true; "
            "apt-get autoremove -y >/dev/null 2>&1 || true; "
            "elif command -v dnf >/dev/null 2>&1; then "
            "dnf remove -y waydroid-gaming waydroid >/dev/null 2>&1 || true; "
            "fi; "
            "rm -rf /var/lib/waydroid /etc/polkit-1/rules.d/50-waydroid-gaming.rules "
            "/usr/share/polkit-1/rules.d/50-waydroid-gaming.rules "
            "/usr/local/share/applications/Waydroid.desktop "
            "/usr/share/waydroid-gaming /usr/bin/waydroid-gaming "
            f"{shlex.quote(user_waydroid)} {shlex.quote(user_wg)}; "
            f"rm -f {shlex.quote(user_apps)}/Waydroid.desktop {shlex.quote(user_apps)}/waydroid*.desktop; "
            "update-desktop-database -q /usr/local/share/applications >/dev/null 2>&1 || true; "
            "update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true; "
            "gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true"
        )

        try:
            subprocess.Popen(["pkexec", "bash", "-c", root_script])
            return True
        except Exception as e:
            logger.error(f"Failed to launch uninstaller: {e}")
            return False

    def stop_session_sync(self, timeout: int = 8) -> None:
        """Stop any running or stale Waydroid session gracefully, avoiding unnecessary root prompts."""
        bin_path = self._waydroid_bin or "waydroid"
        try:
            subprocess.run(
                [bin_path, "session", "stop"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
            )
        except Exception:
            pass

        def _is_session_running() -> bool:
            try:
                res = subprocess.run(
                    [bin_path, "status"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=3,
                )
                out = (res.stdout + res.stderr).lower()
                return ("session:\trunning" in out) or ("session: running" in out)
            except Exception:
                return False

        # Wait up to 12 seconds cleanly (trying a second stop at 6s) before force-killing
        deadline = time.time() + 12.0
        retried_stop = False
        while time.time() < deadline:
            if not _is_session_running():
                return
            if not retried_stop and (deadline - time.time()) <= 6.0:
                retried_stop = True
                try:
                    subprocess.run(
                        [bin_path, "session", "stop"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=4,
                    )
                except Exception:
                    pass
            time.sleep(0.5)

        try:
            subprocess.run(
                ["pkill", "-f", "waydroid session start"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            time.sleep(1.5)
        except Exception:
            pass

        if not _is_session_running():
            return

        # Only if still wedged after 12s, restart waydroid-container (passwordless via Polkit rule if installed)
        logger.warning("Wedged Waydroid session detected; restarting waydroid-container service...")
        for cmd in (
            ["systemctl", "restart", "waydroid-container"],
            ["sudo", "-n", "systemctl", "restart", "waydroid-container"],
            ["pkexec", "systemctl", "restart", "waydroid-container"],
        ):
            try:
                res = subprocess.run(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=25 if cmd[0] == "pkexec" else 8,
                )
                if res.returncode == 0:
                    time.sleep(1.5)
                    return
            except Exception as e:
                logger.debug(f"Restart attempt {cmd[0]} failed: {e}")

    def purge_host_desktop_entries(self) -> None:
        """Keep Android apps completely isolated from any Linux DE application menu."""
        user_apps = os.path.expanduser("~/.local/share/applications")
        os.makedirs(user_apps, exist_ok=True)
        for pattern in ("waydroid.*.desktop", "Waydroid.desktop"):
            for path in glob.glob(os.path.join(user_apps, pattern)):
                try:
                    os.remove(path)
                except Exception:
                    pass
        hidden_entries = {
            "Waydroid.desktop": "Waydroid",
            "waydroid.app.install.desktop": "Install in Waydroid",
            "waydroid.market.desktop": "Waydroid Market",
        }
        for sys_name, display_name in hidden_entries.items():
            if os.path.exists(os.path.join("/usr/share/applications", sys_name)):
                try:
                    with open(os.path.join(user_apps, sys_name), "w", encoding="utf-8") as f:
                        f.write(
                            "[Desktop Entry]\n"
                            "Type=Application\n"
                            f"Name={display_name}\n"
                            "Hidden=true\n"
                            "NoDisplay=true\n"
                        )
                except Exception:
                    pass
        if shutil.which("update-desktop-database"):
            try:
                subprocess.run(
                    ["update-desktop-database", "-q", user_apps],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
            except Exception:
                pass

    def ensure_adb_key_authorized(self) -> bool:
        """Ensure ~/.android/adbkey.pub exists and is appended to writable Waydroid adb_keys."""
        adb_dir = os.path.expanduser("~/.android")
        adb_priv = os.path.join(adb_dir, "adbkey")
        adb_pub_path = os.path.join(adb_dir, "adbkey.pub")
        os.makedirs(adb_dir, exist_ok=True)
        if not os.path.exists(adb_pub_path):
            adb_bin = shutil.which("adb")
            if adb_bin:
                try:
                    subprocess.run([adb_bin, "start-server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
                    if not os.path.exists(adb_pub_path):
                        subprocess.run([adb_bin, "keygen", adb_priv], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
                except Exception:
                    pass
        if not os.path.isfile(adb_pub_path):
            return False
        try:
            with open(adb_pub_path, "r", encoding="utf-8") as f:
                pub_key = f.read().strip()
        except OSError:
            return False
        if not pub_key:
            return False

        updated = False
        for data_dir in (
            os.path.join(ISOLATED_XDG_DATA_HOME, "waydroid", "data"),
            os.path.expanduser("~/.local/share/waydroid/data"),
        ):
            adb_keys_dir = os.path.join(data_dir, "misc", "adb")
            if not os.path.isdir(adb_keys_dir):
                continue
            keys_file = os.path.join(adb_keys_dir, "adb_keys")
            try:
                existing = []
                if os.path.isfile(keys_file):
                    with open(keys_file, "r", encoding="utf-8", errors="ignore") as f:
                        existing = [line.strip() for line in f if line.strip()]
                if pub_key not in existing:
                    with open(keys_file, "a", encoding="utf-8") as f:
                        f.write(pub_key + "\n")
                    os.chmod(keys_file, 0o640)
                updated = True
            except (PermissionError, OSError):
                continue
        return updated

    def _isolated_env(self, wayland_display: str) -> Dict[str, str]:
        os.makedirs(os.path.join(ISOLATED_XDG_DATA_HOME, "applications"), exist_ok=True)
        env = os.environ.copy()
        env["WAYLAND_DISPLAY"] = wayland_display
        env["XDG_DATA_HOME"] = ISOLATED_XDG_DATA_HOME
        return env

    def start_session(self, wayland_display: str = "waydroid-wayland") -> bool:
        """Start Waydroid session in background connected to the embedded compositor."""
        if not self.is_installed:
            logger.error("Cannot start: Waydroid is not installed")
            return False

        self._status = WaydroidStatus.STARTING
        self._notify()

        def _run():
            try:
                bin_path = self._waydroid_bin or "waydroid"
                # Ensure any lingering session is cleanly stopped and host menus stay isolated
                self.stop_session_sync()
                self.purge_host_desktop_entries()
                self.ensure_adb_key_authorized()

                env = self._isolated_env(wayland_display)

                # Ensure native touchscreen mode for mouse clicks & gaming apps (Free Fire, PUBG)
                self.set_prop("persist.waydroid.fake_touch", "*")

                # Default to 720p @ 240 DPI only if no width/height prop is configured yet
                if not self.get_prop("persist.waydroid.width"):
                    self.set_prop("persist.waydroid.width", "1280")
                if not self.get_prop("persist.waydroid.height"):
                    self.set_prop("persist.waydroid.height", "720")
                if not self.get_prop("ro.sf.lcd_density"):
                    self.set_prop("ro.sf.lcd_density", "240")

                # Start session
                subprocess.Popen([bin_path, "session", "start"], env=env)

                # Wait until both Session and Container are RUNNING (up to 10s)
                deadline = time.time() + 10.0
                while time.time() < deadline:
                    try:
                        res = subprocess.run(
                            [bin_path, "status"],
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,
                            text=True,
                            timeout=3,
                        )
                        out = res.stdout + res.stderr
                        if "Session:\tRUNNING" in out and "Container:\tRUNNING" in out:
                            break
                    except Exception:
                        pass
                    time.sleep(0.5)

                # Show full UI inside embedded compositor
                subprocess.Popen([bin_path, "show-full-ui"], env=env)
                time.sleep(1.5)
                self.purge_host_desktop_entries()
                self.refresh_status()
            except Exception as e:
                logger.error(f"Failed to start session: {e}")
                self._status = WaydroidStatus.ERROR
                self._session_info = {"error": str(e)}
                self._notify()

        t = threading.Thread(target=_run, daemon=True)
        t.start()
        return True

    def stop_session(self) -> bool:
        """Stop Waydroid session safely."""
        self._status = WaydroidStatus.STOPPING
        self._notify()

        def _run():
            try:
                cmd = [self._waydroid_bin or "waydroid", "session", "stop"]
                subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
                time.sleep(1)
                self.purge_host_desktop_entries()
                self.refresh_status()
            except Exception as e:
                logger.error(f"Failed to stop session: {e}")
                self.refresh_status()

        t = threading.Thread(target=_run, daemon=True)
        t.start()
        return True

    def restart_session(self, wayland_display: str = "waydroid-wayland") -> bool:
        """Restart Waydroid session."""
        def _run():
            self.stop_session()
            time.sleep(2)
            self.start_session(wayland_display=wayland_display)

        t = threading.Thread(target=_run, daemon=True)
        t.start()
        return True

    def show_full_ui(self, wayland_display: str = "waydroid-wayland") -> bool:
        """Present full Android UI window connected to embedded compositor."""
        try:
            cmd = [self._waydroid_bin or "waydroid", "show-full-ui"]
            env = self._isolated_env(wayland_display)
            subprocess.Popen(cmd, env=env)
            return True
        except Exception as e:
            logger.error(f"Failed to show full UI: {e}")
            return False

    def launch_app(self, package_name: str, wayland_display: str = "waydroid-wayland") -> bool:
        """Launch an Android package via Waydroid inside embedded compositor."""
        if not package_name:
            return False
        try:
            cmd = [self._waydroid_bin or "waydroid", "app", "launch", package_name]
            env = self._isolated_env(wayland_display)
            subprocess.Popen(cmd, env=env)
            return True
        except Exception as e:
            logger.error(f"Failed to launch app {package_name}: {e}")
            return False

    def get_prop(self, key: str) -> str:
        """Query property via waydroid prop get."""
        try:
            cmd = [self._waydroid_bin or "waydroid", "prop", "get", key]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            if res.returncode == 0:
                return res.stdout.strip()
        except Exception as e:
            logger.debug(f"Failed to get prop {key}: {e}")
        return ""

    def set_prop(self, key: str, value: str) -> bool:
        """Set property via waydroid prop set."""
        try:
            cmd = [self._waydroid_bin or "waydroid", "prop", "set", key, str(value)]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            return res.returncode == 0
        except Exception as e:
            logger.error(f"Failed to set prop {key}={value}: {e}")
            return False

    def list_apps(self) -> list[Dict[str, str]]:
        """Query installed apps via waydroid app list."""
        apps = []
        try:
            cmd = [self._waydroid_bin or "waydroid", "app", "list"]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=8)
            current_app: Dict[str, str] = {}
            for line in res.stdout.splitlines():
                line = line.strip()
                if line.startswith("Name:"):
                    if current_app.get("packageName"):
                        apps.append(current_app)
                    current_app = {"name": line.split(":", 1)[1].strip()}
                elif line.startswith("packageName:"):
                    current_app["packageName"] = line.split(":", 1)[1].strip()
            if current_app.get("packageName"):
                apps.append(current_app)
        except Exception as e:
            logger.debug(f"Error reading apps from waydroid app list: {e}")
        return apps

    def start_polling(self, interval_seconds: float = 3.0):
        """Start periodic status polling in background thread."""
        if self._monitor_thread and self._monitor_thread.is_alive():
            return

        self._stop_monitor.clear()

        def _poll():
            while not self._stop_monitor.is_set():
                self.refresh_status()
                self._stop_monitor.wait(interval_seconds)

        self._monitor_thread = threading.Thread(target=_poll, daemon=True)
        self._monitor_thread.start()

    def stop_polling(self):
        self._stop_monitor.set()
