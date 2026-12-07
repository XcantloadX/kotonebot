import QtQuick
import KotonebotUi 1.0 as App

Rectangle {
    id: root

    property real progress: 0
    property string message: ""

    color: App.AppTheme.bg

    Column {
        anchors.centerIn: parent
        spacing: 16

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Shell.appName
            color: App.AppTheme.fg
            font.family: App.AppTheme.fontFamily
            font.pixelSize: 22
        }

        Rectangle {
            width: 220
            height: 4
            radius: 2
            color: App.AppTheme.divider

            Rectangle {
                width: parent.width * Math.max(0, Math.min(1, root.progress))
                height: parent.height
                radius: 2
                color: App.AppTheme.accent
            }
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.message
            color: App.AppTheme.fgSecondary
            font.family: App.AppTheme.fontFamily
            font.pixelSize: 12
        }
    }
}
