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
    // 用 ListModel 做增量更新：打开/关闭一个 tab 只增删它自己那一行，已有
    // tab 的槽位不会被销毁重建。此前用 var 数组整体替换，每次增删都会把所有
    // tab 的页面重新实例化（成本随已打开 tab 数线性增长）。
    ListModel { id: tabModel }

    property int currentPageIndex: 0
    property var activeSettingsCtrl: null
    property var activeProduceCtrl: null
    property var pendingUnsavedRunner: null
    property string pendingUnsavedLabel: ''

    function _tabRow(tab) {
        return {
            tabKey: tab.key || '',
            kind: tab.kind || '',
            title: tab.title || '',
            titleKey: tab.titleKey || '',
            icon: tab.icon || '',
            closable: tab.closable === true,
            isActive: tab.isActive === true,
            pagesJson: JSON.stringify(tab.pages || [])
        }
    }

    function _rebuildTabs(rows) {
        tabModel.clear()
        for (var i = 0; i < rows.length; ++i) tabModel.append(_tabRow(rows[i]))
    }

    function _updateTabRow(index, tab) {
        var row = tabModel.get(index)
        if (!row) return
        if (row.title !== (tab.title || '')) tabModel.setProperty(index, 'title', tab.title || '')
        if (row.isActive !== (tab.isActive === true)) tabModel.setProperty(index, 'isActive', tab.isActive === true)
    }

    function _rowIdMatches(row, tab) {
        return row.tabKey === (tab.key || '') && row.kind === (tab.kind || '')
    }

    function _onTabsChanged() {
        var rows = JSON.parse(TabManager.tabsJson())
        var count = tabModel.count

        // 用「公共前缀 + 公共后缀」定位增删区间：只动变化的那几行，
        // 其余 tab 的槽位与页面原样保留。增删交叠时退化为整表重建。
        var prefix = 0
        while (prefix < count && prefix < rows.length && _rowIdMatches(tabModel.get(prefix), rows[prefix])) ++prefix
        var suffix = 0
        while (suffix < count - prefix && suffix < rows.length - prefix &&
               _rowIdMatches(tabModel.get(count - 1 - suffix), rows[rows.length - 1 - suffix])) ++suffix

        var removed = count - prefix - suffix
        var inserted = rows.length - prefix - suffix

        if (removed === 0) {
            for (var i = prefix; i < rows.length - suffix; ++i) tabModel.insert(i, _tabRow(rows[i]))
        } else if (inserted === 0) {
            for (var i = prefix + removed - 1; i >= prefix; --i) tabModel.remove(i)
        } else if (removed !== inserted) {
            _rebuildTabs(rows)
            return
        } else {
            for (var i = prefix; i < prefix + inserted; ++i) tabModel.set(i, _tabRow(rows[i]))
        }

        for (var i = 0; i < rows.length; ++i) _updateTabRow(i, rows[i])

        currentPageIndex = TabManager.activeIndex
        activeSettingsCtrl = TabManager.activeSettingsController
        activeProduceCtrl = TabManager.activeProduceController
    }

    function _onActiveTabChanged() {
        currentPageIndex = TabManager.activeIndex
        activeSettingsCtrl = TabManager.activeSettingsController
        activeProduceCtrl = TabManager.activeProduceController
    }

    // 非 controller 注入：清单 tab 的页面没有会话，属性从同名外壳对象与对话框里取。
    function sharedProps(needed) {
        const all = {
            configManagerDialog: configManagerDialog,
            scheduleManagerDialog: scheduleManagerDialog,
            prefsCtrl: Shell.preferencesCtrl
        }
        const picked = {}
        const names = needed || []
        for (let i = 0; i < names.length; i++) {
            if (all[names[i]] !== undefined) picked[names[i]] = all[names[i]]
        }
        return picked
    }

    // tab 的页面条目：补上 QML 地址，并汇总各页声明的属性名。
    function tabPages(row) {
        const entries = row ? JSON.parse(row.pagesJson || '[]') : []
        return entries.map(function (p) {
            return { key: p.key, title: p.title, titleKey: p.titleKey || '',
                     props: p.props, source: Shell.pageSource(p.key) }
        })
    }

    function tabSharedProps(row) {
        const names = []
        const entries = row ? JSON.parse(row.pagesJson || '[]') : []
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
        root.askUnsaved(Tr.t("ui.unsaved.action.closeWindow"), function () {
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
        root.askUnsaved(Tr.t("ui.unsaved.action.closeTab"), function () {
            if (sc && sc.isDirty()) sc.save()
            if (pc && pc.isDirty()) pc.save()
            if ((sc && sc.isDirty()) || (pc && pc.isDirty())) return
            TabManager.closeTab(index)
        })
    }

    // ── 未保存更改守卫（页面/窗口切换前确认）───────────────────
    function anyDirty() {
        for (var i = 0; i < tabModel.count; i++) {
            var sc = TabManager.settingsCtrlAt(i)
            var pc = TabManager.produceCtrlAt(i)
            if ((sc && sc.isDirty()) || (pc && pc.isDirty())) return true
        }
        return false
    }

    function saveAllDirty() {
        for (var i = 0; i < tabModel.count; i++) {
            var sc = TabManager.settingsCtrlAt(i)
            var pc = TabManager.produceCtrlAt(i)
            if (sc && sc.isDirty()) sc.save()
            if (pc && pc.isDirty()) pc.save()
        }
    }

    function discardAllDirty() {
        for (var i = 0; i < tabModel.count; i++) {
            var sc = TabManager.settingsCtrlAt(i)
            var pc = TabManager.produceCtrlAt(i)
            if (sc && sc.isDirty()) sc.discard()
            if (pc && pc.isDirty()) pc.discard()
        }
    }

    function showUnsavedModal() {
        Modal.show(
            Tr.t("ui.unsaved.title"),
            Tr.tf("ui.unsaved.content", { action: root.pendingUnsavedLabel }),
            [
                { text: Tr.t("ui.unsaved.cancel"), value: "cancel" },
                { text: Tr.t("ui.unsaved.discard"), value: "discard" },
                { text: Tr.t("ui.unsaved.save"), value: "save" }
            ],
            "",
            null,
            "richText",
            420,
            "manual"
        )
    }

    function askUnsaved(label, runner) {
        root.pendingUnsavedLabel = label
        root.pendingUnsavedRunner = runner
        root.showUnsavedModal()
    }

    function handleUnsavedResponse(value) {
        if (root.pendingUnsavedRunner === null) return
        var runner = root.pendingUnsavedRunner
        root.pendingUnsavedRunner = null

        if (value === "discard") {
            root.discardAllDirty()
            if (runner) runner()
            return
        }
        if (value !== "save") return

        root.saveAllDirty()
        if (root.anyDirty()) {
            root.pendingUnsavedRunner = runner
            root.showUnsavedModal()
            return
        }
        if (runner) runner()
    }

    Connections {
        target: TabManager
        function onTabsChanged() { root._onTabsChanged() }
        function onActiveTabChanged() { root._onActiveTabChanged() }
        function onReadyToCloseTab(index) { root.closeTabConfirmed(index) }
        function onCloseTabBlocked(reason) { Notice.show("error", reason) }
    }

    Connections {
        target: Modal
        function onButtonChosen(value) { root.handleUnsavedResponse(value) }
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
            currentIndex: root.currentPageIndex

            Repeater {
                model: tabModel

                delegate: Item {
                    id: tabSlot
                    required property int index
                    required property string tabKey
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    // 每个 tab 都装同一个内容容器；tab 只决定标题与页面集合，
                    // 页面多少由清单声明，单页 tab 自动不显示左侧导航。
                    // 内容按 tab 标识（tabKey）缓存：行被增删导致 index 变化时，
                    // 只有真的换了 tab 才重新加载。
                    Loader {
                        id: tabContentLoader
                        anchors.fill: parent
                        property string loadedKey: ""

                        function load() {
                            var row = tabModel.get(tabSlot.index)
                            if (!row || !row.tabKey) return
                            if (row.tabKey === loadedKey) return
                            loadedKey = row.tabKey
                            setSource("KotonebotUi/TabContent.qml", {
                                tabKey: row.tabKey,
                                pages: root.tabPages(row),
                                extraProps: root.tabSharedProps(row),
                                configManagerDialog: configManagerDialog,
                                scheduleManagerDialog: scheduleManagerDialog
                            })
                        }

                        Component.onCompleted: load()
                    }

                    // 语言切换后整页重建：Tr.t 是函数调用，普通绑定不会因 languageChanged 重求值。
                    Connections {
                        target: Shell
                        function onLanguageChanged() {
                            tabContentLoader.loadedKey = ""
                            Qt.callLater(tabContentLoader.load)
                        }
                    }

                    // 行被增删导致 index 变化时，只有真的换了 tab 才重新加载
                    Connections {
                        target: tabSlot
                        function onIndexChanged() { tabContentLoader.load() }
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

    // 定时调度只在清单声明了 schedule_store 时才存在，未声明的应用不创建这个对话框。
    readonly property var scheduleManagerDialog: scheduleManagerLoader.item

    Loader {
        id: scheduleManagerLoader
        active: Shell.hasSchedule
        sourceComponent: Component {
            ScheduleManagerDialog {
                z: 121
            }
        }
    }

    Dialog {
        id: telemetryDialog
        modal: true
        visible: Shell.telemetryConsentRequired && Boot.state === 'ready'
        closePolicy: Popup.NoAutoClose
        title: Tr.t('telemetry.title')
        standardButtons: Dialog.OkButton
        width: 420
        anchors.centerIn: Overlay.overlay

        onAccepted: Shell.setTelemetryConsent(
            sentrySwitch.checked,
            screenshotSwitch.checked,
            staticsSwitch.checked
        )

        contentItem: ColumnLayout {
            spacing: 12

            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: Tr.t('telemetry.description')
            }

            Switch {
                id: sentrySwitch
                checked: Shell.sentryEnabled
                text: Tr.t('telemetry.sentry')
            }

            RowLayout {
                spacing: 8

                Switch {
                    id: screenshotSwitch
                    checked: Shell.screenshotEnabled
                    text: Tr.t('telemetry.screenshot')
                }

                HelpTip {
                    richText: Tr.t('telemetry.screenshotHelp')
                }
            }

            Switch {
                id: staticsSwitch
                checked: Shell.staticsEnabled
                text: Tr.t('telemetry.statics')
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
