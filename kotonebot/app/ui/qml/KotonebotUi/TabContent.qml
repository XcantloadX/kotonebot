import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import KotonebotUi 1.0 as App

// 单 tab 内容容器：SideNavigationBar + StackLayout（多页面切换）。
// 页面来源由外壳注入（``pages``），控制器由 TabManager 按 tab 索引取；
// 每个页面只拿到自己声明需要的初始属性（``props``），避免多余赋值告警。
Item {
    id: root

    property int index: 0

    property var pages: []
    property var configManagerDialog: null
    property var scheduleManagerDialog: null
    property string fullscreenMode: ""

    readonly property var _pageTitles: pages.map(function (p) { return p.title })

    function controllerProps(needed) {
        const mapping = {
            runCtrl: "run", settingsCtrl: "settings", progressCtrl: "progress",
            logBridge: "log", produceCtrl: "produce", updateCtrl: "update",
            feedbackCtrl: "feedback", prefsCtrl: "preferences"
        }
        const props = {
            configManagerDialog: root.configManagerDialog,
            scheduleManagerDialog: root.scheduleManagerDialog
        }
        for (const key in mapping) {
            try {
                const ctrl = TabManager.ctrlAt(root.index, mapping[key])
                if (ctrl) props[key] = ctrl
            } catch (e) {}
        }
        if (props.settingsCtrl) {
            try {
                props.keepScreenshots =
                    (props.settingsCtrl.config && props.settingsCtrl.config.profile
                        ? props.settingsCtrl.config.profile.keep_screenshots : false) || false
            } catch (e) {}
        }
        const picked = {}
        const names = needed || []
        for (let i = 0; i < names.length; i++) {
            if (props[names[i]] !== undefined) picked[names[i]] = props[names[i]]
        }
        return picked
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        SideNavigationBar {
            id: sideNav
            Layout.fillHeight: true
            Layout.preferredWidth: 200
            visible: root.fullscreenMode === ""
            model: root._pageTitles

            onCurrentChanging: function (index, previousIndex) {
                sideNav.confirmSwitch(index)
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.fullscreenMode === ""
            currentIndex: sideNav.currentIndex

            Repeater {
                model: root.pages

                delegate: Item {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    Loader {
                        anchors.fill: parent
                        function load() {
                            if (!modelData || !modelData.source) return
                            setSource(modelData.source, root.controllerProps(modelData.props))
                        }
                        Component.onCompleted: load()
                    }
                }
            }
        }
    }
}
