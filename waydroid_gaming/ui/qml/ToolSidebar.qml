import QtQuick
import QtQuick.Controls

Item {
    id: toolSidebar
    width: 44

    Theme { id: theme }

    signal installApkClicked()
    signal resolutionClicked()
    signal keymapperMenuClicked()
    signal infoClicked()
    signal armTranslatorClicked()
    signal languageClicked()

    Rectangle {
        anchors.fill: parent
        color: "#0c0e17"
        border.color: "#181b28"
        border.width: 1

        Flickable {
            anchors.fill: parent
            anchors.topMargin: 6
            anchors.bottomMargin: 6
            contentHeight: sidebarCol.height
            clip: true

            Column {
                id: sidebarCol
                width: parent.width
                spacing: 4

                // Fullscreen (F11)
                BarBtn {
                    iconText: "⛶"
                    tooltipText: bridge.trMap.fullscreenTip || "Pantalla completa (F11)"
                    active: bridge.isFullscreen
                    onClicked: bridge.toggleFullscreen()
                }

                // Install APK
                BarBtn {
                    iconText: "APK"
                    tooltipText: bridge.trMap.installApkTip || "Instalar APK"
                    accentColor: theme.cyan
                    onClicked: toolSidebar.installApkClicked()
                }

                // Resolution
                BarBtn {
                    iconText: "RES"
                    tooltipText: bridge.trMap.resolutionTip || "Resolución"
                    accentColor: theme.cyan
                    onClicked: toolSidebar.resolutionClicked()
                }

                // FPS Counter (Independent of Keymapper)
                BarBtn {
                    iconText: "FPS"
                    tooltipText: bridge.trMap.fpsTip || "Mostrar FPS"
                    active: bridge.showFps
                    accentColor: theme.cyan
                    onClicked: bridge.setShowFps(!bridge.showFps)
                }

                // Keymapper (Menu + Switches + Editor)
                BarBtn {
                    iconText: "KM"
                    tooltipText: bridge.trMap.keymapperTip || "Keymapper"
                    active: bridge.keymapperActive || bridge.keymapperEditMode
                    accentColor: theme.accentGreen
                    onClicked: toolSidebar.keymapperMenuClicked()
                }

                // ARM Translator (libhoudini / libndk)
                BarBtn {
                    iconText: "ARM"
                    tooltipText: bridge.trMap.armTranslatorTip || "Traductor ARM"
                    accentColor: "#f59e0b"
                    onClicked: toolSidebar.armTranslatorClicked()
                }

                // System Info & Creator Link
                BarBtn {
                    iconText: "i"
                    tooltipText: bridge.trMap.systemInfoTip || "Información del Sistema"
                    accentColor: theme.cyan
                    onClicked: toolSidebar.infoClicked()
                }

                // Interface Language (ES / PT / EN)
                BarBtn {
                    iconText: bridge.language.toUpperCase()
                    tooltipText: bridge.trMap.languageTip || "Idioma"
                    accentColor: theme.cyan
                    onClicked: toolSidebar.languageClicked()
                }

                // Support Creator Link
                BarBtn {
                    iconText: "♥"
                    tooltipText: bridge.trMap.supportCreatorTip || "Apoyar al creador"
                    accentColor: "#f43f5e"
                    onClicked: Qt.openUrlExternally("https://www.benjaminduarte.lat")
                }
            }
        }
    }

    component BarBtn: Rectangle {
        property string iconText: ""
        property string tooltipText: ""
        property bool active: false
        property color accentColor: theme.cyan
        signal clicked()

        width: 36
        height: 34
        radius: 4
        anchors.horizontalCenter: parent.horizontalCenter
        color: active ? "#1e243d" : (bMouse.containsMouse ? "#1c2033" : "transparent")
        border.color: active ? accentColor : "transparent"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: iconText
            font.pixelSize: iconText.length > 1 ? 10 : 14
            font.bold: true
            color: active ? accentColor : (bMouse.containsMouse ? "#ffffff" : "#8a94a6")
        }

        MouseArea {
            id: bMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: parent.clicked()
        }

        ToolTip.visible: bMouse.containsMouse && tooltipText.length > 0
        ToolTip.text: tooltipText
        ToolTip.delay: 300
    }
}
