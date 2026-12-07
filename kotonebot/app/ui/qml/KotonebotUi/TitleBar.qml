import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import KotonebotUi 1.0 as App

// 主窗口标题栏：TabStrip + PageHeader（双模式）+ WindowControls。
Item {
    id: root

    readonly property int _stripH: 8
    readonly property int _tabH: 34
    height: _stripH + _tabH

    readonly property int currentIndex: tabStrip.currentIndex
    property string fullscreenMode: ""

    function setCurrentIndex(index) {
        tabStrip.currentIndex = index
    }

    signal settingsRequested()
    signal backRequested()
    signal minimizeRequested()
    signal closeRequested()

    property var _tabs: []
    function _reloadTabs() {
        root._tabs = JSON.parse(TabManager.tabsJson())
    }
    Component.onCompleted: _reloadTabs()

    Binding {
        target: (typeof tabBarBridge !== 'undefined' && tabBarBridge) ? tabBarBridge : null
        property: "tabInteractiveEnd"
        value: root.fullscreenMode !== "" ? pageHeader.interactiveEnd : tabStrip.interactiveEnd
    }

    Connections {
        target: TabManager
        function onTabsChanged()      { root._reloadTabs() }
        function onActiveTabChanged() { root._reloadTabs() }
    }

    Rectangle {
        anchors.fill: parent
        color: (root.fullscreenMode !== "" && !App.AppTheme.isSolid)
            ? "transparent"
            : App.AppTheme.titleBg
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: root._stripH

            MouseArea {
                anchors.fill: parent
                onPressed: function(event) {
                    event.accepted = true
                    const win = root.Window.window
                    if (win) win.startSystemMove()
                }
            }

            TapHandler {
                onDoubleTapped: {
                    const win = root.Window.window
                    if (!win) return
                    if (win.visibility === Window.Maximized) win.showNormal()
                    else win.showMaximized()
                }
            }
        }

        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: root._tabH

            TabStrip {
                id: tabStrip
                anchors.fill: parent
                visible: root.fullscreenMode === ""
                tabs: root._tabs
                onSettingsRequested: root.settingsRequested()
            }

            PageHeader {
                id: pageHeader
                anchors.fill: parent
                visible: root.fullscreenMode !== ""
                title: Shell.appName
                iconSource: Shell.iconPath
                onBackRequested: root.backRequested()
            }
        }
    }

    WindowControls {
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        window: root.Window.window
        onMinimizeRequested: root.minimizeRequested()
        onCloseRequested: root.closeRequested()
    }
}
