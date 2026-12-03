#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DIST_DIR="${ROOT_DIR}/dist"
APPDIR="${DIST_DIR}/Waydroid_Gaming.AppDir"
APPIMAGE_OUT="${DIST_DIR}/Waydroid_Gaming-x86_64.AppImage"

rm -rf "${APPDIR}"
mkdir -p "${APPDIR}/usr/bin"
mkdir -p "${APPDIR}/usr/share/waydroid-gaming"
mkdir -p "${APPDIR}/usr/share/icons/hicolor/256x256/apps"

cp -a "${ROOT_DIR}/waydroid_gaming" "${APPDIR}/usr/share/waydroid-gaming/"
find "${APPDIR}/usr/share/waydroid-gaming" -type d -name "__pycache__" -exec rm -rf {} +
cp -f "${ROOT_DIR}/LICENSE" "${APPDIR}/usr/share/waydroid-gaming/"
cp -f "${ROOT_DIR}/THIRD_PARTY_LICENSES.md" "${APPDIR}/usr/share/waydroid-gaming/"

cat > "${APPDIR}/AppRun" <<'EOF'
#!/usr/bin/env bash
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="${HERE}/usr/share/waydroid-gaming${PYTHONPATH:+:$PYTHONPATH}"
export QT_QPA_PLATFORMTHEME="${QT_QPA_PLATFORMTHEME:-generic}"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
export QT_XCB_GL_INTEGRATION="${QT_XCB_GL_INTEGRATION:-xcb_egl}"
exec python3 -m waydroid_gaming.app "$@"
EOF
chmod 0755 "${APPDIR}/AppRun"

cat > "${APPDIR}/waydroid-gaming.desktop" <<'EOF'
[Desktop Entry]
Name=Waydroid Gaming
Comment=Native Linux Android Gaming Emulator powered by Waydroid
Exec=AppRun
Icon=waydroid-gaming
Terminal=false
Type=Application
Categories=Game;Emulator;
EOF

cp -f "${ROOT_DIR}/waydroid_gaming/ui/assets/waydroid-gaming.png" "${APPDIR}/waydroid-gaming.png"
cp -f "${ROOT_DIR}/waydroid_gaming/ui/assets/waydroid-gaming.png" "${APPDIR}/usr/share/icons/hicolor/256x256/apps/waydroid-gaming.png"
cp -f "${ROOT_DIR}/waydroid_gaming/ui/assets/waydroid-gaming.png" "${APPDIR}/.DirIcon"

TOOL=""
if command -v appimagetool >/dev/null 2>&1; then
    TOOL="appimagetool"
elif [ -x "${DIST_DIR}/appimagetool-x86_64.AppImage" ]; then
    TOOL="${DIST_DIR}/appimagetool-x86_64.AppImage"
fi

if [ -z "${TOOL}" ]; then
    echo "appimagetool not installed locally; attempting download..."
    if command -v curl >/dev/null 2>&1; then
        curl -fL --retry 2 -o "${DIST_DIR}/appimagetool-x86_64.AppImage" \
            "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage" || true
        if [ -s "${DIST_DIR}/appimagetool-x86_64.AppImage" ]; then
            chmod +x "${DIST_DIR}/appimagetool-x86_64.AppImage"
            TOOL="${DIST_DIR}/appimagetool-x86_64.AppImage"
        else
            rm -f "${DIST_DIR}/appimagetool-x86_64.AppImage"
        fi
    fi
fi

if [ -n "${TOOL}" ]; then
    ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "${TOOL}" "${APPDIR}" "${APPIMAGE_OUT}"
    chmod +x "${APPIMAGE_OUT}"
    rm -rf "${APPDIR}" "${DIST_DIR}/appimagetool-x86_64.AppImage"
    echo "Built AppImage: ${APPIMAGE_OUT}"
else
    echo "AppDir staged at ${APPDIR}. Install 'appimagetool' and run: ARCH=x86_64 appimagetool '${APPDIR}' '${APPIMAGE_OUT}'"
    exit 0
fi
