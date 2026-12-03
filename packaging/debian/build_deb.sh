#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DIST_DIR="${ROOT_DIR}/dist"
STAGE_DIR="${ROOT_DIR}/dist/deb_stage"
PKG_NAME="waydroid-gaming"
VERSION="1.0.0"

rm -rf "${STAGE_DIR}"
mkdir -p "${STAGE_DIR}/DEBIAN"
mkdir -p "${STAGE_DIR}/usr/bin"
mkdir -p "${STAGE_DIR}/usr/share/${PKG_NAME}"
mkdir -p "${STAGE_DIR}/usr/share/applications"
mkdir -p "${STAGE_DIR}/usr/share/icons/hicolor/256x256/apps"
mkdir -p "${STAGE_DIR}/usr/share/polkit-1/rules.d"

cp -a "${ROOT_DIR}/waydroid_gaming" "${STAGE_DIR}/usr/share/${PKG_NAME}/"
find "${STAGE_DIR}/usr/share/${PKG_NAME}" -type d -name "__pycache__" -exec rm -rf {} +
cp -f "${ROOT_DIR}/LICENSE" "${STAGE_DIR}/usr/share/${PKG_NAME}/"
cp -f "${ROOT_DIR}/THIRD_PARTY_LICENSES.md" "${STAGE_DIR}/usr/share/${PKG_NAME}/"

cat > "${STAGE_DIR}/usr/bin/${PKG_NAME}" <<'EOF'
#!/usr/bin/env bash
set -e
export PYTHONPATH="/usr/share/waydroid-gaming${PYTHONPATH:+:$PYTHONPATH}"
export QT_QPA_PLATFORMTHEME="${QT_QPA_PLATFORMTHEME:-generic}"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
export QT_XCB_GL_INTEGRATION="${QT_XCB_GL_INTEGRATION:-xcb_egl}"
exec python3 -m waydroid_gaming.app "$@"
EOF
chmod 0755 "${STAGE_DIR}/usr/bin/${PKG_NAME}"

cp -f "${ROOT_DIR}/packaging/common/waydroid-gaming.desktop" "${STAGE_DIR}/usr/share/applications/waydroid-gaming.desktop"
cp -f "${ROOT_DIR}/waydroid_gaming/ui/assets/waydroid-gaming.png" "${STAGE_DIR}/usr/share/icons/hicolor/256x256/apps/waydroid-gaming.png"
cp -f "${ROOT_DIR}/packaging/common/50-waydroid-gaming.rules" "${STAGE_DIR}/usr/share/polkit-1/rules.d/50-waydroid-gaming.rules"

cat > "${STAGE_DIR}/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: games
Priority: optional
Architecture: all
Maintainer: Benjamin Duarte <https://www.benjaminduarte.lat>
Homepage: https://www.benjaminduarte.lat
Depends: python3 (>= 3.10), python3-pyqt6, python3-pyqt6.qtquick, qml6-module-qtwayland-compositor, qml6-module-qtquick-controls, qml6-module-qtquick-layouts, qml6-module-qtquick-window, python3-psutil, adb, waydroid, libx11-6, policykit-1 | polkitd
Description: Native Linux Android Gaming Emulator powered by Waydroid
 Clean 16:9 Android gaming client wrapping Waydroid inside Qt6 WaylandCompositor
 with scrcpy-based Keymapper, Shooter Mode (AIM), APK installer, and full Linux
 application menu isolation.
EOF

cat > "${STAGE_DIR}/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
mkdir -p /usr/local/share/applications
cat > /usr/local/share/applications/Waydroid.desktop <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Waydroid
Hidden=true
NoDisplay=true
X-Waydroid-Gaming-Override=true
DESKTOP
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t /usr/share/icons/hicolor || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/local/share/applications || true
    update-desktop-database -q /usr/share/applications || true
fi
exit 0
EOF
chmod 0755 "${STAGE_DIR}/DEBIAN/postinst"

cat > "${STAGE_DIR}/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
case "$1" in
    remove|purge)
        if [ -f /usr/local/share/applications/Waydroid.desktop ] && \
           grep -q '^X-Waydroid-Gaming-Override=true$' /usr/local/share/applications/Waydroid.desktop; then
            rm -f /usr/local/share/applications/Waydroid.desktop
            if command -v update-desktop-database >/dev/null 2>&1; then
                update-desktop-database -q /usr/local/share/applications || true
            fi
        fi
        ;;
esac
exit 0
EOF
chmod 0755 "${STAGE_DIR}/DEBIAN/postrm"

OUT_DEB="${DIST_DIR}/${PKG_NAME}_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group "${STAGE_DIR}" "${OUT_DEB}"
rm -rf "${STAGE_DIR}"
echo "Built Debian package: ${OUT_DEB}"
