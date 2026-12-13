import QtQuick
import QtQuick.Controls
import KotonebotUi 1.0 as App

Item {
    id: root

    visible: Modal.visible
    z: 100

    Rectangle {
        anchors.fill: parent
        color: "#000000"
        opacity: 0.35

        MouseArea {
            anchors.fill: parent
            enabled: Modal.closePolicy === 'auto'
            onClicked: Modal.dismiss()
        }

        Shortcut {
            sequences: ['Escape']
            enabled: Modal.visible && Modal.closePolicy === 'auto'
            onActivated: Modal.dismiss()
        }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(Modal.modalWidth, root.width - 80)
        height: contentColumn.implicitHeight + 48
        radius: 8
        color: App.AppTheme.layer
        border.width: 1
        border.color: App.AppTheme.divider

        Column {
            id: contentColumn
            anchors.top: parent.top
            anchors.topMargin: 24
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.leftMargin: 24
            anchors.rightMargin: 24
            spacing: 16

            Text {
                width: parent.width
                text: Modal.title
                color: App.AppTheme.fg
                font.family: App.AppTheme.fontFamily
                font.pixelSize: 16
                wrapMode: Text.WordWrap
            }

            Text {
                width: parent.width
                text: Modal.content
                textFormat: Modal.textFormat === 'richText' ? Text.RichText : Text.PlainText
                color: App.AppTheme.fgSecondary
                font.family: App.AppTheme.fontFamily
                font.pixelSize: 13
                wrapMode: Text.WordWrap
            }

            Row {
                anchors.right: parent.right
                spacing: 8

                Repeater {
                    model: Modal.buttons

                    delegate: Rectangle {
                        required property var modelData

                        width: Math.max(88, buttonLabel.implicitWidth + 24)
                        height: 32
                        radius: 4
                        color: buttonArea.containsMouse ? App.AppTheme.pressedBg : App.AppTheme.chrome
                        border.width: 1
                        border.color: App.AppTheme.divider

                        Text {
                            id: buttonLabel
                            anchors.centerIn: parent
                            text: modelData.text
                            color: App.AppTheme.fg
                            font.family: App.AppTheme.fontFamily
                            font.pixelSize: 13
                        }

                        MouseArea {
                            id: buttonArea
                            anchors.fill: parent
                            hoverEnabled: true
                            onClicked: Modal.respond(modelData.value)
                        }
                    }
                }
            }
        }
    }
}
