import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import KotonebotUi 1.0
import KotonebotUi.Components 1.0

PageContainer {
    id: root
    title: Tr.t("page.about.title")

    property var infoRows: (Shell.textRevision, JSON.parse(Shell.aboutInfoLinesJson || "[]"))
    property var linkRows: (Shell.textRevision, JSON.parse(Shell.aboutLinksJson || "[]"))

    ColumnLayout {
        anchors.centerIn: parent
        spacing: 16
        width: Math.max(160, implicitWidth)

        Image {
            source: Shell.aboutImagePath
            visible: Shell.aboutImagePath.length > 0
            width: 160
            height: 160
            Layout.preferredWidth: 160
            Layout.preferredHeight: 160
            Layout.minimumWidth: 160
            Layout.maximumWidth: 160
            Layout.minimumHeight: 160
            Layout.maximumHeight: 160
            Layout.alignment: Qt.AlignHCenter
            fillMode: Image.PreserveAspectFit
            // 与侧栏同一个原图：固定按 256 解码，高 DPI 下不会拿小图往上拉。
            sourceSize.width: 256
            sourceSize.height: 256
            mipmap: true
        }

        Label {
            visible: Shell.appName.length > 0
            text: Shell.appName
            font.pixelSize: 28
            Layout.alignment: Qt.AlignHCenter
        }

        Label {
            visible: Shell.aboutSubtitle.length > 0
            text: Shell.aboutSubtitle
            font.pixelSize: 13
            opacity: 0.7
            Layout.alignment: Qt.AlignHCenter
        }

        Label {
            visible: Shell.version.length > 0
            text: Tr.t("page.about.version") + " " + Shell.version
            Layout.alignment: Qt.AlignHCenter
        }

        Repeater {
            model: root.infoRows

            Label {
                required property var modelData
                required property int index

                text: modelData.label + " " + modelData.value
                Layout.alignment: Qt.AlignHCenter
            }
        }

        RowLayout {
            id: linksRow
            visible: root.linkRows.length > 0
            Layout.alignment: Qt.AlignHCenter
            Layout.fillWidth: false
            spacing: 12

            Repeater {
                model: root.linkRows

                Link {
                    required property var modelData
                    required property int index

                    label: modelData.label
                    href: modelData.href
                }
            }
        }
    }
}
