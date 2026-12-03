import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtWayland.Compositor
import QtWayland.Compositor.XdgShell
import QtWayland.Compositor.WlShell

Item {
    id: root
    clip: true

    signal openInstallerClicked()

    property alias liveSurface: waylandItem.surface
    property bool hasActiveSurface: waylandItem.surface !== null
    property var activeToplevel: null
    property var activeWlShellSurface: null
    property int targetWidth: bridge.currentWidth
    property int targetHeight: bridge.currentHeight
    property int _frameCount: 0
    property int currentFps: 0

    Theme { id: theme }

    Connections {
        target: rootWindow
        function onFrameSwapped() {
            if (bridge.showFps) {
                root._frameCount++
            }
        }
    }

    Timer {
        id: fpsTimer
        interval: 1000
        running: bridge.showFps
        repeat: true
        onTriggered: {
            root.currentFps = root._frameCount
            root._frameCount = 0
        }
    }

    function configureWaylandClientSize() {
        var w = root.targetWidth
        var h = root.targetHeight
        if (root.activeToplevel) {
            root.activeToplevel.sendConfigure(Qt.size(w, h), [XdgToplevel.ActivatedState])
        } else if (root.activeWlShellSurface) {
            root.activeWlShellSurface.sendConfigure(Qt.size(w, h), WlShellSurface.NoneEdge)
        }
    }

    function normalizeQtKey(event) {
        if (event.key === Qt.Key_F1) return "F1"
        if (event.key === Qt.Key_F2) return "F2"
        if (event.key === Qt.Key_F3) return "F3"
        if (event.key === Qt.Key_F4) return "F4"
        if (event.key === Qt.Key_F5) return "F5"
        if (event.key === Qt.Key_F6) return "F6"
        if (event.key === Qt.Key_F7) return "F7"
        if (event.key === Qt.Key_F8) return "F8"
        if (event.key === Qt.Key_F9) return "F9"
        if (event.key === Qt.Key_F10) return "F10"
        if (event.key === Qt.Key_F12) return "F12"
        if (event.key === Qt.Key_Alt) return "ALT"
        if (event.key === Qt.Key_Space) return "SPACE"
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) return "ENTER"
        if (event.key === Qt.Key_Shift) return "SHIFT"
        if (event.key === Qt.Key_Control) return "CTRL"
        if (event.key === Qt.Key_Tab) return "TAB"
        if (event.key === Qt.Key_Escape) return "ESC"
        return event.text ? event.text.toUpperCase() : ""
    }

    // Nested Wayland Compositor Server
    // Creates /run/user/<uid>/waydroid-wayland for the Waydroid Android container
    WaylandCompositor {
        id: waylandComp
        socketName: "waydroid-wayland"

        WaylandOutput {
            id: waylandOutput
            sizeFollowsWindow: true
            window: rootWindow
        }

        XdgShell {
            id: xdgShell
            onToplevelCreated: (toplevel, xdgSurface) => {
                console.log("[Waydroid Gaming] Live Android XDG Toplevel attached:", toplevel, xdgSurface)
                root.activeToplevel = toplevel
                root.activeWlShellSurface = null
                waylandItem.surface = xdgSurface.surface
                root.configureWaylandClientSize()
                waylandItem.forceActiveFocus()
            }
        }

        WlShell {
            id: wlShell
            onWlShellSurfaceCreated: (shellSurface) => {
                console.log("[Waydroid Gaming] Live Android WlShell attached:", shellSurface)
                root.activeWlShellSurface = shellSurface
                root.activeToplevel = null
                waylandItem.surface = shellSurface.surface
                root.configureWaylandClientSize()
                waylandItem.forceActiveFocus()
            }
        }
    }

    // Live Waydroid Android SurfaceFlinger Display Item (Fixed resolution buffer scaled uniformly)
    WaylandQuickItem {
        id: waylandItem
        anchors.centerIn: parent
        scale: (implicitWidth > 0 && implicitHeight > 0) ? Math.min(root.width / implicitWidth, root.height / implicitHeight) : 1.0
        touchEventsEnabled: true
        inputEventsEnabled: !(bridge.keymapperActive && !bridge.keymapperEditMode && (bridge.shooterModeActive || bridge.keymapperConnected))
        focusOnClick: !(bridge.keymapperActive && !bridge.keymapperEditMode)
        focus: true
        visible: surface !== null

        onSurfaceChanged: {
            if (surface) {
                console.log("[Waydroid Gaming] Android Surface is active in viewport.")
                root.configureWaylandClientSize()
                waylandItem.forceActiveFocus()
            }
        }
    }

    // FPS Counter Pill (top-left, completely independent of Keymapper)
    Rectangle {
        visible: bridge.showFps
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.margins: 10
        width: fpsTxt.implicitWidth + 16
        height: 24
        radius: 6
        color: "#cc0b0e18"
        border.color: theme.cyan
        border.width: 1
        z: 60

        Text {
            id: fpsTxt
            anchors.centerIn: parent
            text: root.currentFps + " FPS"
            font.pixelSize: 11
            font.bold: true
            color: theme.cyan
        }
    }

    // Native Keymapper Overlay (Play capture + Visual Editor inside main window)
    Item {
        id: keymapperOverlay
        anchors.fill: parent
        z: 50
        visible: bridge.keymapperActive || bridge.keymapperEditMode
        focus: bridge.keymapperActive && !bridge.keymapperEditMode
        property int rebindingTapIndex: -1
        property bool rebindingAimKey: false

        onVisibleChanged: {
            if (visible && bridge.keymapperActive && !bridge.keymapperEditMode) {
                keymapperOverlay.forceActiveFocus()
            }
            if (!bridge.keymapperEditMode) {
                rebindingTapIndex = -1
                rebindingAimKey = false
            }
        }

        onActiveFocusChanged: {
            if (!activeFocus && bridge.keymapperActive) {
                bridge.releaseAllKeymapperTouches()
            }
        }

        Keys.onPressed: (event) => {
            if (bridge.keymapperEditMode && keymapperOverlay.rebindingAimKey && !event.isAutoRepeat) {
                var ak = root.normalizeQtKey(event)
                if (ak === "ESC") {
                    keymapperOverlay.rebindingAimKey = false
                    event.accepted = true
                    return
                }
                if (ak.length > 0) {
                    bridge.rebindAimToggleKey(ak)
                    keymapperOverlay.rebindingAimKey = false
                    event.accepted = true
                    return
                }
            }
            if (bridge.keymapperEditMode && keymapperOverlay.rebindingTapIndex >= 0 && !event.isAutoRepeat) {
                var rk = root.normalizeQtKey(event)
                if (rk === "ESC") {
                    keymapperOverlay.rebindingTapIndex = -1
                    event.accepted = true
                    return
                }
                if (rk.length > 0) {
                    bridge.rebindKeymapTap(keymapperOverlay.rebindingTapIndex, rk)
                    keymapperOverlay.rebindingTapIndex = -1
                    event.accepted = true
                    return
                }
            }
        }

        // Dual-mode MouseArea: Shooter Mode (camera pan + LMB/RMB) or Normal Mouse Passthrough via scrcpy PointerId.MOUSE
        MouseArea {
            id: keymapperMouseArea
            anchors.fill: parent
            enabled: bridge.keymapperActive && !bridge.keymapperEditMode && (bridge.shooterModeActive || bridge.keymapperConnected)
            visible: enabled
            hoverEnabled: true
            cursorShape: bridge.shooterModeActive ? Qt.BlankCursor : Qt.ArrowCursor
            acceptedButtons: Qt.AllButtons

            property real lastX: -1
            property real lastY: -1
            property bool expectingWarp: false
            property double warpTime: 0
            property bool _prevShooter: false

            function mouseButtonName(btn) {
                if (btn === Qt.MiddleButton) return "MOUSE_MIDDLE"
                if (btn === Qt.BackButton) return "MOUSE_4"
                if (btn === Qt.ForwardButton) return "MOUSE_5"
                if (btn === Qt.LeftButton) return "MOUSE_LEFT"
                if (btn === Qt.RightButton) return "MOUSE_RIGHT"
                return ""
            }

            function aimCenterLocal() {
                var aim = bridge.keymapperProfile.aim_shooter
                var ax = (aim ? aim.center_x_percent : 0.65) * width
                var ay = (aim ? aim.center_y_percent : 0.50) * height
                return { x: ax, y: ay }
            }

            function warpToAimCenter() {
                if (width <= 0 || height <= 0) return
                var c = aimCenterLocal()
                expectingWarp = true
                warpTime = Date.now()
                var pt = keymapperMouseArea.mapToGlobal(c.x, c.y)
                var aim = bridge.keymapperProfile.aim_shooter
                var halfW = ((aim && aim.box_width_percent) ? aim.box_width_percent : 0.18) * width / 2
                var halfH = ((aim && aim.box_height_percent) ? aim.box_height_percent : 0.22) * height / 2
                bridge.setAimScreenRegion(pt.x, pt.y, halfW, halfH)
                bridge.warpCursorTo(pt.x, pt.y)
            }

            function syncAimAnchor() {
                if (width <= 0 || height <= 0) return
                var c = aimCenterLocal()
                var pt = keymapperMouseArea.mapToGlobal(c.x, c.y)
                var aim = bridge.keymapperProfile.aim_shooter
                var halfW = ((aim && aim.box_width_percent) ? aim.box_width_percent : 0.18) * width / 2
                var halfH = ((aim && aim.box_height_percent) ? aim.box_height_percent : 0.22) * height / 2
                bridge.setAimScreenRegion(pt.x, pt.y, halfW, halfH)
            }

            onWidthChanged: syncAimAnchor()
            onHeightChanged: syncAimAnchor()

            Connections {
                target: rootWindow
                function onXChanged() { keymapperMouseArea.syncAimAnchor() }
                function onYChanged() { keymapperMouseArea.syncAimAnchor() }
            }

            Connections {
                target: bridge
                function onKeymapperChanged() {
                    keymapperMouseArea.syncAimAnchor()
                    var nowShooter = bridge.keymapperActive && !bridge.keymapperEditMode && bridge.shooterModeActive
                    if (nowShooter !== keymapperMouseArea._prevShooter) {
                        keymapperMouseArea._prevShooter = nowShooter
                        if (bridge.keymapperActive && !bridge.keymapperEditMode && bridge.keymapperProfile.aim_shooter) {
                            keymapperMouseArea.warpToAimCenter()
                        }
                    }
                }
            }

            onEntered: {
                syncAimAnchor()
                lastX = mouseX
                lastY = mouseY
            }
            onExited: {
                if (bridge.shooterModeActive && !bridge.rawMouseActive) {
                    warpToAimCenter()
                } else {
                    lastX = -1
                    lastY = -1
                }
            }
            onPositionChanged: (mouse) => {
                if (bridge.shooterModeActive) {
                    if (bridge.rawMouseActive) {
                        return
                    }
                    var c = aimCenterLocal()
                    if (expectingWarp) {
                        if (Math.abs(mouse.x - c.x) <= 35 && Math.abs(mouse.y - c.y) <= 35) {
                            expectingWarp = false
                            lastX = mouse.x
                            lastY = mouse.y
                            return
                        }
                        if (Date.now() - warpTime > 80) {
                            expectingWarp = false
                        }
                    }
                    if (lastX < 0 || lastY < 0) {
                        lastX = mouse.x
                        lastY = mouse.y
                        return
                    }
                    var dx = mouse.x - lastX
                    var dy = mouse.y - lastY
                    lastX = mouse.x
                    lastY = mouse.y
                    if (Math.abs(dx) > width * 0.40 || Math.abs(dy) > height * 0.40) {
                        return
                    }
                    if ((dx !== 0 || dy !== 0) && !bridge.evdevMouseActive) {
                        bridge.onKeymapperMouseDelta(dx, dy)
                    }
                    if (!expectingWarp && (mouse.x < width * 0.15 || mouse.x > width * 0.85 || mouse.y < height * 0.15 || mouse.y > height * 0.85)) {
                        warpToAimCenter()
                    }
                } else if (pressedButtons & Qt.LeftButton) {
                    bridge.onKeymapperMousePassthrough("move", mouse.x / Math.max(1, width), mouse.y / Math.max(1, height))
                }
            }
            onPressed: (mouse) => {
                var bname = mouseButtonName(mouse.button)
                var toggleKey = (bridge.keymapperProfile.aim_shooter && bridge.keymapperProfile.aim_shooter.toggle_key) ? bridge.keymapperProfile.aim_shooter.toggle_key.toUpperCase() : "F1"
                if (bname.length > 0 && bname === toggleKey && bridge.keymapperProfile.aim_shooter) {
                    // Toggle on release so Qt clears its implicit X11 pointer grab before XGrabPointer runs
                    return
                }
                if (mouse.button === Qt.MiddleButton || mouse.button === Qt.BackButton || mouse.button === Qt.ForwardButton) {
                    bridge.onKeymapperKey(bname, true)
                    return
                }
                if (bridge.shooterModeActive) {
                    if (mouse.button === Qt.LeftButton) bridge.onKeymapperMouseButton("MOUSE_LEFT", true)
                    else if (mouse.button === Qt.RightButton) bridge.onKeymapperMouseButton("MOUSE_RIGHT", true)
                } else if (mouse.button === Qt.LeftButton) {
                    bridge.onKeymapperMousePassthrough("down", mouse.x / Math.max(1, width), mouse.y / Math.max(1, height))
                }
            }
            onReleased: (mouse) => {
                var bname = mouseButtonName(mouse.button)
                var toggleKey = (bridge.keymapperProfile.aim_shooter && bridge.keymapperProfile.aim_shooter.toggle_key) ? bridge.keymapperProfile.aim_shooter.toggle_key.toUpperCase() : "F1"
                if (bname.length > 0 && bname === toggleKey && bridge.keymapperProfile.aim_shooter) {
                    bridge.toggleShooterMode()
                    return
                }
                if (mouse.button === Qt.MiddleButton || mouse.button === Qt.BackButton || mouse.button === Qt.ForwardButton) {
                    bridge.onKeymapperKey(bname, false)
                    return
                }
                if (bridge.shooterModeActive) {
                    if (mouse.button === Qt.LeftButton) bridge.onKeymapperMouseButton("MOUSE_LEFT", false)
                    else if (mouse.button === Qt.RightButton) bridge.onKeymapperMouseButton("MOUSE_RIGHT", false)
                } else if (mouse.button === Qt.LeftButton) {
                    bridge.onKeymapperMousePassthrough("up", mouse.x / Math.max(1, width), mouse.y / Math.max(1, height))
                }
            }

            // Fallback edge-continuation timer when OS cursor hits window/screen border without evdev
            Timer {
                id: edgePanTimer
                interval: 16
                repeat: true
                running: keymapperMouseArea.enabled && bridge.shooterModeActive && !bridge.evdevMouseActive && keymapperMouseArea.containsMouse
                onTriggered: {
                    var mx = keymapperMouseArea.mouseX
                    var my = keymapperMouseArea.mouseY
                    var w = keymapperMouseArea.width
                    var h = keymapperMouseArea.height
                    var edx = 0
                    var edy = 0
                    if (mx <= 4) edx = -8
                    else if (mx >= w - 5) edx = 8
                    if (my <= 4) edy = -8
                    else if (my >= h - 5) edy = 8
                    if (edx !== 0 || edy !== 0) {
                        bridge.onKeymapperMouseDelta(edx, edy)
                    }
                }
            }
        }

        // Non-interactive Keymap HUD Overlay for beginners (when enabled)
        Item {
            id: inGameHud
            anchors.fill: parent
            visible: bridge.keymapperActive && !bridge.keymapperEditMode && bridge.showKeymapHud
            enabled: false
            opacity: 0.48
            z: 40

            Rectangle {
                visible: bridge.keymapperProfile.wasd !== null && bridge.keymapperProfile.wasd !== undefined
                width: 82
                height: 82
                radius: 41
                color: "#331e293b"
                border.color: theme.accentGreen
                border.width: 1.5
                x: (bridge.keymapperProfile.wasd ? bridge.keymapperProfile.wasd.center_x_percent : 0.18) * parent.width - width / 2
                y: (bridge.keymapperProfile.wasd ? bridge.keymapperProfile.wasd.center_y_percent : 0.72) * parent.height - height / 2
                Text { anchors.centerIn: parent; text: "WASD"; font.pixelSize: 10; font.bold: true; color: "#ffffff" }
            }

            Rectangle {
                visible: bridge.keymapperProfile.aim_shooter !== null && bridge.keymapperProfile.aim_shooter !== undefined
                width: 52
                height: 52
                radius: 26
                color: "#3378350f"
                border.color: "#f59e0b"
                border.width: 1.5
                x: (bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.center_x_percent : 0.65) * parent.width - width / 2
                y: (bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.center_y_percent : 0.50) * parent.height - height / 2
                Text {
                    anchors.centerIn: parent
                    text: (bridge.keymapperProfile.aim_shooter && bridge.keymapperProfile.aim_shooter.toggle_key) ? bridge.keymapperProfile.aim_shooter.toggle_key : "F1"
                    font.pixelSize: 10
                    font.bold: true
                    color: "#fbbf24"
                }
            }

            Rectangle {
                visible: bridge.keymapperProfile.aim_shooter !== null && bridge.keymapperProfile.aim_shooter !== undefined && bridge.keymapperProfile.aim_shooter.fire_enabled
                width: 38
                height: 38
                radius: 19
                color: "#667f1d1d"
                border.color: "#f87171"
                border.width: 1.5
                x: (bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.fire_x_percent : 0.84) * parent.width - width / 2
                y: (bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.fire_y_percent : 0.78) * parent.height - height / 2
                Text { anchors.centerIn: parent; text: "LMB"; font.pixelSize: 9; font.bold: true; color: "#ffffff" }
            }

            Rectangle {
                visible: bridge.keymapperProfile.aim_shooter !== null && bridge.keymapperProfile.aim_shooter !== undefined && bridge.keymapperProfile.aim_shooter.ads_enabled
                width: 38
                height: 38
                radius: 19
                color: "#6678350f"
                border.color: "#fbbf24"
                border.width: 1.5
                x: (bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.ads_x_percent : 0.88) * parent.width - width / 2
                y: (bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.ads_y_percent : 0.55) * parent.height - height / 2
                Text { anchors.centerIn: parent; text: "RMB"; font.pixelSize: 9; font.bold: true; color: "#ffffff" }
            }

            Repeater {
                model: bridge.keymapperProfile.taps || []
                delegate: Rectangle {
                    width: 36
                    height: 36
                    radius: 18
                    color: "#661e40af"
                    border.color: theme.cyan
                    border.width: 1.5
                    x: modelData.x_percent * inGameHud.width - width / 2
                    y: modelData.y_percent * inGameHud.height - height / 2
                    Text { anchors.centerIn: parent; text: modelData.label || modelData.key; font.pixelSize: 9; font.bold: true; color: "#ffffff" }
                }
            }
        }

        // Visual Editor Mode
        Rectangle {
            anchors.fill: parent
            visible: bridge.keymapperEditMode
            color: "#33000000"

            // Floating compact toolbar
            Rectangle {
                id: editorBar
                anchors.top: parent.top
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.topMargin: 12
                height: 40
                width: editorRow.implicitWidth + 24
                radius: 8
                color: "#ee111522"
                border.color: theme.borderActive
                border.width: 1
                z: 10

                RowLayout {
                    id: editorRow
                    anchors.centerIn: parent
                    spacing: 8

                    ComboBox {
                        id: profileCombo
                        Layout.preferredWidth: 115
                        Layout.preferredHeight: 28
                        model: bridge.keymapperProfilesList
                        currentIndex: Math.max(0, model.indexOf(bridge.activeKeymapperProfile))
                        onActivated: bridge.selectKeymapperProfile(currentText)
                    }

                    Button {
                        text: bridge.trMap.newProfile || "+ Perfil"
                        Layout.preferredHeight: 28
                        background: Rectangle { color: theme.bgCard; border.color: theme.borderSubtle; radius: 4 }
                        contentItem: Text { text: parent.text; color: theme.cyan; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.createKeymapperProfile("")
                    }

                    Button {
                        text: bridge.trMap.renameProfile || "Renombrar"
                        Layout.preferredHeight: 28
                        background: Rectangle { color: theme.bgCard; border.color: theme.borderSubtle; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: {
                            keymapperOverlay.rebindingTapIndex = -1
                            keymapperOverlay.rebindingAimKey = false
                            renameProfileField.text = bridge.activeKeymapperProfile
                            renameProfileDialog.visible = true
                            renameProfileField.forceActiveFocus()
                            renameProfileField.selectAll()
                        }
                    }

                    Button {
                        text: bridge.trMap.deleteProfile || "Eliminar"
                        enabled: (bridge.keymapperProfilesList || []).length > 1
                        opacity: enabled ? 1.0 : 0.4
                        Layout.preferredHeight: 28
                        background: Rectangle { color: "#45121a"; border.color: theme.accentRed; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#fca5a5"; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.deleteKeymapperProfile(bridge.activeKeymapperProfile)
                    }

                    Button {
                        text: bridge.trMap.addKey || "+ Tecla"
                        Layout.preferredHeight: 28
                        background: Rectangle { color: theme.cyan; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#000000"; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.addKeymapTap("?", 0.5, 0.5)
                    }

                    Button {
                        text: bridge.keymapperProfile.wasd ? (bridge.trMap.wasdOn || "WASD: ON") : (bridge.trMap.wasdOff || "WASD: OFF")
                        Layout.preferredHeight: 28
                        background: Rectangle { color: bridge.keymapperProfile.wasd ? theme.accentGreen : theme.bgCard; border.color: theme.borderSubtle; radius: 4 }
                        contentItem: Text { text: parent.text; color: bridge.keymapperProfile.wasd ? "#000000" : "#ffffff"; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.toggleKeymapWasd()
                    }

                    Button {
                        text: bridge.keymapperProfile.aim_shooter ? (bridge.trMap.shooterOn || "Shooter: ON") : (bridge.trMap.shooterOff || "Shooter: OFF")
                        Layout.preferredHeight: 28
                        background: Rectangle { color: bridge.keymapperProfile.aim_shooter ? "#f59e0b" : theme.bgCard; border.color: theme.borderSubtle; radius: 4 }
                        contentItem: Text { text: parent.text; color: bridge.keymapperProfile.aim_shooter ? "#000000" : "#ffffff"; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.toggleKeymapShooter()
                    }

                    Button {
                        visible: bridge.keymapperProfile.aim_shooter !== null && bridge.keymapperProfile.aim_shooter !== undefined && !bridge.keymapperProfile.aim_shooter.fire_enabled
                        text: "+LMB"
                        Layout.preferredHeight: 28
                        background: Rectangle { color: "#7f1d1d"; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.setShooterFireEnabled(true)
                    }

                    Button {
                        visible: bridge.keymapperProfile.aim_shooter !== null && bridge.keymapperProfile.aim_shooter !== undefined && !bridge.keymapperProfile.aim_shooter.ads_enabled
                        text: "+RMB"
                        Layout.preferredHeight: 28
                        background: Rectangle { color: "#78350f"; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.setShooterAdsEnabled(true)
                    }

                    Button {
                        text: bridge.trMap.saveAndPlay || "Guardar y Jugar"
                        Layout.preferredHeight: 28
                        background: Rectangle { color: theme.neonBlue; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: {
                            bridge.toggleKeymapper()
                            keymapperOverlay.forceActiveFocus()
                        }
                    }

                    Button {
                        text: "✕"
                        Layout.preferredHeight: 28
                        background: Rectangle { color: "transparent" }
                        contentItem: Text { text: parent.text; color: theme.textMuted; font.bold: true }
                        onClicked: bridge.toggleKeymapperEditMode()
                    }
                }
            }

            // Compact X/Y Sensitivity Bar (0.0% to 100.0% in 0.1% steps)
            Rectangle {
                id: sensBar
                visible: bridge.keymapperProfile.aim_shooter !== null && bridge.keymapperProfile.aim_shooter !== undefined
                anchors.top: editorBar.bottom
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.topMargin: 6
                height: 36
                width: sensRow.implicitWidth + 24
                radius: 8
                color: "#ee111522"
                border.color: theme.borderSubtle
                border.width: 1
                z: 10

                readonly property real sx: bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.sensitivity_x_percent : 25.0
                readonly property real sy: bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.sensitivity_y_percent : 25.0

                RowLayout {
                    id: sensRow
                    anchors.centerIn: parent
                    spacing: 8

                    Text { text: bridge.trMap.sensX || "Sens X:"; font.pixelSize: 11; font.bold: true; color: theme.textSecondary }
                    Button {
                        text: "-0.1"
                        Layout.preferredHeight: 24
                        Layout.preferredWidth: 34
                        background: Rectangle { color: theme.bgCard; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.setAimSensitivity(Math.max(0.0, sensBar.sx - 0.1), sensBar.sy)
                    }
                    Slider {
                        id: sensXSlider
                        Layout.preferredWidth: 110
                        from: 0.0
                        to: 100.0
                        stepSize: 0.1
                        value: sensBar.sx
                        onMoved: bridge.setAimSensitivity(value, sensBar.sy)
                    }
                    Button {
                        text: "+0.1"
                        Layout.preferredHeight: 24
                        Layout.preferredWidth: 34
                        background: Rectangle { color: theme.bgCard; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.setAimSensitivity(Math.min(100.0, sensBar.sx + 0.1), sensBar.sy)
                    }
                    Text { text: sensBar.sx.toFixed(1) + "%"; font.pixelSize: 11; font.bold: true; color: "#fbbf24"; Layout.preferredWidth: 44 }

                    Rectangle { width: 1; height: 18; color: "#1f2438" }

                    Text { text: bridge.trMap.sensY || "Sens Y:"; font.pixelSize: 11; font.bold: true; color: theme.textSecondary }
                    Button {
                        text: "-0.1"
                        Layout.preferredHeight: 24
                        Layout.preferredWidth: 34
                        background: Rectangle { color: theme.bgCard; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.setAimSensitivity(sensBar.sx, Math.max(0.0, sensBar.sy - 0.1))
                    }
                    Slider {
                        id: sensYSlider
                        Layout.preferredWidth: 110
                        from: 0.0
                        to: 100.0
                        stepSize: 0.1
                        value: sensBar.sy
                        onMoved: bridge.setAimSensitivity(sensBar.sx, value)
                    }
                    Button {
                        text: "+0.1"
                        Layout.preferredHeight: 24
                        Layout.preferredWidth: 34
                        background: Rectangle { color: theme.bgCard; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: bridge.setAimSensitivity(sensBar.sx, Math.min(100.0, sensBar.sy + 0.1))
                    }
                    Text { text: sensBar.sy.toFixed(1) + "%"; font.pixelSize: 11; font.bold: true; color: "#fbbf24"; Layout.preferredWidth: 44 }

                    Rectangle { width: 1; height: 18; color: "#1f2438" }

                    Text { text: bridge.trMap.boxLabel || "Caja:"; font.pixelSize: 11; font.bold: true; color: theme.textSecondary }
                    Button {
                        text: "-"
                        Layout.preferredHeight: 24
                        Layout.preferredWidth: 24
                        background: Rectangle { color: theme.bgCard; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: {
                            var aim = bridge.keymapperProfile.aim_shooter
                            if (aim) bridge.updateKeymapShooterBox((aim.box_width_percent || 0.18) - 0.02, (aim.box_height_percent || 0.22) - 0.02)
                        }
                    }
                    Button {
                        text: "+"
                        Layout.preferredHeight: 24
                        Layout.preferredWidth: 24
                        background: Rectangle { color: theme.bgCard; radius: 4 }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 11; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: {
                            var aim = bridge.keymapperProfile.aim_shooter
                            if (aim) bridge.updateKeymapShooterBox((aim.box_width_percent || 0.18) + 0.02, (aim.box_height_percent || 0.22) + 0.02)
                        }
                    }
                }
            }

            // Rename Profile Modal
            Rectangle {
                id: renameProfileDialog
                anchors.fill: parent
                color: "#99000000"
                visible: false
                z: 30

                MouseArea { anchors.fill: parent }

                Rectangle {
                    width: 340
                    height: renameCol.implicitHeight + 32
                    anchors.centerIn: parent
                    radius: 8
                    color: "#111522"
                    border.color: theme.borderActive
                    border.width: 1

                    ColumnLayout {
                        id: renameCol
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 12

                        Text {
                            text: bridge.trMap.renameProfileTitle || "Renombrar perfil"
                            font.pixelSize: 14
                            font.bold: true
                            color: "#ffffff"
                        }

                        TextField {
                            id: renameProfileField
                            Layout.fillWidth: true
                            placeholderText: bridge.trMap.renameProfilePlaceholder || "Nuevo nombre del perfil"
                            color: "#ffffff"
                            selectionColor: theme.neonBlue
                            background: Rectangle {
                                color: "#0b0e18"
                                border.color: renameProfileField.activeFocus ? theme.cyan : theme.borderSubtle
                                border.width: 1
                                radius: 4
                            }
                            Keys.onEscapePressed: renameProfileDialog.visible = false
                            onAccepted: {
                                if (bridge.renameKeymapperProfile(bridge.activeKeymapperProfile, text)) {
                                    renameProfileDialog.visible = false
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Item { Layout.fillWidth: true }

                            Button {
                                text: bridge.trMap.cancel || "Cancelar"
                                Layout.preferredHeight: 30
                                background: Rectangle {
                                    color: parent.hovered ? "#1f2438" : "#0b0e18"
                                    border.color: theme.borderSubtle
                                    radius: 4
                                }
                                contentItem: Text {
                                    text: parent.text
                                    color: "#ffffff"
                                    font.pixelSize: 11
                                    font.bold: true
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                                onClicked: renameProfileDialog.visible = false
                            }

                            Button {
                                text: bridge.trMap.save || "Guardar"
                                Layout.preferredHeight: 30
                                background: Rectangle {
                                    color: parent.hovered ? "#3d7eff" : theme.neonBlue
                                    radius: 4
                                }
                                contentItem: Text {
                                    text: parent.text
                                    color: "#ffffff"
                                    font.pixelSize: 11
                                    font.bold: true
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                                onClicked: {
                                    if (bridge.renameKeymapperProfile(bridge.activeKeymapperProfile, renameProfileField.text)) {
                                        renameProfileDialog.visible = false
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // Mouse-button capture overlay when rebinding a tap button OR AIM suspend key in Editor Mode
            MouseArea {
                anchors.fill: parent
                z: 20
                visible: bridge.keymapperEditMode && (keymapperOverlay.rebindingTapIndex >= 0 || keymapperOverlay.rebindingAimKey)
                acceptedButtons: Qt.MiddleButton | Qt.BackButton | Qt.ForwardButton
                onPressed: (mouse) => {
                    var name = keymapperMouseArea.mouseButtonName(mouse.button)
                    if (name.length > 0) {
                        if (keymapperOverlay.rebindingAimKey) {
                            bridge.rebindAimToggleKey(name)
                            keymapperOverlay.rebindingAimKey = false
                        } else if (keymapperOverlay.rebindingTapIndex >= 0) {
                            bridge.rebindKeymapTap(keymapperOverlay.rebindingTapIndex, name)
                            keymapperOverlay.rebindingTapIndex = -1
                        }
                    }
                }
            }

            // Visible Shooter Mode Aim Bounding Box (each dragged edge/corner resizes ONLY that side, clamped to container)
            Rectangle {
                id: aimBoundingBox
                z: 1
                visible: bridge.keymapperProfile.aim_shooter !== null && bridge.keymapperProfile.aim_shooter !== undefined
                property bool resizing: false
                property real liveLeft: 0.56
                property real liveRight: 0.74
                property real liveTop: 0.39
                property real liveBottom: 0.61

                readonly property real profCx: bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.center_x_percent : 0.65
                readonly property real profCy: bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.center_y_percent : 0.50
                readonly property real profW: bridge.keymapperProfile.aim_shooter ? (bridge.keymapperProfile.aim_shooter.box_width_percent || 0.18) : 0.18
                readonly property real profH: bridge.keymapperProfile.aim_shooter ? (bridge.keymapperProfile.aim_shooter.box_height_percent || 0.22) : 0.22

                readonly property real effectiveLeft: resizing ? liveLeft : Math.max(0.0, profCx - profW / 2)
                readonly property real effectiveRight: resizing ? liveRight : Math.min(1.0, profCx + profW / 2)
                readonly property real effectiveTop: resizing ? liveTop : Math.max(0.0, profCy - profH / 2)
                readonly property real effectiveBottom: resizing ? liveBottom : Math.min(1.0, profCy + profH / 2)
                readonly property real effectiveW: Math.max(0.06, effectiveRight - effectiveLeft)
                readonly property real effectiveH: Math.max(0.06, effectiveBottom - effectiveTop)

                width: effectiveW * parent.width
                height: effectiveH * parent.height
                x: aimHandleMouse.drag.active ? (aimHandle.x + aimHandle.width / 2 - width / 2) : (effectiveLeft * parent.width)
                y: aimHandleMouse.drag.active ? (aimHandle.y + aimHandle.height / 2 - height / 2) : (effectiveTop * parent.height)
                color: resizing ? "#24f59e0b" : "#14f59e0b"
                border.color: resizing ? "#fbbf24" : "#88f59e0b"
                border.width: resizing ? 2 : 1
                radius: 8

                function beginResize() {
                    liveLeft = effectiveLeft
                    liveRight = effectiveRight
                    liveTop = effectiveTop
                    liveBottom = effectiveBottom
                    resizing = true
                }

                function applyResizeEdge(px, py, mode) {
                    var ox = Math.max(0.0, Math.min(1.0, px / Math.max(1, keymapperOverlay.width)))
                    var oy = Math.max(0.0, Math.min(1.0, py / Math.max(1, keymapperOverlay.height)))
                    if (mode.indexOf("L") >= 0) liveLeft = Math.min(liveRight - 0.06, ox)
                    if (mode.indexOf("R") >= 0) liveRight = Math.max(liveLeft + 0.06, ox)
                    if (mode.indexOf("T") >= 0) liveTop = Math.min(liveBottom - 0.06, oy)
                    if (mode.indexOf("B") >= 0) liveBottom = Math.max(liveTop + 0.06, oy)
                }

                function commitResize() {
                    resizing = false
                    var cx = (liveLeft + liveRight) / 2
                    var cy = (liveTop + liveBottom) / 2
                    var w = liveRight - liveLeft
                    var h = liveBottom - liveTop
                    bridge.updateKeymapShooterRect(cx, cy, w, h)
                }

                Text {
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    anchors.rightMargin: 12
                    anchors.bottomMargin: 6
                    text: Math.round(aimBoundingBox.effectiveW * 100) + "% x " + Math.round(aimBoundingBox.effectiveH * 100) + "%"
                    font.pixelSize: 9
                    font.bold: true
                    color: "#fbbf24"
                    opacity: aimBoundingBox.resizing ? 1.0 : 0.75
                }

                component AimResizeEdge: MouseArea {
                    property string mode: "L"
                    z: 2
                    onPressed: aimBoundingBox.beginResize()
                    onPositionChanged: (mouse) => {
                        if (!pressed) return
                        var pt = mapToItem(keymapperOverlay, mouse.x, mouse.y)
                        aimBoundingBox.applyResizeEdge(pt.x, pt.y, mode)
                    }
                    onReleased: aimBoundingBox.commitResize()
                }

                component AimResizeCorner: Rectangle {
                    property string mode: "TL"
                    property int cursorType: Qt.SizeFDiagCursor
                    z: 5
                    width: 10
                    height: 10
                    radius: 2
                    color: cornerMouse.containsMouse || cornerMouse.pressed ? "#ffffff" : "#f59e0b"
                    border.color: "#111522"
                    border.width: 1

                    MouseArea {
                        id: cornerMouse
                        anchors.fill: parent
                        anchors.margins: -3
                        hoverEnabled: true
                        cursorShape: parent.cursorType
                        onPressed: aimBoundingBox.beginResize()
                        onPositionChanged: (mouse) => {
                            if (!pressed) return
                            var pt = mapToItem(keymapperOverlay, mouse.x, mouse.y)
                            aimBoundingBox.applyResizeEdge(pt.x, pt.y, parent.mode)
                        }
                        onReleased: aimBoundingBox.commitResize()
                    }
                }

                // 4 independent edge drag strips
                AimResizeEdge {
                    mode: "L"
                    width: 10
                    anchors.left: parent.left
                    anchors.leftMargin: -4
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    cursorShape: Qt.SizeHorCursor
                }
                AimResizeEdge {
                    mode: "R"
                    width: 10
                    anchors.right: parent.right
                    anchors.rightMargin: -4
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    cursorShape: Qt.SizeHorCursor
                }
                AimResizeEdge {
                    mode: "T"
                    height: 10
                    anchors.top: parent.top
                    anchors.topMargin: -4
                    anchors.left: parent.left
                    anchors.right: parent.right
                    cursorShape: Qt.SizeVerCursor
                }
                AimResizeEdge {
                    mode: "B"
                    height: 10
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: -4
                    anchors.left: parent.left
                    anchors.right: parent.right
                    cursorShape: Qt.SizeVerCursor
                }

                // 4 independent corner handles
                AimResizeCorner {
                    mode: "TL"
                    anchors.left: parent.left
                    anchors.top: parent.top
                    anchors.leftMargin: -5
                    anchors.topMargin: -5
                    cursorType: Qt.SizeFDiagCursor
                }
                AimResizeCorner {
                    mode: "TR"
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.rightMargin: -5
                    anchors.topMargin: -5
                    cursorType: Qt.SizeBDiagCursor
                }
                AimResizeCorner {
                    mode: "BL"
                    anchors.left: parent.left
                    anchors.bottom: parent.bottom
                    anchors.leftMargin: -5
                    anchors.bottomMargin: -5
                    cursorType: Qt.SizeBDiagCursor
                }
                AimResizeCorner {
                    mode: "BR"
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    anchors.rightMargin: -5
                    anchors.bottomMargin: -5
                    cursorType: Qt.SizeFDiagCursor
                }
            }

            // Draggable Shooter Mode Aim Center widget (clamped so bounding box never exceeds container)
            Rectangle {
                id: aimHandle
                z: 2
                visible: bridge.keymapperProfile.aim_shooter !== null && bridge.keymapperProfile.aim_shooter !== undefined
                width: 68
                height: 68
                radius: 34
                color: keymapperOverlay.rebindingAimKey ? "#8878350f" : "#4478350f"
                border.color: keymapperOverlay.rebindingAimKey ? "#ffffff" : "#f59e0b"
                border.width: 2
                x: ((aimBoundingBox.resizing ? (aimBoundingBox.liveLeft + aimBoundingBox.liveRight) / 2 : aimBoundingBox.profCx) * parent.width) - width / 2
                y: ((aimBoundingBox.resizing ? (aimBoundingBox.liveTop + aimBoundingBox.liveBottom) / 2 : aimBoundingBox.profCy) * parent.height) - height / 2

                Text {
                    anchors.centerIn: parent
                    horizontalAlignment: Text.AlignHCenter
                    text: keymapperOverlay.rebindingAimKey
                          ? "AIM\n..."
                          : ("AIM\n" + ((bridge.keymapperProfile.aim_shooter && bridge.keymapperProfile.aim_shooter.toggle_key) ? bridge.keymapperProfile.aim_shooter.toggle_key : "F1"))
                    font.pixelSize: 11
                    font.bold: true
                    color: "#fbbf24"
                }

                MouseArea {
                    id: aimHandleMouse
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    drag.target: parent
                    drag.minimumX: Math.max(0, aimBoundingBox.profW * keymapperOverlay.width / 2 - parent.width / 2)
                    drag.maximumX: Math.min(keymapperOverlay.width - parent.width, keymapperOverlay.width - aimBoundingBox.profW * keymapperOverlay.width / 2 - parent.width / 2)
                    drag.minimumY: Math.max(0, aimBoundingBox.profH * keymapperOverlay.height / 2 - parent.height / 2)
                    drag.maximumY: Math.min(keymapperOverlay.height - parent.height, keymapperOverlay.height - aimBoundingBox.profH * keymapperOverlay.height / 2 - parent.height / 2)
                    cursorShape: Qt.OpenHandCursor
                    property bool dragged: false
                    onPressed: dragged = false
                    onPositionChanged: dragged = true
                    onClicked: (mouse) => {
                        if (mouse.button === Qt.RightButton) {
                            keymapperOverlay.rebindingAimKey = false
                            bridge.toggleKeymapShooter()
                        } else if (!dragged) {
                            keymapperOverlay.rebindingTapIndex = -1
                            keymapperOverlay.rebindingAimKey = !keymapperOverlay.rebindingAimKey
                            keymapperOverlay.forceActiveFocus()
                        }
                    }
                    onReleased: {
                        if (dragged) {
                            var cx = (aimHandle.x + aimHandle.width / 2) / Math.max(1, keymapperOverlay.width)
                            var cy = (aimHandle.y + aimHandle.height / 2) / Math.max(1, keymapperOverlay.height)
                            bridge.updateKeymapShooter(cx, cy)
                        }
                    }
                }
            }

            // Draggable Shooter Fire (LMB) widget (right-click to delete)
            Rectangle {
                id: fireHandle
                visible: bridge.keymapperProfile.aim_shooter !== null && bridge.keymapperProfile.aim_shooter !== undefined && bridge.keymapperProfile.aim_shooter.fire_enabled
                width: 48
                height: 48
                radius: 24
                color: "#cc7f1d1d"
                border.color: "#f87171"
                border.width: 2
                x: (bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.fire_x_percent : 0.84) * parent.width - width / 2
                y: (bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.fire_y_percent : 0.78) * parent.height - height / 2

                Text {
                    anchors.centerIn: parent
                    text: "LMB"
                    font.pixelSize: 10
                    font.bold: true
                    color: "#ffffff"
                }

                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    drag.target: parent
                    drag.minimumX: 0
                    drag.maximumX: keymapperOverlay.width - parent.width
                    drag.minimumY: 0
                    drag.maximumY: keymapperOverlay.height - parent.height
                    cursorShape: Qt.OpenHandCursor
                    onClicked: (mouse) => {
                        if (mouse.button === Qt.RightButton) {
                            bridge.setShooterFireEnabled(false)
                        }
                    }
                    onReleased: {
                        var cx = (fireHandle.x + fireHandle.width / 2) / Math.max(1, keymapperOverlay.width)
                        var cy = (fireHandle.y + fireHandle.height / 2) / Math.max(1, keymapperOverlay.height)
                        bridge.updateKeymapShooterFire(cx, cy)
                    }
                }
            }

            // Draggable Shooter ADS (RMB) widget (right-click to delete)
            Rectangle {
                id: adsHandle
                visible: bridge.keymapperProfile.aim_shooter !== null && bridge.keymapperProfile.aim_shooter !== undefined && bridge.keymapperProfile.aim_shooter.ads_enabled
                width: 48
                height: 48
                radius: 24
                color: "#cc78350f"
                border.color: "#fbbf24"
                border.width: 2
                x: (bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.ads_x_percent : 0.88) * parent.width - width / 2
                y: (bridge.keymapperProfile.aim_shooter ? bridge.keymapperProfile.aim_shooter.ads_y_percent : 0.55) * parent.height - height / 2

                Text {
                    anchors.centerIn: parent
                    text: "RMB"
                    font.pixelSize: 10
                    font.bold: true
                    color: "#ffffff"
                }

                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    drag.target: parent
                    drag.minimumX: 0
                    drag.maximumX: keymapperOverlay.width - parent.width
                    drag.minimumY: 0
                    drag.maximumY: keymapperOverlay.height - parent.height
                    cursorShape: Qt.OpenHandCursor
                    onClicked: (mouse) => {
                        if (mouse.button === Qt.RightButton) {
                            bridge.setShooterAdsEnabled(false)
                        }
                    }
                    onReleased: {
                        var cx = (adsHandle.x + adsHandle.width / 2) / Math.max(1, keymapperOverlay.width)
                        var cy = (adsHandle.y + adsHandle.height / 2) / Math.max(1, keymapperOverlay.height)
                        bridge.updateKeymapShooterAds(cx, cy)
                    }
                }
            }

            // Draggable WASD Joystick widget
            Rectangle {
                id: wasdHandle
                visible: bridge.keymapperProfile.wasd !== null && bridge.keymapperProfile.wasd !== undefined
                width: 92
                height: 92
                radius: 46
                color: "#441e293b"
                border.color: theme.accentGreen
                border.width: 2
                x: (bridge.keymapperProfile.wasd ? bridge.keymapperProfile.wasd.center_x_percent : 0.18) * parent.width - width / 2
                y: (bridge.keymapperProfile.wasd ? bridge.keymapperProfile.wasd.center_y_percent : 0.72) * parent.height - height / 2

                Text {
                    anchors.centerIn: parent
                    text: "W A S D"
                    font.pixelSize: 12
                    font.bold: true
                    color: "#ffffff"
                }

                MouseArea {
                    anchors.fill: parent
                    drag.target: parent
                    drag.minimumX: 0
                    drag.maximumX: keymapperOverlay.width - parent.width
                    drag.minimumY: 0
                    drag.maximumY: keymapperOverlay.height - parent.height
                    cursorShape: Qt.OpenHandCursor
                    onReleased: {
                        var cx = (wasdHandle.x + wasdHandle.width / 2) / Math.max(1, keymapperOverlay.width)
                        var cy = (wasdHandle.y + wasdHandle.height / 2) / Math.max(1, keymapperOverlay.height)
                        bridge.updateKeymapWasd(cx, cy)
                    }
                }
            }

            // Draggable Tap badges (click to rebind, drag to move, right-click to remove)
            Repeater {
                model: bridge.keymapperProfile.taps || []
                delegate: Rectangle {
                    id: tapHandle
                    readonly property bool isRebinding: keymapperOverlay.rebindingTapIndex === index
                    width: 44
                    height: 44
                    radius: 22
                    color: isRebinding ? "#cc78350f" : "#cc1e40af"
                    border.color: isRebinding ? "#fbbf24" : theme.cyan
                    border.width: 2
                    x: modelData.x_percent * keymapperOverlay.width - width / 2
                    y: modelData.y_percent * keymapperOverlay.height - height / 2

                    Text {
                        anchors.centerIn: parent
                        text: isRebinding ? "..." : (modelData.label || modelData.key)
                        font.pixelSize: 11
                        font.bold: true
                        color: "#ffffff"
                    }

                    MouseArea {
                        id: tapMouse
                        anchors.fill: parent
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        drag.target: parent
                        drag.minimumX: 0
                        drag.maximumX: keymapperOverlay.width - parent.width
                        drag.minimumY: 0
                        drag.maximumY: keymapperOverlay.height - parent.height
                        cursorShape: Qt.OpenHandCursor
                        property bool dragged: false
                        onPressed: dragged = false
                        onPositionChanged: dragged = true
                        onClicked: (mouse) => {
                            if (mouse.button === Qt.RightButton) {
                                keymapperOverlay.rebindingTapIndex = -1
                                bridge.removeKeymapTap(index)
                            } else if (!dragged) {
                                keymapperOverlay.rebindingTapIndex = (keymapperOverlay.rebindingTapIndex === index) ? -1 : index
                                keymapperOverlay.forceActiveFocus()
                            }
                        }
                        onReleased: {
                            if (dragged) {
                                var cx = (tapHandle.x + tapHandle.width / 2) / Math.max(1, keymapperOverlay.width)
                                var cy = (tapHandle.y + tapHandle.height / 2) / Math.max(1, keymapperOverlay.height)
                                bridge.updateKeymapTap(index, cx, cy)
                            }
                        }
                    }
                }
            }

            // Bottom subtle editor hint bar
            Rectangle {
                anchors.bottom: parent.bottom
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottomMargin: 10
                width: hintText.implicitWidth + 24
                height: 26
                radius: 6
                color: "#dd111522"
                border.color: "#1f2438"
                border.width: 1

                Text {
                    id: hintText
                    anchors.centerIn: parent
                    text: (keymapperOverlay.rebindingTapIndex >= 0 || keymapperOverlay.rebindingAimKey)
                          ? (bridge.trMap.hintRebind || "Pulsa una tecla o botón del ratón para asignar (Esc para cancelar)")
                          : (bridge.trMap.hintDefault || "Clic izquierdo en una tecla para asignarla  ·  Arrastra para mover  ·  Clic derecho para eliminar")
                    font.pixelSize: 11
                    color: (keymapperOverlay.rebindingTapIndex >= 0 || keymapperOverlay.rebindingAimKey) ? "#fbbf24" : theme.textSecondary
                }
            }
        }
    }

    // Loading / Standby / Installation Overlay (Visible only when no live surface is active)
    Rectangle {
        id: placeholderOverlay
        anchors.fill: parent
        visible: waylandItem.surface === null
        color: "#0a0c13"

        // Subtle gradient background
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#141724" }
                GradientStop { position: 0.5; color: "#0d0f17" }
                GradientStop { position: 1.0; color: "#06070a" }
            }
        }

        ColumnLayout {
            anchors.centerIn: parent
            spacing: 24
            width: Math.min(540, parent.width - 40)

            // Logo & Title
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                spacing: 16

                Image {
                    source: "../assets/waydroid-gaming.png"
                    width: 56
                    height: 56
                    fillMode: Image.PreserveAspectFit
                    smooth: true
                }

                ColumnLayout {
                    spacing: 4
                    Text {
                        text: "WAYDROID GAMING"
                        font.pixelSize: 24
                        font.bold: true
                        color: "#ffffff"
                        font.letterSpacing: 1.5
                    }
                    Text {
                        text: bridge.trMap.platformSubtitle || "Plataforma Android Gaming nativa en contenedor Wayland"
                        font.pixelSize: 12
                        color: theme.textSecondary
                    }
                }
            }

            // Main Status & Action Card
            Rectangle {
                Layout.fillWidth: true
                height: cardCol.implicitHeight + 36
                radius: 12
                color: theme.bgCard
                border.color: theme.borderSubtle
                border.width: 1

                ColumnLayout {
                    id: cardCol
                    anchors.fill: parent
                    anchors.margins: 18
                    spacing: 16

                    // Case A: Container NOT installed/initialized
                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: !bridge.isContainerInstalled
                        spacing: 12

                        Text {
                            text: bridge.trMap.notInstalledTitle || "Contenedor Android No Inicializado"
                            font.pixelSize: 15
                            font.bold: true
                            color: theme.accentRed
                        }

                        Text {
                            text: bridge.trMap.notInstalledDesc || "Las imágenes de Android (system.img) no se encuentran en /var/lib/waydroid."
                            font.pixelSize: 12
                            color: theme.textSecondary
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }

                        Button {
                            Layout.fillWidth: true
                            height: 44
                            text: bridge.trMap.installContainerBtn || "Instalar Contenedor Android"
                            background: Rectangle {
                                color: theme.accentGreen
                                radius: 8
                            }
                            contentItem: Text {
                                text: parent.text
                                color: "#000000"
                                font.bold: true
                                font.pixelSize: 13
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                            onClicked: root.openInstallerClicked()
                        }
                    }

                    // Case B: Container is installed
                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: bridge.isContainerInstalled
                        spacing: 16

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: bridge.trMap.containerStatus || "Estado del Contenedor:"
                                font.pixelSize: 13
                                color: theme.textSecondary
                            }
                            Item { Layout.fillWidth: true }
                            Rectangle {
                                width: statusLbl.implicitWidth + 20
                                height: 26
                                radius: 13
                                color: bridge.waydroidStatus === "RUNNING" ? "#0e3a24" :
                                       bridge.waydroidStatus === "STARTING" ? "#3a2a0e" : "#2a1518"
                                border.color: bridge.waydroidStatus === "RUNNING" ? theme.accentGreen :
                                              bridge.waydroidStatus === "STARTING" ? "#f59e0b" : theme.accentRed
                                border.width: 1

                                Text {
                                    id: statusLbl
                                    anchors.centerIn: parent
                                    text: bridge.waydroidStatus === "STARTING" ? (bridge.trMap.statusStarting || "INICIANDO...") :
                                          bridge.waydroidStatus === "RUNNING" ? (bridge.trMap.statusRunning || "EN EJECUCIÓN") : (bridge.trMap.statusStopped || "DETENIDO")
                                    font.pixelSize: 11
                                    font.bold: true
                                    color: bridge.waydroidStatus === "RUNNING" ? theme.accentGreen :
                                           bridge.waydroidStatus === "STARTING" ? "#f59e0b" : theme.accentRed
                                }
                            }
                        }

                        // Starting Loader
                        ColumnLayout {
                            Layout.fillWidth: true
                            visible: bridge.waydroidStatus === "STARTING" || (bridge.waydroidStatus === "RUNNING" && waylandItem.surface === null)
                            spacing: 12
                            Layout.alignment: Qt.AlignHCenter

                            BusyIndicator {
                                running: true
                                Layout.alignment: Qt.AlignHCenter
                                Layout.preferredWidth: 38
                                Layout.preferredHeight: 38
                            }

                            Text {
                                text: bridge.trMap.loadingSub || "Conectando superficie Wayland nativa en la ventana..."
                                font.pixelSize: 12
                                color: theme.neonBlue
                                Layout.alignment: Qt.AlignHCenter
                            }
                        }

                        // Launch button
                        Button {
                            Layout.fillWidth: true
                            height: 48
                            visible: bridge.waydroidStatus !== "STARTING" && bridge.waydroidStatus !== "RUNNING"
                            text: bridge.trMap.startContainerBtn || "Iniciar Android Gaming"
                            background: Rectangle {
                                color: parent.hovered ? "#3d7eff" : theme.neonBlue
                                radius: 8
                            }
                            contentItem: Text {
                                text: parent.text
                                color: "#ffffff"
                                font.pixelSize: 14
                                font.bold: true
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                            onClicked: bridge.startWaydroid()
                        }
                    }
                }
            }
        }
    }

    // Auto-connect to Waydroid if container is already running or ready
    Timer {
        id: autoStartTimer
        interval: 400
        running: true
        repeat: false
        onTriggered: {
            if (bridge.isContainerInstalled) {
                console.log("[Waydroid Gaming] Container is installed. Initializing embedded session...")
                bridge.startWaydroid()
            } else {
                console.log("[Waydroid Gaming] Container not installed. Opening first-time installer...")
                root.openInstallerClicked()
            }
        }
    }
}
