import QtQuick

QtObject {
    id: theme

    // Background colors
    readonly property color bgBase: "#0c0d14"
    readonly property color bgCard: "#141622"
    readonly property color bgCardElevated: "#1a1d2e"
    readonly property color bgSidebar: "#11121d"
    readonly property color bgHover: "#23273c"
    readonly property color bgActive: "#2d324d"

    // Accent colors
    readonly property color cyan: "#00e5ff"
    readonly property color cyanDim: "#1a3a4b"
    readonly property color neonBlue: "#3d5afe"
    readonly property color accentOrange: "#ff9100"
    readonly property color accentGreen: "#00e676"
    readonly property color accentRed: "#ff1744"
    readonly property color accentPurple: "#7c4dff"

    // Text colors
    readonly property color textPrimary: "#f5f7fa"
    readonly property color textSecondary: "#9aa0b0"
    readonly property color textMuted: "#5e6678"

    // Borders
    readonly property color borderSubtle: "#212538"
    readonly property color borderActive: "#3d5afe"

    // Radii
    readonly property int radiusSm: 6
    readonly property int radiusMd: 10
    readonly property int radiusLg: 14
}
