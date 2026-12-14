import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import KotonebotUi 1.0

Rectangle {
    id: root
    width: 200
    color: "transparent"

    property var model: []
    property int currentIndex: 0
    property int previousIndex: 0
    signal currentChanging(int index, int previousIndex)

    function confirmSwitch(index) {
        root.currentIndex = index
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: 6
        anchors.bottomMargin: 12
        anchors.leftMargin: 8
        anchors.rightMargin: 8
        spacing: 12

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 82
            color: "transparent"

            MouseArea {
                anchors.fill: parent
                onPressed: window.startSystemMove()
            }

            RowLayout {
                anchors.fill: parent
                spacing: 10

                Rectangle {
                    Layout.preferredWidth: 66
                    Layout.preferredHeight: 66
                    radius: 22
                    color: "transparent"
                    clip: true

                    Image {
                        anchors.fill: parent
                        anchors.margins: 2
                        source: Shell.iconPath
                        fillMode: Image.PreserveAspectFit
                        smooth: true
                        // 按显示尺寸的 4 倍解码（62pt 在 200% DPI 下是 124px），
                        // 再开 mipmap 让缩小采样也走三线性过滤，避免边缘糊。
                        sourceSize.width: 256
                        sourceSize.height: 256
                        mipmap: true
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4

                    Label {
                        Layout.fillWidth: true
                        text: Shell.appName
                        font.pixelSize: 18
                        font.weight: Font.DemiBold
                        color: palette.text
                        verticalAlignment: Text.AlignVCenter
                    }

                    Label {
                        Layout.fillWidth: true
                        visible: Shell.version.length > 0
                        text: Tr.tf("page.about.versionBadge", { version: Shell.version })
                        font.pixelSize: 12
                        color: palette.placeholderText
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }

        ListView {
            id: listView
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: root.model
            spacing: 4
            interactive: false

            delegate: ItemDelegate {
                width: listView.width
                height: 40
                text: modelData
                font.pixelSize: 14
                highlighted: root.currentIndex === index

                onClicked: {
                    root.previousIndex = root.currentIndex
                    root.currentChanging(index, root.previousIndex)
                }
            }
        }
    }
}
