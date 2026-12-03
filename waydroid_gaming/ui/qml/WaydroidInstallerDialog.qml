import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: installerDialog
    z: 1000
    anchors.fill: parent
    color: "#bb000000" // Modal backdrop
    visible: false

    Theme { id: theme }

    property string selectedType: "GAPPS"
    property string selectedArm: "libhoudini"

    signal closed()

    function open() {
        installerDialog.visible = true
    }

    function close() {
        installerDialog.visible = false
        installerDialog.closed()
    }

    // Modal Card
    Rectangle {
        width: Math.min(680, parent.width - 40)
        height: Math.min(620, parent.height - 40)
        anchors.centerIn: parent
        radius: theme.radiusMd
        color: theme.bgCard
        border.color: theme.borderActive
        border.width: 1

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 20
            spacing: 12

            // Header (Initialize Waydroid)
            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                Column {
                    Layout.fillWidth: true
                    Text {
                        text: bridge.trMap.installerTitle || "Inicializar Waydroid"
                        font.pixelSize: 18
                        font.bold: true
                        color: theme.textPrimary
                    }
                    Text {
                        text: bridge.trMap.installerSubtitle || "Configura y descarga las imágenes oficiales del sistema Android"
                        font.pixelSize: 12
                        color: theme.textSecondary
                    }
                }

                // Interface Language Selector (16 languages, persisted via bridge.setLanguage)
                ComboBox {
                    id: installerLangCombo
                    width: 170
                    height: 30
                    model: bridge.languageOptions
                    textRole: "label"
                    valueRole: "code"
                    currentIndex: {
                        for (var i = 0; i < bridge.languageOptions.length; i++) {
                            if (bridge.languageOptions[i].code === bridge.language) return i
                        }
                        return 2 // English fallback
                    }
                    onActivated: function(idx) {
                        if (idx >= 0 && idx < bridge.languageOptions.length) {
                            bridge.setLanguage(bridge.languageOptions[idx].code)
                        }
                    }
                    background: Rectangle {
                        color: theme.bgBase
                        border.color: installerLangCombo.hovered ? theme.cyan : theme.borderSubtle
                        border.width: 1
                        radius: 6
                    }
                    contentItem: Text {
                        leftPadding: 10
                        rightPadding: 24
                        text: installerLangCombo.displayText
                        font.pixelSize: 12
                        color: "#ffffff"
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                    }
                }

                Button {
                    text: "✕"
                    background: Rectangle { color: parent.hovered ? theme.bgHover : "transparent"; radius: 4 }
                    contentItem: Text { text: parent.text; color: theme.textMuted; font.bold: true }
                    onClicked: installerDialog.close()
                }
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: theme.borderSubtle
            }

            // Android Type Selector (Minimal vs GAPPS)
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8

                Text {
                    text: bridge.trMap.androidTypeLabel || "Tipo de Sistema Android"
                    font.pixelSize: 13
                    font.bold: true
                    color: theme.textPrimary
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    TypeOptionCard {
                        typeId: "VANILLA"
                        cardHeight: 102
                        title: bridge.trMap.vanillaTitle || "Android Minimal (VANILLA)"
                        badge: bridge.trMap.vanillaBadge || "Alto Rendimiento"
                        badgeColor: theme.cyan
                        description: bridge.trMap.vanillaDesc || "Sistema limpio sin servicios de Google."
                        selected: selectedType === "VANILLA"
                        onClicked: selectedType = "VANILLA"
                    }

                    TypeOptionCard {
                        typeId: "GAPPS"
                        cardHeight: 102
                        title: bridge.trMap.gappsTitle || "Android con Google Apps (GAPPS)"
                        badge: bridge.trMap.gappsBadge || "Google Play Store"
                        badgeColor: theme.accentGreen
                        description: bridge.trMap.gappsDesc || "Incluye Google Play Store y servicios de Google Play."
                        selected: selectedType === "GAPPS"
                        onClicked: selectedType = "GAPPS"
                    }
                }
            }

            // ARM Translator Selector (libhoudini vs libndk)
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8

                Text {
                    text: bridge.trMap.armSelectorLabel || "Traductor ARM (x86_64)"
                    font.pixelSize: 13
                    font.bold: true
                    color: theme.textPrimary
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    TypeOptionCard {
                        typeId: "libhoudini"
                        cardHeight: 94
                        title: bridge.trMap.houdiniTitle || "Intel Houdini (libhoudini)"
                        badge: bridge.trMap.houdiniBadge || "Intel / Estándar"
                        badgeColor: theme.cyan
                        description: bridge.trMap.houdiniDesc || "Capa ARM de Intel. Muy estable en CPUs Intel y compatibilidad general."
                        selected: selectedArm === "libhoudini"
                        onClicked: selectedArm = "libhoudini"
                    }

                    TypeOptionCard {
                        typeId: "libndk"
                        cardHeight: 94
                        title: bridge.trMap.ndkTitle || "Android NDK (libndk)"
                        badge: bridge.trMap.ndkBadge || "Ideal AMD"
                        badgeColor: "#f59e0b"
                        description: bridge.trMap.ndkDesc || "Traductor ARM oficial de Google NDK. Recomendado en CPUs AMD Ryzen."
                        selected: selectedArm === "libndk"
                        onClicked: selectedArm = "libndk"
                    }

                    TypeOptionCard {
                        typeId: "none"
                        cardHeight: 94
                        title: bridge.trMap.nativeArmTitle || "Nativo (Sin ARM)"
                        badge: bridge.trMap.nativeArmBadge || "x86_64 Puro"
                        badgeColor: theme.accentGreen
                        description: bridge.trMap.nativeArmDesc || "Sin librerías ARM. Máxima ligereza para apps nativas x86/x86_64."
                        selected: selectedArm === "none"
                        onClicked: selectedArm = "none"
                    }
                }
            }

            // System OTA & Vendor OTA URLs
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 10

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    Text {
                        text: "System OTA URL:"
                        font.pixelSize: 12
                        font.bold: true
                        color: theme.textSecondary
                        Layout.preferredWidth: 120
                    }

                    TextField {
                        id: sysOtaField
                        Layout.fillWidth: true
                        text: "https://ota.waydro.id/system"
                        color: theme.textPrimary
                        background: Rectangle {
                            color: theme.bgBase
                            border.color: sysOtaField.activeFocus ? theme.cyan : theme.borderSubtle
                            radius: theme.radiusSm
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    Text {
                        text: "Vendor OTA URL:"
                        font.pixelSize: 12
                        font.bold: true
                        color: theme.textSecondary
                        Layout.preferredWidth: 120
                    }

                    TextField {
                        id: vndOtaField
                        Layout.fillWidth: true
                        text: "https://ota.waydro.id/vendor"
                        color: theme.textPrimary
                        background: Rectangle {
                            color: theme.bgBase
                            border.color: vndOtaField.activeFocus ? theme.cyan : theme.borderSubtle
                            radius: theme.radiusSm
                        }
                    }
                }
            }

            Item { Layout.fillHeight: true }

            Text {
                Layout.fillWidth: true
                text: bridge.trMap.houdiniNote || "Nota: En sistemas x86_64, el traductor ARM (libhoudini) y el aislamiento de accesos se configuran en un único permiso."
                font.pixelSize: 11
                color: theme.cyan
                wrapMode: Text.WordWrap
            }

            // Actions Bottom Bar
            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                Item { Layout.fillWidth: true }

                Button {
                    text: bridge.trMap.cancel || "Cancelar"
                    background: Rectangle {
                        color: parent.hovered ? theme.bgHover : "transparent"
                        radius: theme.radiusSm
                    }
                    contentItem: Text {
                        text: parent.text
                        color: theme.textMuted
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: installerDialog.close()
                }

                // Download & Init button
                Button {
                    text: (bridge.trMap.downloadAndInit || "Descargar e Inicializar") + " (" + installerDialog.selectedType + " · " + installerDialog.selectedArm + ")"
                    background: Rectangle {
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0.0; color: theme.neonBlue }
                            GradientStop { position: 1.0; color: theme.cyan }
                        }
                        radius: theme.radiusSm
                    }
                    contentItem: Text {
                        text: parent.text
                        color: "#ffffff"
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: {
                        bridge.installWaydroidContainer(
                            installerDialog.selectedType,
                            sysOtaField.text,
                            vndOtaField.text,
                            installerDialog.selectedArm
                        )
                        installerDialog.close()
                    }
                }
            }
        }
    }

    component TypeOptionCard: Rectangle {
        property string typeId: ""
        property string title: ""
        property string badge: ""
        property color badgeColor: theme.cyan
        property string description: ""
        property bool selected: false
        property int cardHeight: 108
        signal clicked()

        Layout.fillWidth: true
        height: cardHeight
        radius: theme.radiusSm
        color: selected ? theme.bgCardElevated : (tMouse.containsMouse ? theme.bgHover : theme.bgBase)
        border.color: selected ? badgeColor : theme.borderSubtle
        border.width: selected ? 2 : 1

        Column {
            anchors.fill: parent
            anchors.margins: 12
            spacing: 6

            RowLayout {
                width: parent.width
                spacing: 8

                Text {
                    text: selected ? "◉" : "○"
                    font.pixelSize: 14
                    color: selected ? badgeColor : theme.textMuted
                }

                Text {
                    text: title
                    font.pixelSize: 13
                    font.bold: true
                    color: theme.textPrimary
                    Layout.fillWidth: true
                }

                Rectangle {
                    height: 18
                    width: badgeText.width + 10
                    radius: 9
                    color: theme.bgBase
                    border.color: badgeColor
                    Text {
                        id: badgeText
                        anchors.centerIn: parent
                        text: badge
                        font.pixelSize: 10
                        font.bold: true
                        color: badgeColor
                    }
                }
            }

            Text {
                text: description
                font.pixelSize: 11
                color: theme.textSecondary
                width: parent.width
                wrapMode: Text.WordWrap
            }
        }

        MouseArea {
            id: tMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: parent.clicked()
        }
    }
}
