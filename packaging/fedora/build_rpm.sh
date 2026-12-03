#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DIST_DIR="${ROOT_DIR}/dist"
RPM_TOP="${DIST_DIR}/rpmbuild"

if ! command -v rpmbuild >/dev/null 2>&1; then
    echo "[ERROR] rpmbuild not found. Install 'rpm-build' (Fedora) or 'rpm' (Debian/Ubuntu) to build the .rpm package." >&2
    exit 1
fi

rm -rf "${RPM_TOP}"
mkdir -p "${RPM_TOP}"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}

cp -a "${ROOT_DIR}/waydroid_gaming" "${RPM_TOP}/SOURCES/"
cp -a "${ROOT_DIR}/packaging" "${RPM_TOP}/SOURCES/"
cp -f "${ROOT_DIR}/LICENSE" "${RPM_TOP}/SOURCES/"
cp -f "${ROOT_DIR}/THIRD_PARTY_LICENSES.md" "${RPM_TOP}/SOURCES/"
cp -f "${ROOT_DIR}/packaging/fedora/waydroid-gaming.spec" "${RPM_TOP}/SPECS/"

rpmbuild --define "_topdir ${RPM_TOP}" -bb "${RPM_TOP}/SPECS/waydroid-gaming.spec"
find "${RPM_TOP}/RPMS" -name "*.rpm" -exec cp -f {} "${DIST_DIR}/" \;
rm -rf "${RPM_TOP}"
echo "Built RPM package in ${DIST_DIR}/"
