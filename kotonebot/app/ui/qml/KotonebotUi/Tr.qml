pragma Singleton

import QtQuick

// 文案单例：QML 里统一写作 Tr.t(key) / Tr.tf(key, params)。
//
// 在 QML 层再包一层的唯一目的，是让「当前语言」这个依赖落在绑定求值里：
// 求值时先读 language，语言一变，所有 Tr.t(...) 的绑定就会重新求值。若直接调
// Python 侧 TextBridge.t()，QML 看不到任何可通知的依赖，切语言后既有绑定不会刷新。
// 取词仍然完全交给 TextBridge，QML 不持有任何文案表。
QtObject {
    id: tr

    readonly property string language: TextBridge.language

    function t(key) {
        const _language = tr.language
        return TextBridge.t(key)
    }

    function tf(key, params) {
        const _language = tr.language
        return TextBridge.tf(key, params)
    }
}
