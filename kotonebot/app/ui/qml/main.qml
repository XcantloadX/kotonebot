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
    property string fullscreenMode: ""  // "", "preferences"
    property int _prevTitleBarIndex: 0
    property bool allowImmediateClose: false
    property var activeSettingsCtrl: null
    property var activeProduceCtrl: null

    function _onTabsChanged() {
        tabList = JSON.parse(TabManager.tabsJson())
        activeTabIndex = TabManager.activeTabIndex
        activeSettingsCtrl = TabManager.activeSettingsController
        activeProduceCtrl = TabManager.activeProduceController
        if (tabList.length === 0) titleBar.setCurrentIndex(0)
        else if (activeTabIndex >= 0) titleBar.setCurrentIndex(1)
    }

    function _onActiveTabChanged() {
        activeTabIndex = TabManager.activeTabIndex
        activeSettingsCtrl = TabManager.activeSettingsController
        activeProduceCtrl = TabManager.activeProduceController
        if (activeTabIndex < 0) titleBar.setCurrentIndex(0)
        else titleBar.setCurrentIndex(1)
    }

    function enterFullscreenMode(mode) {
        _prevTitleBarIndex = titleBar.currentIndex
        titleBar.setCurrentIndex(1)
        fullscreenMode = mode
    }

    function exitFullscreenMode() {
        fullscreenMode = ""
        titleBar.setCurrentIndex(_prevTitleBarIndex)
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
            fullscreenMode: root.fullscreenMode
            onSettingsRequested: root.enterFullscreenMode("preferences")
            onBackRequested: root.exitFullscreenMode()
            onMinimizeRequested: root.minimizeWindow()
            onCloseRequested: root.requestAppClose()
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: titleBar.currentIndex

            // ── index 0: 总览页 ──────────────────────────────────
            Loader {
                id: overviewLoader
                Layout.fillWidth: true
                Layout.fillHeight: true
                function load() {
                    setSource(Shell.overviewSource, {
                        configManagerDialog: configManagerDialog,
                        scheduleManagerDialog: scheduleManagerDialog
                    })
                }
                Component.onCompleted: load()
            }

            // ── index 1: per-tab 内容区 ──────────────────────────
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true

                StackLayout {
                    anchors.fill: parent
                    currentIndex: root.activeTabIndex

                    Repeater {
                        model: root.tabList
                        delegate: TabContent {
                            required property int index
                            pages: Shell.tabPages
                            configManagerDialog: configManagerDialog
                            scheduleManagerDialog: scheduleManagerDialog
                            fullscreenMode: root.fullscreenMode
                        }
                    }
                }

                // ── 全屏模式覆盖层 ─────────────────────────────
                Loader {
                    id: preferencesLoader
                    anchors.fill: parent
                    visible: root.fullscreenMode === "preferences"
                    function load() {
                        setSource(Shell.preferencesSource, { prefsCtrl: PreferencesController })
                    }
                    Component.onCompleted: load()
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
