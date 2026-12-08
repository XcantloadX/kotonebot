import QtQuick
import QtQuick.Controls
import QtQuick.Window
import QtQuick.Layouts
import KotonebotUi 1.0
import KotonebotUi.Dialogs 1.0

ApplicationWindow {
    id: root

    title: Shell.appName
    width: 1100
    height: 680
    minimumWidth: 800
    minimumHeight: 600
    visible: true
    color: palette.window
    font.family: Qt.application.font.family
    flags: Qt.platform.os === "windows"
        ? (Qt.Window | Qt.FramelessWindowHint)
        : Qt.Window

    // ── Per-tab 数据模型 ────────────────────────────────────────
    property var tabList: []
    property int activeTabIndex: 0
    property var activeSettingsCtrl: null
    property var activeProduceCtrl: null

    function _onTabsChanged() {
        tabList = JSON.parse(TabManager.tabsJson())
        activeTabIndex = TabManager.activeTabIndex
        activeSettingsCtrl = TabManager.activeSettingsController
        activeProduceCtrl = TabManager.activeProduceController
    }

    function _onActiveTabChanged() {
        activeTabIndex = TabManager.activeTabIndex
        activeSettingsCtrl = TabManager.activeSettingsController
        activeProduceCtrl = TabManager.activeProduceController
    }

    // 非 controller 注入：清单 tab 的页面没有会话，属性从同名外壳对象与对话框里取。
    function sharedProps(needed) {
        const all = {
            configManagerDialog: configManagerDialog,
            scheduleManagerDialog: scheduleManagerDialog,
            prefsCtrl: typeof PreferencesController !== 'undefined' ? PreferencesController : null
        }
        const picked = {}
        const names = needed || []
        for (let i = 0; i < names.length; i++) {
            if (all[names[i]] !== undefined) picked[names[i]] = all[names[i]]
        }
        return picked
    }

    // tab 的页面条目：补上 QML 地址，并汇总各页声明的属性名。
    function tabPages(tab) {
        const entries = tab && tab.pages ? tab.pages : []
        return entries.map(function (p) {
            return { key: p.key, title: p.title, props: p.props, source: Shell.pageSource(p.key) }
        })
    }

    function tabSharedProps(tab) {
        const names = []
        const entries = tab && tab.pages ? tab.pages : []
        for (let i = 0; i < entries.length; i++) {
            const props = entries[i].props || []
            for (let j = 0; j < props.length; j++) {
                if (names.indexOf(props[j]) < 0) names.push(props[j])
            }
        }
        return root.sharedProps(names)
    }

    function minimizeWindow() {
        root.showMinimized()
    }

    function requestAppClose() {
        if (TabManager.anyRunning) {
            Shell.requestClose()
            return
        }
        if (!root.anyDirty()) {
            Shell.requestClose()
            return
        }
        unsavedDialog.ask(Tr.t("ui.unsaved.action.closeWindow"), function () {
            Shell.requestClose()
        })
    }

    // 关闭 tab：该 tab 有未保存改动时先走确认流程。
    function closeTabConfirmed(index) {
        var sc = TabManager.settingsCtrlAt(index)
        var pc = TabManager.produceCtrlAt(index)
        var dirty = (sc && sc.isDirty()) || (pc && pc.isDirty())
        if (!dirty) {
            TabManager.closeTab(index)
            return
        }
        unsavedDialog.ask(Tr.t("ui.unsaved.action.closeTab"), function () {
            if (sc && sc.isDirty()) sc.save()
            if (pc && pc.isDirty()) pc.save()
            if ((sc && sc.isDirty()) || (pc && pc.isDirty())) return
            TabManager.closeTab(index)
        })
    }

    // ── 未保存更改守卫（页面/窗口切换前确认）───────────────────
    function anyDirty() {
        for (var i = 0; i < tabList.length; i++) {
            var sc = TabManager.settingsCtrlAt(i)
            var pc = TabManager.produceCtrlAt(i)
            if ((sc && sc.isDirty()) || (pc && pc.isDirty())) return true
        }
        return false
    }

    function saveAllDirty() {
        for (var i = 0; i < tabList.length; i++) {
            var sc = TabManager.settingsCtrlAt(i)
            var pc = TabManager.produceCtrlAt(i)
            if (sc && sc.isDirty()) sc.save()
            if (pc && pc.isDirty()) pc.save()
        }
    }

    function discardAllDirty() {
        for (var i = 0; i < tabList.length; i++) {
            var sc = TabManager.settingsCtrlAt(i)
            var pc = TabManager.produceCtrlAt(i)
            if (sc && sc.isDirty()) sc.discard()
            if (pc && pc.isDirty()) pc.discard()
        }
    }

    Connections {
        target: TabManager
        function onTabsChanged() { root._onTabsChanged() }
        function onActiveTabChanged() { root._onActiveTabChanged() }
        function onReadyToCloseTab(index) { root.closeTabConfirmed(index) }
        function onCloseTabBlocked(reason) { Notice.show("error", reason) }
    }

    // ── Splash（启动时显示）─────────────────────────────────────
    // 应用自带启动画面时优先用它（可展示自己的版本号、数据下载进度等），
    // 否则回落到外壳的通用进度条画面。
    Item {
        anchors.fill: parent
        visible: Boot.state !== "ready"
        z: 200

        Loader {
            anchors.fill: parent
            active: Shell.splashSource.length > 0
            source: Shell.splashSource
        }

        Loader {
            anchors.fill: parent
            active: Shell.splashSource.length === 0
            sourceComponent: _defaultSplash
        }
    }

    Component {
        id: _defaultSplash
        SplashOverlay {
            progress: Boot.progress
            message: Boot.stageTitle
        }
    }

    // ── 主内容区（Splash 隐藏后显示）─────────────────────────────
    ColumnLayout {
        visible: Boot.state === "ready"
        anchors.fill: parent
        spacing: 0

        TitleBar {
            id: titleBar
            Layout.fillWidth: true
            onPreferencesRequested: Shell.openPreferences()
            onMinimizeRequested: root.minimizeWindow()
            onCloseRequested: root.requestAppClose()
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: root.activeTabIndex

            Repeater {
                model: root.tabList

                delegate: Item {
                    id: tabSlot
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    // 每个 tab 都装同一个内容容器；tab 只决定标题与页面集合，
                    // 页面多少由清单声明，单页 tab 自动不显示左侧导航。
                    Loader {
                        id: tabContentLoader
                        anchors.fill: parent

                        function load() {
                            if (!tabSlot.modelData) return
                            const pages = root.tabPages(tabSlot.modelData)
                            setSource("KotonebotUi/TabContent.qml", {
                                index: tabSlot.modelData.index,
                                pages: pages,
                                extraProps: root.tabSharedProps(tabSlot.modelData),
                                configManagerDialog: configManagerDialog,
                                scheduleManagerDialog: scheduleManagerDialog
                            })
                        }

                        Component.onCompleted: load()
                    }
                }
            }
        }
    }

    ModalHost {
        anchors.fill: parent
        z: 150
    }

    ConfigManagerDialog {
        id: configManagerDialog
        onClosed: Shell.closeConfigManager()

        Connections {
            target: Shell
            function onConfigManagerOpenChanged() {
                if (Shell.configManagerOpen) {
                    configManagerDialog.open()
                } else {
                    configManagerDialog.close()
                }
            }
        }
    }

    ScheduleManagerDialog {
        id: scheduleManagerDialog
        z: 121
    }

    // ── 未保存更改确认对话框 ──────────────────────────────────
    Dialog {
        id: unsavedDialog
        modal: true
        title: Tr.t("ui.unsaved.title")
        standardButtons: Dialog.NoButton
        width: 420
        anchors.centerIn: Overlay.overlay

        property string actionLabel: ""
        property var pendingRunner: null

        function ask(label, runner) {
            actionLabel = label
            pendingRunner = runner
            open()
        }

        function clearPending() {
            pendingRunner = null
        }

        function runPending() {
            var runner = pendingRunner
            clearPending()
            if (typeof runner === "function") runner()
        }

        contentItem: ColumnLayout {
            spacing: 12

            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: Tr.tf("ui.unsaved.content", { action: unsavedDialog.actionLabel })
            }

            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 8

                Button {
                    text: Tr.t("ui.unsaved.cancel")
                    onClicked: {
                        unsavedDialog.clearPending()
                        unsavedDialog.close()
                    }
                }

                Button {
                    text: Tr.t("ui.unsaved.discard")
                    onClicked: {
                        unsavedDialog.close()
                        root.discardAllDirty()
                        unsavedDialog.runPending()
                    }
                }

                Button {
                    text: Tr.t("ui.unsaved.save")
                    highlighted: true
                    onClicked: {
                        unsavedDialog.close()
                        root.saveAllDirty()
                        if (root.anyDirty()) {
                            unsavedDialog.open()
                            return
                        }
                        unsavedDialog.runPending()
                    }
                }
            }
        }
    }

    NoticeHost {
        id: noticeHost
    }

    onClosing: function(close) {
        if (Shell.closeAllowed) {
            close.accepted = true
            return
        }
        close.accepted = false
        root.requestAppClose()
    }

    Component.onCompleted: {
        _onTabsChanged()
    }
}
