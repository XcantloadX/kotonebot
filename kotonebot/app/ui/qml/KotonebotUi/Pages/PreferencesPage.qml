import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import KotonebotUi 1.0
import KotonebotUi.Components 1.0


PageContainer {
    id: root
    title: Tr.t("page.preferences.title")

    titleRightContent: Rectangle {
        visible: root.dirty
        color: "#FFEBE9"
        border.color: "#DC3545"
        radius: 4
        implicitHeight: 32
        width: unsavedLabel.implicitWidth + 16

        Label {
            id: unsavedLabel
            text: Tr.t("preferences.unsavedLabel")
            color: "#DC3545"
            font.bold: true
            anchors.centerIn: parent
        }
    }

    headerActions: Button {
        text: Tr.t("ui.save")
        highlighted: true
        enabled: root.dirty
        onClicked: root.save()
    }

    required property var prefsCtrl
    property var config: ({})
    property bool dirty: false
    property var languageOptions: []

    Component {
        id: sectionLoaderComponent

        Loader {
            property var sectionSource
            property var sectionProps
            Layout.fillWidth: true

            Component.onCompleted: setSource(sectionSource, sectionProps)
        }
    }

    Component.onCompleted: {
        var parsedLanguages = JSON.parse(Shell.languageOptionsJson || "[]")
        var opts = []
        for (var li = 0; li < parsedLanguages.length; li++) {
            opts.push({ label: parsedLanguages[li].label, value: parsedLanguages[li].value })
        }
        root.languageOptions = opts

        var sections = JSON.parse(Shell.preferenceSectionsJson || "[]")
        for (var i = 0; i < sections.length; i++) {
            var available = { prefsCtrl: root.prefsCtrl }
            var picked = {}
            var names = sections[i].props || []
            for (var pi = 0; pi < names.length; pi++) {
                if (available[names[pi]] !== undefined) picked[names[pi]] = available[names[pi]]
            }
            sectionLoaderComponent.createObject(sectionsContainer, {
                sectionSource: sections[i].source,
                sectionProps: picked
            })
        }
        root.loadConfig()
    }

    function _get(path) {
        var parts = path.split('.')
        var obj = root.config
        for (var i = 0; i < parts.length; i++) {
            if (obj === undefined || obj === null) return undefined
            obj = obj[parts[i]]
        }
        return obj
    }

    function _set(path, value) {
        root.prefsCtrl.setField(path, value)
    }

    function save() {
        root.prefsCtrl.save()
    }

    function hasUnsavedChanges() {
        return root.prefsCtrl.isDirty()
    }

    function discardChanges() {
        root.prefsCtrl.discard()
    }

    function saveChanges() {
        root.prefsCtrl.save()
    }

    function loadConfig() {
        root.config = root.prefsCtrl.config
        root.dirty = root.prefsCtrl.isDirty()
    }

    Connections {
        target: root.prefsCtrl
        function onConfigChanged() { root.loadConfig() }
        function onDirtyChanged(d) { root.dirty = d }
        function onOperationSucceeded(msg) { Notice.show("success", msg) }
        function onOperationFailed(msg) { Notice.show("error", msg) }
    }

    ScrollView {
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        ColumnLayout {
            width: parent.width
            spacing: 16

            FormGroupBox {
                title: Tr.t("preferences.telemetry")
                Layout.fillWidth: true

                FormCheckBox {
                    label: Tr.t("preferences.telemetry.sentry")
                    value: root._get("telemetry.sentry") === true
                    onUserToggled: function(checked) { root._set("telemetry.sentry", checked) }
                }

                FormCheckBox {
                    label: Tr.t("preferences.telemetry.screenshot")
                    value: root._get("telemetry.upload_screenshot") === true
                    onUserToggled: function(checked) { root._set("telemetry.upload_screenshot", checked) }
                }

                FormCheckBox {
                    label: Tr.t("preferences.telemetry.statics")
                    value: root._get("telemetry.statics") === true
                    onUserToggled: function(checked) { root._set("telemetry.statics", checked) }
                }
            }

            FormGroupBox {
                title: Tr.t("preferences.group.interface")
                Layout.fillWidth: true

                FormComboBox {
                    label: Tr.t("preferences.language")
                    value: root._get("interface.language") || "auto"
                    options: root.languageOptions
                    onUserSelected: function(v) { Shell.setLanguage(v) }
                }

                FormComboBox {
                    label: Tr.t("preferences.windowStyle")
                    value: root._get("interface.window_style") || ""
                    options: [
                        { label: Tr.t("preferences.windowStyle.auto"), value: "" },
                        { label: Tr.t("preferences.windowStyle.mica"), value: "mica" },
                        { label: Tr.t("preferences.windowStyle.blur"), value: "blur" },
                        { label: Tr.t("preferences.windowStyle.acrylic"), value: "acrylic" },
                        { label: Tr.t("preferences.windowStyle.solid"), value: "solid" },
                    ]
                    onUserSelected: function(v) { root._set("interface.window_style", v) }
                }

                FormComboBox {
                    label: Tr.t("preferences.colorScheme")
                    value: root._get("interface.color_scheme") || "auto"
                    options: [
                        { label: Tr.t("preferences.colorScheme.auto"), value: "auto" },
                        { label: Tr.t("preferences.colorScheme.light"), value: "light" },
                        { label: Tr.t("preferences.colorScheme.dark"), value: "dark" },
                    ]
                    onUserSelected: function(v) { root._set("interface.color_scheme", v) }
                }

                FormComboBox {
                    label: Tr.t("preferences.field.startupPage")
                    value: root._get("interface.startup_page") || "last_opened"
                    options: [
                        { label: Tr.t("preferences.startupPage.overview"), value: "overview" },
                        { label: Tr.t("preferences.startupPage.lastOpened"), value: "last_opened" },
                    ]
                    onUserSelected: function(v) { root._set("interface.startup_page", v) }
                }

                FormComboBox {
                    label: Tr.t("preferences.field.themeColor")
                    value: root._get("interface.theme_color") || ""
                    options: [
                        { label: Tr.t("preferences.colorScheme.auto"), value: "" },
                        { label: Tr.t("preferences.theme.blue"), value: "#0078d4" },
                        { label: Tr.t("preferences.theme.red"), value: "#e81123" },
                        { label: Tr.t("preferences.theme.green"), value: "#107c10" },
                        { label: Tr.t("preferences.theme.orange"), value: "#ff8c00" },
                        { label: Tr.t("preferences.theme.purple"), value: "#5c2d91" },
                        { label: Tr.t("preferences.theme.cyan"), value: "#00b7c3" },
                        { label: Tr.t("preferences.theme.indigo"), value: "#6b69d6" },
                        { label: Tr.t("preferences.theme.graphite"), value: "#4a5459" },
                    ]
                    onUserSelected: function(v) { root._set("interface.theme_color", v || null) }
                }
            }

            ColumnLayout {
                id: sectionsContainer
                Layout.fillWidth: true
                spacing: 12
            }

            FormGroupBox {
                title: Tr.t("preferences.notify")
                Layout.fillWidth: true

                FormCheckBox {
                    label: Tr.t("preferences.notify.system")
                    value: root._get("notify.system") === true
                    onUserToggled: function(checked) { root._set("notify.system", checked) }
                }

                FormCheckBox {
                    label: Tr.t("preferences.notify.push")
                    value: root._get("notify.push.enabled") === true
                    onUserToggled: function(checked) { root._set("notify.push.enabled", checked) }
                }

                FormComboBox {
                    label: Tr.t("preferences.notify.pushType")
                    visible: root._get("notify.push.enabled") === true
                    value: root._get("notify.push.data.type") || "custom"
                    options: [
                        { label: Tr.t("preferences.notify.pushCustom"), value: "custom" },
                        { label: "Discord Webhook", value: "discord" },
                    ]
                    onUserSelected: function(v) {
                        if (v === "discord") {
                            root._set("notify.push.data", { type: "discord", webhook_url: "" })
                        } else {
                            root._set("notify.push.data", { type: "custom", command: "" })
                        }
                    }
                }

                FormTextField {
                    label: Tr.t("preferences.notify.pushCustom")
                    placeholder: Tr.t("preferences.notify.pushCommandPlaceholder")
                    visible: root._get("notify.push.enabled") === true && root._get("notify.push.data.type") === "custom"
                    value: root._get("notify.push.data.command") || ""
                    onUserEdited: function(v) { root._set("notify.push.data.command", v) }
                }

                FormTextField {
                    label: "Webhook URL"
                    placeholder: "https://discord.com/api/webhooks/..."
                    visible: root._get("notify.push.enabled") === true && root._get("notify.push.data.type") === "discord"
                    value: root._get("notify.push.data.webhook_url") || ""
                    onUserEdited: function(v) { root._set("notify.push.data.webhook_url", v) }
                }
            }

            FormGroupBox {
                title: Tr.t("preferences.group.hotkeys")
                Layout.fillWidth: true

                HotkeyField {
                    label: Tr.t("hotkey.label.start")
                    value: root._get("hotkeys.start") || ""
                    onUserCommitted: { root._set("hotkeys.start", newValue) }
                }

                HotkeyField {
                    label: Tr.t("hotkey.label.stop")
                    value: root._get("hotkeys.stop") || ""
                    onUserCommitted: { root._set("hotkeys.stop", newValue) }
                }
            }
        }
    }
}
