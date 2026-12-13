import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import KotonebotUi 1.0
import KotonebotUi.Components 1.0

// 任务页：任务列表来自清单声明的任务视图源，启动形态由清单的 TaskLaunchPolicy 决定
// （direct 直接启动、confirm 先确认、configure 先打开应用提供的配置组件）。
// ``runCtrl`` 只用于「运行中」态展示，可缺省；启动路径一律经外壳 Tasks 控制器。
PageContainer {
    id: root
    title: Tr.t("page.tasks.title")

    property var runCtrl: null

    readonly property bool ctrlRunning: runCtrl ? runCtrl.running : false
    readonly property bool ctrlStopping: runCtrl ? runCtrl.isStopping : false
    readonly property var tasks: Tasks.tasksJson

    function launch(taskId) {
        if (root.ctrlRunning) return
        Tasks.launch(taskId)
    }

    function commitConfigure() {
        const dialog = configureDialog
        configureDialog = null
        Tasks.commitConfigure()
        if (dialog && dialog.destroy) dialog.destroy()
    }

    // configure 形态：应用提供一个自带 ``taskId`` 属性的配置组件（通常是 Dialog），
    // 由它自己把配置写回应用侧，页面只在 accepted 时通知外壳继续启动。
    property var configureDialog: null

    function openConfigure(taskId, component) {
        if (!component) return
        closeConfigure()
        const comp = Qt.createComponent(component)
        if (comp.status !== Component.Ready) {
            console.error("任务配置组件加载失败: " + component + "\n" + comp.errorString())
            return
        }
        const dialog = comp.createObject(root, {"taskId": taskId})
        if (!dialog) return
        configureDialog = dialog
        if (dialog.accepted) dialog.accepted.connect(root.commitConfigure)
        if (dialog.open) dialog.open()
    }

    function closeConfigure() {
        const dialog = configureDialog
        if (!dialog) return
        configureDialog = null
        if (dialog.close) dialog.close()
        if (dialog.destroy) dialog.destroy()
    }

    Connections {
        target: Tasks

        function onConfigureRequested(taskId, component) {
            root.openConfigure(taskId, component)
        }
    }

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: parent.width
            spacing: 12

            GroupBox {
                title: Tr.t("tasks.list")
                Layout.fillWidth: true

                Label {
                    objectName: "taskEmptyHint"
                    visible: root.tasks.length === 0
                    text: Tr.t("tasks.empty")
                    opacity: 0.65
                }

                ListView {
                    id: taskList
                    objectName: "taskList"
                    implicitHeight: contentHeight
                    width: parent.width
                    clip: true
                    model: root.tasks
                    spacing: 4

                    delegate: ItemDelegate {
                        required property var modelData
                        required property int index

                        width: taskList.width
                        height: 44

                        contentItem: RowLayout {
                            spacing: 12

                            Button {
                                objectName: "taskStartButton_" + index
                                text: root.ctrlRunning
                                      ? (root.ctrlStopping ? Tr.t("tasks.stopping") : Tr.t("tasks.running"))
                                      : Tr.t("tasks.start")
                                highlighted: !root.ctrlRunning
                                enabled: !root.ctrlRunning
                                onClicked: root.launch(modelData.id)
                            }

                            Label {
                                text: modelData.name
                                font.pixelSize: 15
                                font.weight: Font.Medium
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }

                            Switch {
                                objectName: "taskEnabledSwitch_" + index
                                visible: modelData.toggleable === true
                                text: Tr.t("tasks.enabled")
                                checked: modelData.enabled === true
                                onClicked: Tasks.setEnabled(modelData.id, checked)
                            }
                        }
                    }
                }
            }
        }
    }
}
