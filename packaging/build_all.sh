#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

chmod +x "${ROOT_DIR}/packaging/debian/build_deb.sh" \
         "${ROOT_DIR}/packaging/fedora/build_rpm.sh" \
         "${ROOT_DIR}/packaging/appimage/build_appimage.sh"

echo "=== 1. Debian (.deb) ==="
bash "${ROOT_DIR}/packaging/debian/build_deb.sh"

echo "=== 2. AppImage (.AppImage) ==="
bash "${ROOT_DIR}/packaging/appimage/build_appimage.sh"

echo "=== 3. Fedora (.rpm) ==="
if command -v rpmbuild >/dev/null 2>&1; then
    bash "${ROOT_DIR}/packaging/fedora/build_rpm.sh"
else
    echo "[SKIP] rpmbuild not installed on this machine; run packaging/fedora/build_rpm.sh on Fedora or after installing rpm."
fi
