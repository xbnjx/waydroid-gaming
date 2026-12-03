import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

ApplicationWindow {
    id: rootWindow
    property int sidebarWidth: 44
    property int monitorWidth: Screen.width > 0 ? Screen.width : 1920
    property int monitorHeight: Screen.height > 0 ? Screen.height : 1080
    // Strictly locked 16:9 container aspect ratio for v1.0
    readonly property real aspectRatio: 16.0 / 9.0
    property bool _lockingAspect: false
    property bool _confirmedQuit: false
    property int _lastW: Math.round(720 * aspectRatio) + sidebarWidth
    property int _lastH: 720

    width: Math.round(720 * aspectRatio) + sidebarWidth
    height: 720
    minimumWidth: Math.round(360 * aspectRatio) + sidebarWidth
    minimumHeight: 360
    title: "Waydroid Gaming"
    visible: true
    color: "#0a0c13"

    Theme { id: theme }

    function enforceAspectRatio() {
        if (_lockingAspect || visibility !== Window.Windowed) return
        _lockingAspect = true
        if (Math.abs(width - _lastW) >= Math.abs(height - _lastH)) {
            var newH = Math.max(minimumHeight, Math.round((width - sidebarWidth) / aspectRatio))
            height = newH
            width = Math.round(newH * aspectRatio) + sidebarWidth
        } else {
            var newW = Math.max(minimumWidth, Math.round(height * aspectRatio) + sidebarWidth)
            width = newW
            height = Math.round((newW - sidebarWidth) / aspectRatio)
        }
        _lastW = width
        _lastH = height
        _lockingAspect = false
    }

    onWidthChanged: enforceAspectRatio()
    onHeightChanged: enforceAspectRatio()

    onClosing: (close) => {
        if (!_confirmedQuit) {
            close.accepted = false
            closeConfirmDialog.visible = true
        }
    }

    // React to bridge fullscreen state (F11 is handled globally by KeymapperEventFilter)
    Connections {
        target: bridge
        function onWindowStateChanged() {
            if (bridge.isFullscreen) {
                rootWindow.showFullScreen()
            } else {
                rootWindow.showNormal()
            }
        }
    }

    // Modal Notification Toast
    Rectangle {
        id: toast
        property string message: ""
        property bool isSuccess: true
        z: 999
        width: Math.min(500, parent.width - 40)
        height: 48
        radius: theme.radiusSm
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 20
        anchors.horizontalCenter: parent.horizontalCenter
        color: isSuccess ? "#0e3a24" : "#45121a"
        border.color: isSuccess ? theme.accentGreen : theme.accentRed
        border.width: 1
        visible: opacity > 0
        opacity: 0

        Behavior on opacity {
            NumberAnimation { duration: 250 }
        }

        RowLayout {
            anchors.fill: parent
            anchors.margins: 12
            spacing: 12

            Rectangle {
                width: 8
                height: 8
                radius: 4
                color: toast.isSuccess ? theme.accentGreen : theme.accentRed
            }

            Text {
                text: toast.message
                font.pixelSize: 12
                font.bold: true
                color: "#ffffff"
                Layout.fillWidth: true
                elide: Text.ElideRight
            }
        }

        Timer {
            id: toastTimer
            interval: 3500
            onTriggered: toast.opacity = 0
        }
    }

    Connections {
        target: bridge
        function onApkInstallStatus(success, message, pkg) {
            toast.isSuccess = success
            toast.message = message
            toast.opacity = 1
            toastTimer.restart()
        }
        function onNotifyMessage(success, message) {
            toast.isSuccess = success
            toast.message = message
            toast.opacity = 1
            toastTimer.restart()
        }
    }

    // Main Unified Gaming Window Structure: Android Gaming Viewport (16:9) + Minimal Right Sidebar
    RowLayout {
        anchors.fill: parent
        spacing: 0

        AndroidLiveView {
            id: liveView
            Layout.fillWidth: true
            Layout.fillHeight: true
            onOpenInstallerClicked: waydroidInstallerDlg.open()
        }

        ToolSidebar {
            id: rightSidebar
            visible: !bridge.isFullscreen
            Layout.fillHeight: true
            onInstallApkClicked: {
                var file = bridge.openApkFileDialog()
                if (file) bridge.installApk(file)
            }
            onResolutionClicked: {
                bridge.refreshResolution()
                resolutionPopup.visible ? resolutionPopup.close() : resolutionPopup.open()
            }
            onKeymapperMenuClicked: keymapperMenuPopup.visible ? keymapperMenuPopup.close() : keymapperMenuPopup.open()
            onInfoClicked: {
                bridge.refreshSystemInfo()
                infoPopup.visible ? infoPopup.close() : infoPopup.open()
            }
            onArmTranslatorClicked: {
                bridge.refreshSystemInfo()
                armPopup.visible ? armPopup.close() : armPopup.open()
            }
            onLanguageClicked: languagePopup.visible ? languagePopup.close() : languagePopup.open()
        }
    }

    // Keymapper Quick Switches Popup
    Popup {
        id: keymapperMenuPopup
        x: rootWindow.width - rightSidebar.width - width - 10
        y: 52
        width: 280
        padding: 14
        modal: false
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

        background: Rectangle {
            color: "#111522"
            border.color: theme.borderActive
            border.width: 1
            radius: 8
        }

        contentItem: ColumnLayout {
            spacing: 10

            Text {
                text: bridge.trMap.keymapperTitle || "Keymapper"
                font.pixelSize: 13
                font.bold: true
                color: "#ffffff"
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: "#1f2438" }

            RowLayout {
                Layout.fillWidth: true
                Text { text: bridge.trMap.keymapperActive || "Keymapper activo"; font.pixelSize: 12; color: "#ffffff"; Layout.fillWidth: true }
                Switch {
                    checked: bridge.keymapperActive
                    onToggled: bridge.setKeymapperEnabled(checked)
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Text { text: bridge.trMap.showKeysInGame || "Ver teclas en juego"; font.pixelSize: 12; color: "#ffffff"; Layout.fillWidth: true }
                Switch {
                    checked: bridge.showKeymapHud
                    onToggled: bridge.setShowKeymapHud(checked)
                }
            }

            Button {
                Layout.fillWidth: true
                Layout.preferredHeight: 34
                text: bridge.keymapperEditMode ? (bridge.trMap.closeEditor || "Cerrar editor") : (bridge.trMap.editMapping || "Editar mapeo")
                background: Rectangle {
                    color: parent.hovered ? "#3d7eff" : theme.neonBlue
                    radius: 6
                }
                contentItem: Text {
                    text: parent.text
                    color: "#ffffff"
                    font.pixelSize: 12
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                onClicked: {
                    keymapperMenuPopup.close()
                    bridge.toggleKeymapperEditMode()
                }
            }
        }
    }

    // System & Container Info Popup
    Popup {
        id: infoPopup
        x: rootWindow.width - rightSidebar.width - width - 10
        y: 52
        width: 350
        padding: 14
        modal: false
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

        background: Rectangle {
            color: "#111522"
            border.color: theme.borderActive
            border.width: 1
            radius: 8
        }

        contentItem: ColumnLayout {
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: bridge.trMap.sysInfoTitle || "Información del Sistema"
                    font.pixelSize: 13
                    font.bold: true
                    color: "#ffffff"
                }
                Item { Layout.fillWidth: true }
                Button {
                    text: "↻"
                    Layout.preferredWidth: 26
                    Layout.preferredHeight: 24
                    background: Rectangle { color: parent.hovered ? "#1b2033" : "transparent"; radius: 4 }
                    contentItem: Text { text: parent.text; color: theme.cyan; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    onClicked: bridge.refreshSystemInfo()
                }
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: "#1f2438" }

            InfoRow { label: bridge.trMap.androidLabel || "Android"; value: bridge.systemInfo.android_version || "Android (Waydroid)" }
            InfoRow { label: bridge.trMap.resolutionLabel || "Resolución"; value: bridge.systemInfo.resolution || (bridge.currentWidth + "x" + bridge.currentHeight + " @ " + bridge.currentDpi + " DPI") }
            InfoRow { label: bridge.trMap.cpuLabel || "Procesador"; value: bridge.systemInfo.cpu || "-" }
            InfoRow { label: bridge.trMap.gpuLabel || "GPU"; value: bridge.systemInfo.gpu || "-" }
            InfoRow { label: bridge.trMap.gpuDriverLabel || "Driver GPU"; value: bridge.systemInfo.gpu_driver || "N/A" }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Text {
                    text: (bridge.trMap.armLabel || "Traductor ARM") + ":"
                    font.pixelSize: 11
                    font.bold: true
                    color: theme.textSecondary
                    Layout.preferredWidth: 92
                }
                Rectangle {
                    readonly property string activeArm: bridge.systemInfo.arm_translator || "none"
                    readonly property bool armOk: activeArm !== "none"
                    height: 22
                    width: armLbl.implicitWidth + 16
                    radius: 11
                    color: armOk ? "#0e3a24" : "#45121a"
                    border.color: armOk ? theme.accentGreen : theme.accentRed
                    border.width: 1
                    Text {
                        id: armLbl
                        anchors.centerIn: parent
                        text: parent.armOk ? parent.activeArm : (bridge.trMap.notInstalled || "No instalado")
                        font.pixelSize: 11
                        font.bold: true
                        color: parent.armOk ? theme.accentGreen : theme.accentRed
                    }
                }
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: "#1f2438" }

            // Full Uninstallation Button (preserves Keymapper profiles)
            Rectangle {
                Layout.fillWidth: true
                height: 36
                radius: 6
                color: uninstallBtnMouse.containsMouse ? "#5c1622" : "#3a1018"
                border.color: uninstallBtnMouse.containsMouse ? theme.accentRed : "#7f1d1d"
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: bridge.trMap.uninstallEmulatorBtn || "Desinstalar emulador (conserva Keymapper)"
                    font.pixelSize: 11
                    font.bold: true
                    color: "#fca5a5"
                }

                MouseArea {
                    id: uninstallBtnMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        infoPopup.close()
                        uninstallConfirmDialog.visible = true
                    }
                }
            }
        }
    }

    component InfoRow: RowLayout {
        property string label: ""
        property string value: ""
        Layout.fillWidth: true
        spacing: 8

        Text {
            text: label + ":"
            font.pixelSize: 11
            font.bold: true
            color: theme.textSecondary
            Layout.preferredWidth: 92
            Layout.alignment: Qt.AlignTop
        }
        Text {
            text: value
            font.pixelSize: 11
            color: "#ffffff"
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
    }

    // Language Selector Popup (ES / PT / EN)
    Popup {
        id: languagePopup
        x: rootWindow.width - rightSidebar.width - width - 10
        y: 52
        width: 240
        height: 360
        padding: 12
        modal: false
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

        background: Rectangle {
            color: "#111522"
            border.color: theme.borderActive
            border.width: 1
            radius: 8
        }

        contentItem: ColumnLayout {
            spacing: 8

            Text {
                text: bridge.trMap.languageTitle || "Interface Language"
                font.pixelSize: 13
                font.bold: true
                color: "#ffffff"
            }

            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 6
                model: bridge.languageOptions
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                delegate: Rectangle {
                    readonly property bool isCurrent: bridge.language === modelData.code
                    width: ListView.view.width - 6
                    height: 32
                    radius: 5
                    color: isCurrent ? "#1b2e4b" : (langMouse.containsMouse ? "#1b2033" : "#0b0e18")
                    border.color: isCurrent ? theme.cyan : "#1f2438"
                    border.width: 1

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        text: modelData.label
                        font.pixelSize: 12
                        font.bold: isCurrent
                        color: isCurrent ? theme.cyan : "#ffffff"
                        elide: Text.ElideRight
                    }

                    MouseArea {
                        id: langMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            bridge.setLanguage(modelData.code)
                            languagePopup.close()
                        }
                    }
                }
            }
        }
    }

    // Resolution Selector Popup (Strict 16:9 presets)
    Popup {
        id: resolutionPopup
        x: rootWindow.width - rightSidebar.width - width - 10
        y: 52
        width: 290
        padding: 12
        modal: false
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

        property int hoveredHeight: 0
        readonly property var resPresets: [
            { label: "600p",  h: 600,  dpi: 200 },
            { label: "720p",  h: 720,  dpi: 240 },
            { label: "900p",  h: 900,  dpi: 280 },
            { label: "1080p", h: 1080, dpi: 320 },
            { label: "1440p", h: 1440, dpi: 420 },
            { label: "2160p", h: 2160, dpi: 560 }
        ]

        background: Rectangle {
            color: "#111522"
            border.color: theme.borderActive
            border.width: 1
            radius: 8
        }

        contentItem: ColumnLayout {
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: bridge.trMap.resolutionPopupTitle || "Resolución (16:9)"
                    font.pixelSize: 13
                    font.bold: true
                    color: "#ffffff"
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: (bridge.trMap.monitorLabel || "Monitor") + ": " + rootWindow.monitorWidth + "x" + rootWindow.monitorHeight
                    font.pixelSize: 10
                    color: theme.textSecondary
                }
            }

            Repeater {
                model: resolutionPopup.resPresets
                delegate: Rectangle {
                    readonly property int presetH: modelData.h
                    readonly property int presetW: Math.round(presetH * 16.0 / 9.0) & ~1
                    readonly property bool isSelected: bridge.currentHeight === presetH
                    readonly property bool exceedsMonitor: presetH > rootWindow.monitorHeight

                    Layout.fillWidth: true
                    height: 32
                    radius: 5
                    color: isSelected ? "#1b2e4b" : (resMouse.containsMouse ? "#1b2033" : "#0b0e18")
                    border.color: isSelected ? theme.cyan : (exceedsMonitor && resMouse.containsMouse ? "#f59e0b" : "#1f2438")
                    border.width: 1

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10

                        Text {
                            text: modelData.label
                            font.pixelSize: 12
                            font.bold: true
                            color: isSelected ? theme.cyan : "#ffffff"
                        }

                        Item { Layout.fillWidth: true }

                        Text {
                            text: presetW + "x" + presetH
                            font.pixelSize: 11
                            color: exceedsMonitor ? "#f59e0b" : theme.textSecondary
                        }
                    }

                    MouseArea {
                        id: resMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onEntered: resolutionPopup.hoveredHeight = presetH
                        onExited: if (resolutionPopup.hoveredHeight === presetH) resolutionPopup.hoveredHeight = 0
                        onClicked: {
                            resolutionConfirmDialog.pendingW = presetW
                            resolutionConfirmDialog.pendingH = presetH
                            resolutionConfirmDialog.pendingDpi = modelData.dpi
                            resolutionConfirmDialog.pendingLabel = modelData.label
                            resolutionConfirmDialog.visible = true
                        }
                    }
                }
            }

            Rectangle {
                readonly property int checkHeight: resolutionPopup.hoveredHeight > 0 ? resolutionPopup.hoveredHeight : bridge.currentHeight
                visible: checkHeight > rootWindow.monitorHeight
                Layout.fillWidth: true
                implicitHeight: warnLbl.implicitHeight + 14
                radius: 6
                color: "#3b230a"
                border.color: "#f59e0b"
                border.width: 1

                Text {
                    id: warnLbl
                    anchors.fill: parent
                    anchors.margins: 7
                    text: (bridge.trMap.resWarningPrefix || "Aviso: No se recomienda poner una resolución mayor a") + " " + rootWindow.monitorHeight + "p"
                    font.pixelSize: 11
                    font.bold: true
                    color: "#fbbf24"
                    wrapMode: Text.WordWrap
                }
            }
        }
    }

    // ARM Translator Selector Popup (Clean switch between libhoudini & libndk)
    Popup {
        id: armPopup
        x: rootWindow.width - rightSidebar.width - width - 10
        y: 52
        width: 310
        padding: 12
        modal: false
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

        readonly property var armChoices: [
            {
                id: "libhoudini",
                title: bridge.trMap.houdiniTitle || "Intel Houdini (libhoudini)",
                badge: bridge.trMap.houdiniBadge || "Intel / Estándar",
                desc: bridge.trMap.houdiniDesc || "Capa ARM de Intel. Muy estable en CPUs Intel y compatibilidad general."
            },
            {
                id: "libndk",
                title: bridge.trMap.ndkTitle || "Android NDK (libndk)",
                badge: bridge.trMap.ndkBadge || "Ideal AMD",
                desc: bridge.trMap.ndkDesc || "Traductor ARM oficial de Google NDK. Recomendado en CPUs AMD Ryzen."
            },
            {
                id: "none",
                title: bridge.trMap.nativeArmTitle || "Nativo (Sin ARM)",
                badge: bridge.trMap.nativeArmBadge || "x86_64 Puro",
                desc: bridge.trMap.nativeArmDesc || "Sin librerías ARM. Máxima ligereza para apps nativas x86/x86_64."
            }
        ]

        background: Rectangle {
            color: "#111522"
            border.color: theme.borderActive
            border.width: 1
            radius: 8
        }

        contentItem: ColumnLayout {
            spacing: 8

            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: bridge.trMap.armPopupTitle || "Traductor ARM (x86_64)"
                    font.pixelSize: 13
                    font.bold: true
                    color: "#ffffff"
                }
                Item { Layout.fillWidth: true }
                Text {
                    readonly property string cur: bridge.armTranslator || "none"
                    text: (bridge.trMap.armCurrentLabel || "Activo") + ": " + (cur === "none" ? (bridge.trMap.armNone || "No instalado") : cur)
                    font.pixelSize: 10
                    font.bold: true
                    color: cur === "none" ? theme.accentRed : theme.accentGreen
                }
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: "#1f2438" }

            Repeater {
                model: armPopup.armChoices
                delegate: Rectangle {
                    readonly property bool isCurrent: bridge.armTranslator === modelData.id
                    Layout.fillWidth: true
                    implicitHeight: armItemCol.implicitHeight + 16
                    radius: 6
                    color: isCurrent ? "#1b2e4b" : (armItemMouse.containsMouse ? "#1b2033" : "#0b0e18")
                    border.color: isCurrent ? "#f59e0b" : "#1f2438"
                    border.width: 1

                    ColumnLayout {
                        id: armItemCol
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 3

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: modelData.title
                                font.pixelSize: 12
                                font.bold: true
                                color: isCurrent ? "#fbbf24" : "#ffffff"
                                Layout.fillWidth: true
                            }
                            Text {
                                text: isCurrent ? "✓" : modelData.badge
                                font.pixelSize: 10
                                font.bold: true
                                color: isCurrent ? theme.accentGreen : theme.cyan
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            text: modelData.desc
                            font.pixelSize: 10
                            color: theme.textSecondary
                            wrapMode: Text.WordWrap
                        }
                    }

                    MouseArea {
                        id: armItemMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            armConfirmDialog.pendingArm = modelData.id
                            armConfirmDialog.visible = true
                        }
                    }
                }
            }
        }
    }

    // ARM Translator Switch Confirmation Modal
    Rectangle {
        id: armConfirmDialog
        z: 955
        anchors.fill: parent
        color: "#aa000000"
        visible: false

        property string pendingArm: "libhoudini"

        MouseArea { anchors.fill: parent }

        Rectangle {
            width: 390
            height: armConfirmCol.implicitHeight + 36
            anchors.centerIn: parent
            radius: 10
            color: "#111522"
            border.color: "#f59e0b"
            border.width: 1

            ColumnLayout {
                id: armConfirmCol
                anchors.fill: parent
                anchors.margins: 18
                spacing: 14

                Text {
                    text: bridge.trMap.confirmArmTitle || "Cambiar traductor ARM"
                    font.pixelSize: 14
                    font.bold: true
                    color: "#ffffff"
                }

                Text {
                    Layout.fillWidth: true
                    text: (bridge.trMap.confirmArmBody || "¿Cambiar a {arm}? Se eliminarán por completo los archivos del traductor actual para evitar mezclas y se reiniciará Android.")
                          .replace("{arm}", armConfirmDialog.pendingArm)
                    font.pixelSize: 12
                    color: theme.textSecondary
                    wrapMode: Text.WordWrap
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Item { Layout.fillWidth: true }

                    Button {
                        text: bridge.trMap.no || "No"
                        Layout.preferredWidth: 80
                        Layout.preferredHeight: 32
                        background: Rectangle {
                            color: parent.hovered ? "#1f2438" : "#0b0e18"
                            border.color: theme.borderSubtle
                            radius: 6
                        }
                        contentItem: Text {
                            text: parent.text
                            color: "#ffffff"
                            font.pixelSize: 12
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                        onClicked: armConfirmDialog.visible = false
                    }

                    Button {
                        text: bridge.trMap.yes || "Sí"
                        Layout.preferredWidth: 80
                        Layout.preferredHeight: 32
                        background: Rectangle {
                            color: parent.hovered ? "#fbbf24" : "#d97706"
                            radius: 6
                        }
                        contentItem: Text {
                            text: parent.text
                            color: "#000000"
                            font.pixelSize: 12
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                        onClicked: {
                            bridge.switchArmTranslator(armConfirmDialog.pendingArm)
                            armConfirmDialog.visible = false
                            armPopup.close()
                        }
                    }
                }
            }
        }
    }

    // Resolution Change Confirmation Modal
    Rectangle {
        id: resolutionConfirmDialog
        z: 950
        anchors.fill: parent
        color: "#aa000000"
        visible: false

        property int pendingW: 1280
        property int pendingH: 720
        property int pendingDpi: 240
        property string pendingLabel: "720p"

        MouseArea { anchors.fill: parent }

        Rectangle {
            width: 380
            height: confirmCol.implicitHeight + 36
            anchors.centerIn: parent
            radius: 10
            color: "#111522"
            border.color: theme.borderActive
            border.width: 1

            ColumnLayout {
                id: confirmCol
                anchors.fill: parent
                anchors.margins: 18
                spacing: 14

                Text {
                    text: bridge.trMap.confirmResTitle || "Confirmar cambio de resolución"
                    font.pixelSize: 14
                    font.bold: true
                    color: "#ffffff"
                }

                Text {
                    Layout.fillWidth: true
                    text: (bridge.trMap.confirmResBody || "¿Seguro que quieres cambiar la resolución a {label} ({w}x{h})? Se reiniciará el contenedor Android.")
                          .replace("{label}", resolutionConfirmDialog.pendingLabel)
                          .replace("{w}", resolutionConfirmDialog.pendingW)
                          .replace("{h}", resolutionConfirmDialog.pendingH)
                    font.pixelSize: 12
                    color: theme.textSecondary
                    wrapMode: Text.WordWrap
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Item { Layout.fillWidth: true }

                    Button {
                        text: bridge.trMap.no || "No"
                        Layout.preferredWidth: 80
                        Layout.preferredHeight: 32
                        background: Rectangle {
                            color: parent.hovered ? "#1f2438" : "#0b0e18"
                            border.color: theme.borderSubtle
                            radius: 6
                        }
                        contentItem: Text {
                            text: parent.text
                            color: "#ffffff"
                            font.pixelSize: 12
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                        onClicked: resolutionConfirmDialog.visible = false
                    }

                    Button {
                        text: bridge.trMap.yes || "Sí"
                        Layout.preferredWidth: 80
                        Layout.preferredHeight: 32
                        background: Rectangle {
                            color: parent.hovered ? "#3d7eff" : theme.neonBlue
                            radius: 6
                        }
                        contentItem: Text {
                            text: parent.text
                            color: "#ffffff"
                            font.pixelSize: 12
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                        onClicked: {
                            bridge.applyResolution(
                                resolutionConfirmDialog.pendingW,
                                resolutionConfirmDialog.pendingH,
                                resolutionConfirmDialog.pendingDpi
                            )
                            resolutionConfirmDialog.visible = false
                            resolutionPopup.close()
                        }
                    }
                }
            }
        }
    }

    // Complete Uninstallation Confirmation Modal (preserves Keymapper profiles)
    Rectangle {
        id: uninstallConfirmDialog
        z: 985
        anchors.fill: parent
        color: "#bb000000"
        visible: false

        MouseArea { anchors.fill: parent }

        Rectangle {
            width: 410
            height: uninstallCol.implicitHeight + 36
            anchors.centerIn: parent
            radius: 10
            color: "#111522"
            border.color: theme.accentRed
            border.width: 1

            ColumnLayout {
                id: uninstallCol
                anchors.fill: parent
                anchors.margins: 18
                spacing: 14

                Text {
                    text: bridge.trMap.uninstallConfirmTitle || "Desinstalación completa"
                    font.pixelSize: 14
                    font.bold: true
                    color: "#ffffff"
                }

                Text {
                    Layout.fillWidth: true
                    text: bridge.trMap.uninstallConfirmBody || "¿Desinstalar por completo Waydroid y Waydroid Gaming del sistema? Se conservarán tus perfiles del Keymapper."
                    font.pixelSize: 12
                    color: theme.textSecondary
                    wrapMode: Text.WordWrap
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Item { Layout.fillWidth: true }

                    Button {
                        text: bridge.trMap.no || "No"
                        Layout.preferredWidth: 86
                        Layout.preferredHeight: 32
                        background: Rectangle {
                            color: parent.hovered ? "#1f2438" : "#0b0e18"
                            border.color: theme.borderSubtle
                            radius: 6
                        }
                        contentItem: Text {
                            text: parent.text
                            color: "#ffffff"
                            font.pixelSize: 12
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                        onClicked: uninstallConfirmDialog.visible = false
                    }

                    Button {
                        text: bridge.trMap.yes || "Sí"
                        Layout.preferredWidth: 86
                        Layout.preferredHeight: 32
                        background: Rectangle {
                            color: parent.hovered ? "#dc2626" : "#991b1b"
                            radius: 6
                        }
                        contentItem: Text {
                            text: parent.text
                            color: "#ffffff"
                            font.pixelSize: 12
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                        onClicked: {
                            uninstallConfirmDialog.visible = false
                            bridge.uninstallEmulatorKeepKeymaps()
                        }
                    }
                }
            }
        }
    }

    // Emulator Full Shutdown Confirmation Modal (when clicking window X)
    Rectangle {
        id: closeConfirmDialog
        z: 980
        anchors.fill: parent
        color: "#bb000000"
        visible: false

        MouseArea { anchors.fill: parent }

        Rectangle {
            width: 390
            height: closeCol.implicitHeight + 36
            anchors.centerIn: parent
            radius: 10
            color: "#111522"
            border.color: theme.accentRed
            border.width: 1

            ColumnLayout {
                id: closeCol
                anchors.fill: parent
                anchors.margins: 18
                spacing: 14

                Text {
                    text: bridge.trMap.closeConfirmTitle || "Cerrar emulador"
                    font.pixelSize: 14
                    font.bold: true
                    color: "#ffffff"
                }

                Text {
                    Layout.fillWidth: true
                    text: bridge.trMap.closeConfirmBody || "¿Desea cerrar el emulador? Se cerrará completamente junto con Waydroid."
                    font.pixelSize: 12
                    color: theme.textSecondary
                    wrapMode: Text.WordWrap
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Item { Layout.fillWidth: true }

                    Button {
                        text: bridge.trMap.no || "No"
                        Layout.preferredWidth: 86
                        Layout.preferredHeight: 32
                        background: Rectangle {
                            color: parent.hovered ? "#1f2438" : "#0b0e18"
                            border.color: theme.borderSubtle
                            radius: 6
                        }
                        contentItem: Text {
                            text: parent.text
                            color: "#ffffff"
                            font.pixelSize: 12
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                        onClicked: closeConfirmDialog.visible = false
                    }

                    Button {
                        text: bridge.trMap.yes || "Sí"
                        Layout.preferredWidth: 86
                        Layout.preferredHeight: 32
                        background: Rectangle {
                            color: parent.hovered ? "#dc2626" : "#991b1b"
                            radius: 6
                        }
                        contentItem: Text {
                            text: parent.text
                            color: "#ffffff"
                            font.pixelSize: 12
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                        onClicked: {
                            rootWindow._confirmedQuit = true
                            closeConfirmDialog.visible = false
                            bridge.shutdownEmulator()
                        }
                    }
                }
            }
        }
    }

    // Classic Waydroid Initializer Dialog (Minimal vs GAPPS)
    WaydroidInstallerDialog {
        id: waydroidInstallerDlg
    }
}
