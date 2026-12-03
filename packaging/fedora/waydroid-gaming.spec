Name:           waydroid-gaming
Version:        1.0.0
Release:        1%{?dist}
Summary:        Native Linux Android Gaming Emulator powered by Waydroid

License:        GPL-3.0-or-later
URL:            https://www.benjaminduarte.lat
BuildArch:      noarch

Requires:       python3 >= 3.10
Requires:       python3-pyqt6
Requires:       qt6-qtwayland
Requires:       python3-psutil
Requires:       android-tools
Requires:       waydroid
Requires:       libX11
Requires:       polkit

%description
Native Linux Android gaming platform built over Waydroid and Qt6 WaylandCompositor,
featuring scrcpy-backed Keymapper, Shooter Mode (AIM), native APK installer,
16:9 gaming window, and complete Linux desktop menu isolation.

%prep
# Uses direct source tree staged by build_rpm.sh

%install
rm -rf %{buildroot}
mkdir -p %{buildroot}/usr/bin
mkdir -p %{buildroot}/usr/share/waydroid-gaming
mkdir -p %{buildroot}/usr/share/applications
mkdir -p %{buildroot}/usr/share/icons/hicolor/256x256/apps
mkdir -p %{buildroot}/usr/share/polkit-1/rules.d

cp -a %{_sourcedir}/waydroid_gaming %{buildroot}/usr/share/waydroid-gaming/
find %{buildroot}/usr/share/waydroid-gaming -type d -name "__pycache__" -exec rm -rf {} +
cp -f %{_sourcedir}/LICENSE %{buildroot}/usr/share/waydroid-gaming/
cp -f %{_sourcedir}/THIRD_PARTY_LICENSES.md %{buildroot}/usr/share/waydroid-gaming/

cat > %{buildroot}/usr/bin/waydroid-gaming <<'EOF'
#!/usr/bin/env bash
set -e
export PYTHONPATH="/usr/share/waydroid-gaming${PYTHONPATH:+:$PYTHONPATH}"
export QT_QPA_PLATFORMTHEME="${QT_QPA_PLATFORMTHEME:-generic}"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
export QT_XCB_GL_INTEGRATION="${QT_XCB_GL_INTEGRATION:-xcb_egl}"
exec python3 -m waydroid_gaming.app "$@"
EOF
chmod 0755 %{buildroot}/usr/bin/waydroid-gaming

cp -f %{_sourcedir}/packaging/common/waydroid-gaming.desktop %{buildroot}/usr/share/applications/waydroid-gaming.desktop
cp -f %{_sourcedir}/waydroid_gaming/ui/assets/waydroid-gaming.png %{buildroot}/usr/share/icons/hicolor/256x256/apps/waydroid-gaming.png
cp -f %{_sourcedir}/packaging/common/50-waydroid-gaming.rules %{buildroot}/usr/share/polkit-1/rules.d/50-waydroid-gaming.rules

%post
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

%postun
if [ "$1" -eq 0 ]; then
    if [ -f /usr/local/share/applications/Waydroid.desktop ] && \
       grep -q '^X-Waydroid-Gaming-Override=true$' /usr/local/share/applications/Waydroid.desktop; then
        rm -f /usr/local/share/applications/Waydroid.desktop
        if command -v update-desktop-database >/dev/null 2>&1; then
            update-desktop-database -q /usr/local/share/applications || true
        fi
    fi
fi

%files
%license /usr/share/waydroid-gaming/LICENSE
/usr/bin/waydroid-gaming
/usr/share/waydroid-gaming
/usr/share/applications/waydroid-gaming.desktop
/usr/share/icons/hicolor/256x256/apps/waydroid-gaming.png
/usr/share/polkit-1/rules.d/50-waydroid-gaming.rules
