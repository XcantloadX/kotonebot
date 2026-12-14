import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import KotonebotUi 1.0 as App

// 单 tab 内容容器：SideNavigationBar（多页时）+ StackLayout（多页面切换）。
// 页面来源由外壳注入（``pages``），控制器由 TabManager 按 tab 索引取；
// 每个页面只拿到自己声明需要的初始属性（``props``），避免多余赋值告警。
Item {
    id: root

    property string tabKey: ""

    property var pages: []
    property var extraProps: ({})
    property var configManagerDialog: null
    property var scheduleManagerDialog: null

    // 页标题按文案键现算：``Shell.textRevision`` 是绑定依赖，切语言后自动重新解析。
    readonly property var _pageTitles: (Shell.textRevision, pages.map(function (p) {
        return p.titleKey ? Tr.t(p.titleKey) : p.title
    }))

    function controllerProps(needed) {
        const mapping = {
            runCtrl: "run", settingsCtrl: "settings", progressCtrl: "progress",
            logBridge: "log", produceCtrl: "produce", updateCtrl: "update",
            feedbackCtrl: "feedback"
        }
        const props = Object.assign({}, root.extraProps)
        props.configManagerDialog = root.configManagerDialog
        props.scheduleManagerDialog = root.scheduleManagerDialog
        for (const key in mapping) {
            try {
                const ctrl = TabManager.ctrlAtKey(root.tabKey, mapping[key])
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
            visible: root.pages.length > 1
            model: root._pageTitles

            onCurrentChanging: function (index, previousIndex) {
                sideNav.confirmSwitch(index)
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: sideNav.currentIndex

            Repeater {
                model: root.pages

                delegate: Item {
                    id: pageSlot
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    // 只实例化当前可见的页；页被访问过一次后保持加载（切回时不再重建），
                    // 这样新建 tab 的代价只等于「首页」而不是全部页面。
                    Loader {
                        id: pageLoader
                        anchors.fill: parent
                        property bool everLoaded: false
                        active: sideNav.currentIndex === pageSlot.index || everLoaded

                        function load() {
                            if (everLoaded) return
                            if (!modelData || !modelData.source) return
                            everLoaded = true
                            setSource(modelData.source, root.controllerProps(modelData.props))
                        }

                        onActiveChanged: {
                            if (active) load()
                        }
                        Component.onCompleted: {
                            if (active) load()
                        }
                    }
                }
            }
        }
    }
}
