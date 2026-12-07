import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import KotonebotUi 1.0

// 配置管理对话框：新建/重命名/删除配置。
Dialog {
    id: root
    modal: true
    title: Tr.t("config.manager.title")
    width: 400
    padding: 16
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    anchors.centerIn: Overlay.overlay

    property var configNames: []

    function reload() {
        var names = ConfigManager.profiles || []
        root.configNames = names.map(function (name) {
            return { label: name, value: name }
        })
    }

    Component.onCompleted: reload()

    Connections {
        target: ConfigManager
        function onProfilesChanged() { root.reload() }
    }

    contentItem: ColumnLayout {
        spacing: 12

        RowLayout {
            Layout.fillWidth: true

            TextField {
                id: newConfigName
                Layout.fillWidth: true
                placeholderText: Tr.t("config.newPlaceholder")
            }

            Button {
                text: Tr.t("config.create")
                highlighted: true
                enabled: newConfigName.text.trim().length > 0
                onClicked: {
                    var name = newConfigName.text.trim()
                    if (name.length > 0) {
                        ConfigManager.create(name)
                        newConfigName.text = ""
                    }
                }
            }
        }

        ListView {
            id: configList
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: 200
            clip: true
            model: root.configNames

            ScrollBar.vertical: ScrollBar {
                policy: configList.contentHeight > configList.height
                        ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
            }

            delegate: RowLayout {
                width: ListView.view.width
                height: 40

                ItemDelegate {
                    Layout.fillWidth: true
                    height: parent.height
                    text: modelData.label
                }

                Button {
                    Layout.preferredWidth: 32
                    Layout.preferredHeight: 32
                    text: "✎"
                    font.pixelSize: 16
                    flat: true
                    onClicked: {
                        renameDialog.targetConfigName = modelData.value;
                        renameDialog.newName = modelData.label;
                        renameDialog.open();
                    }
                }

                Button {
                    Layout.preferredWidth: 32
                    Layout.preferredHeight: 32
                    text: "×"
                    font.pixelSize: 18
                    flat: true
                    enabled: root.configNames.length > 1
                    visible: root.configNames.length > 1
                    onClicked: {
                        deleteConfirmDialog.targetConfigName = modelData.value;
                        deleteConfirmDialog.open();
                    }
                }
            }
        }

        Button {
            Layout.alignment: Qt.AlignRight
            text: Tr.t("ui.close")
            onClicked: root.close()
        }
    }

    Dialog {
        id: renameDialog
        modal: true
        title: Tr.t("config.renameTitle")
        width: 360
        closePolicy: Popup.NoAutoClose
        anchors.centerIn: Overlay.overlay

        property string targetConfigName: ""
        property string newName: ""

        contentItem: ColumnLayout {
            spacing: 12
            Label { text: Tr.t("config.renamePrompt") }
            TextField {
                id: renameInput
                Layout.fillWidth: true
                text: renameDialog.newName
                onTextChanged: renameDialog.newName = text
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                Button {
                    text: Tr.t("ui.cancel")
                    onClicked: renameDialog.close()
                }
                Button {
                    text: Tr.t("ui.ok")
                    highlighted: true
                    enabled: renameDialog.newName.trim().length > 0
                    onClicked: {
                        var oldName = renameDialog.targetConfigName
                        var newName = renameDialog.newName.trim()
                        ConfigManager.rename(oldName, newName)
                        renameDialog.close()
                    }
                }
            }
        }
    }

    Dialog {
        id: deleteConfirmDialog
        modal: true
        title: Tr.t("config.deleteTitle")
        width: 360
        closePolicy: Popup.NoAutoClose
        anchors.centerIn: Overlay.overlay

        property string targetConfigName: ""

        contentItem: ColumnLayout {
            spacing: 12
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: Tr.t("config.deletePrompt").replace("{name}", deleteConfirmDialog.targetConfigName)
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                Button {
                    text: Tr.t("ui.cancel")
                    onClicked: deleteConfirmDialog.close()
                }
                Button {
                    text: Tr.t("config.delete")
                    highlighted: true
                    onClicked: {
                        var name = deleteConfirmDialog.targetConfigName
                        // 该配置的 tab 若在运行中则拒绝删除
                        var index = TabManager.indexFor(name)
                        if (index >= 0 && !TabManager.closeTab(index)) {
                            deleteConfirmDialog.close()
                            return
                        }
                        ConfigManager.remove(name)
                        deleteConfirmDialog.close()
                    }
                }
            }
        }
    }
}
