pragma Singleton
import QtQuick

// 全局主题调色板单例：外壳与应用共用同一份色值，不再各存一份副本。
// 深色状态优先取外壳的 WindowBridge（外壳运行时的唯一来源），
// 无外壳上下文（例如离线渲染单个页面的用例）时回落到系统配色方案。
// 背景样式优先取外壳的 Appearance，其次应用侧注入的 AppThemeController。
// 不使用 palette.windowText（Windows 10 浅色系统主题下值为 #000000，与 FluentWinUI3 暗色 palette 冲突）。
QtObject {
    readonly property bool isDark: (typeof WindowBridge !== "undefined" && WindowBridge !== null)
        ? WindowBridge.dark
        : Application.styleHints.colorScheme === Qt.Dark

    readonly property bool isSolid: {
        if (typeof Appearance !== "undefined" && Appearance !== null)
            return Appearance.windowStyle === "solid"
        if (typeof AppThemeController !== "undefined" && AppThemeController !== null)
            return AppThemeController.windowStyle === "solid"
        return false
    }

    // 前景色（icon / 自定义 Text 颜色）
    readonly property color fg: isDark ? "#ffffff" : "#000000"

    // 悬停背景
    readonly property color hover:       isDark ? Qt.rgba(1,1,1,0.08) : Qt.rgba(0,0,0,0.08)
    readonly property color hoverStrong: isDark ? Qt.rgba(1,1,1,0.15) : Qt.rgba(0,0,0,0.15)

    // 语义色：错误 / 警告 / 成功。与 NoticeHost（Toast）使用同一组色值，保证全应用一致。
    readonly property color error:   isDark ? "#ff99a4" : "#c42b1c"
    readonly property color warning: isDark ? "#fce100" : "#c05a00"
    readonly property color success: isDark ? "#6ccb5f" : "#107c10"

    // TitleBar 背景
    //   solid → 不透明 Fluent 规范色
    //   Mica / acrylic / blur → 5% 半透明叠加，由 DWM 合成背景色
    readonly property color titleBg: isSolid
        ? (isDark ? "#202020" : "#f3f3f3")
        : (isDark ? Qt.rgba(1,1,1,0.05) : Qt.rgba(0,0,0,0.05))

    // 活跃 Tab 卡片背景（比 titleBg 浅一级，形成 Chrome 风格层次感）
    //   solid → 不透明色（与 titleBg 形成明显对比）
    //   Mica / acrylic / blur → 半透明叠加层（比 titleBg 5% 更亮）
    readonly property color tabCardBg: isSolid
        ? (isDark ? "#2d2d2d" : "#ffffff")
        : (isDark ? Qt.rgba(1,1,1,0.10) : Qt.rgba(1,1,1,0.60))

    // 外壳通用语义别名：外壳内置页面与对话框统一引用，避免各自硬编码色值。
    readonly property color bg: isDark ? "#202020" : "#f3f3f3"
    readonly property color divider: isDark ? "#15FFFFFF" : "#0F000000"
    readonly property color fgSecondary: isDark ? "#B0B0B0" : "#5A5A5A"
    readonly property color accent: "#0078D4"

    readonly property color hoverBg: hover
    readonly property color pressedBg: hoverStrong
    readonly property color layer: tabCardBg
    readonly property color chrome: titleBg

    readonly property string fontFamily: Qt.application.font.family
    readonly property string iconFamily: FluentIcons.family
}
