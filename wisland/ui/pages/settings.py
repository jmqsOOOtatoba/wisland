# -*- coding: utf-8 -*-
"""岛内设置页：外观 / 收起展开 / 行为开关 / 显示页面 / 运维。即时生效，无页脚按钮。"""
from __future__ import annotations

import os

from PySide6 import QtWidgets

from ...core.config import CONFIG_PATH, DATA_DIR, cfg
from ..theme import G, W, THEME_NAMES, theme
from ..widgets import Card, Label, PillButton, ScrollArea, Segmented, Slider, hbox, vbox
from .base import Page

# 主题短标签（THEME_NAMES 太长，分段控件放不下）
_THEME_SHORT = {
    "auto": "自动",
    "light": "浅色",
    "dark": "深色",
    "rouge": "胭脂",
    "sky": "晴空",
}
_EXPAND_MODES = (("hover", "悬停"), ("always", "常驻"), ("never", "长关"))
_COMPACT_VIEWS = (("clock", "时钟"), ("pet", "小形象"), ("music", "音乐"))
_HOVER_MS_MAX = 500


def _theme_items() -> list[tuple[str, str]]:
    return [(m, _THEME_SHORT.get(m, lab)) for m, lab in THEME_NAMES]


class SettingsPage(Page):
    key, glyph, title, height = "set", G.GEAR, "设置", 380

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self._pages_built = False

        # --- 外观 ---
        self.theme_seg = Segmented([lab for _, lab in _theme_items()])
        self.theme_seg.changed.connect(self._on_theme)

        # --- 收起与展开 ---
        self.compact_seg = Segmented([lab for _, lab in _COMPACT_VIEWS])
        self.compact_seg.changed.connect(self._on_compact)
        self.expand_seg = Segmented([lab for _, lab in _EXPAND_MODES])
        self.expand_seg.changed.connect(self._on_expand)
        self.hover_ms = Label("", 11.5, level=3, num=True)
        self.hover_slider = Slider(G.EYE)
        self.hover_slider.setFixedHeight(28)
        self.hover_slider.moved.connect(self._on_hover)
        self.hover_slider.released.connect(self._on_hover)

        # --- 行为开关 ---
        self.edge_btn = PillButton("", G.PIN, height=30)
        self.edge_btn.clicked.connect(self._toggle_edge)
        self.pt_btn = PillButton("", G.EYE, height=30)
        self.pt_btn.clicked.connect(self._toggle_passthrough)
        self.cap_btn = PillButton("", G.SNIP, height=30)
        self.cap_btn.clicked.connect(self._toggle_capture)
        self.boot_btn = PillButton("", G.POWER, height=30)
        self.boot_btn.clicked.connect(self._toggle_boot)

        # --- 运维 ---
        self.edit_btn = PillButton("编辑配置", G.OPEN, height=30)
        self.edit_btn.clicked.connect(lambda: os.startfile(str(CONFIG_PATH)))  # noqa: S606
        self.reload_btn = PillButton("重新加载", G.REFRESH, height=30)
        self.reload_btn.clicked.connect(self._reload)
        self.data_btn = PillButton("数据目录", G.APPS, height=30)
        self.data_btn.clicked.connect(lambda: os.startfile(str(DATA_DIR)))  # noqa: S606

        # --- 固定卡片 ---
        appearance = Card(radius=16)
        appearance.setLayout(vbox(
            Label("外观", 13.5, W.DemiBold),
            hbox(Label("主题", 12.5, level=2), None, self.theme_seg, spacing=8),
            spacing=8, margins=(14, 10, 14, 10)))

        expand_card = Card(radius=16)
        expand_card.setLayout(vbox(
            Label("收起与展开", 13.5, W.DemiBold),
            hbox(Label("收起态显示", 12.5, level=2), None, self.compact_seg, spacing=8),
            hbox(Label("展开方式", 12.5, level=2), None, self.expand_seg, spacing=8),
            hbox(Label("悬停展开延时", 12.5, level=2), None, self.hover_ms, spacing=8),
            self.hover_slider,
            spacing=8, margins=(14, 10, 14, 10)))

        behavior = Card(radius=16)
        behavior.setLayout(vbox(
            Label("行为开关", 13.5, W.DemiBold),
            self._switch_row("极简细边", "收起时只显示沿边细条", self.edge_btn),
            self._switch_row("可穿透", "鼠标穿过岛体，只响应右键", self.pt_btn),
            self._switch_row("参与截图", "截图 / 录屏中显示灵动岛", self.cap_btn),
            self._switch_row("开机自启", "登录 Windows 后自动运行", self.boot_btn),
            spacing=8, margins=(14, 10, 14, 10)))

        self.pages_card = Card(radius=16)
        self.pages_body = vbox(spacing=6)
        self.pages_card.setLayout(vbox(
            Label("显示页面", 13.5, W.DemiBold),
            Label("关闭后从顶部导航隐藏（主页除外）", 11, level=3),
            self.pages_body,
            spacing=8, margins=(14, 10, 14, 10)))

        ops = Card(radius=16)
        ops.setLayout(vbox(
            Label("运维", 13.5, W.DemiBold),
            hbox(self.edit_btn, self.reload_btn, self.data_btn, spacing=8),
            spacing=8, margins=(14, 10, 14, 10)))

        scroll = ScrollArea()
        scroll.inner.setLayout(vbox(
            appearance, expand_card, behavior, self.pages_card, ops, None,
            spacing=10, margins=(4, 4, 4, 8)))
        self.setLayout(vbox((scroll, 1)))

    # ---------------- 布局小工具 ----------------
    @staticmethod
    def _switch_row(title: str, sub: str, btn: PillButton) -> QtWidgets.QWidget:
        left = vbox(Label(title, 12.5, W.Medium), Label(sub, 10.5, level=3), spacing=1)
        row = QtWidgets.QWidget()
        row.setLayout(hbox(left, None, btn, spacing=8))
        return row

    # ---------------- 分段 / 滑条 ----------------
    def _on_theme(self, i: int):
        mode = _theme_items()[i][0]
        cfg.set("island.theme", mode)
        theme.set_mode(mode)

    def _on_compact(self, i: int):
        view = _COMPACT_VIEWS[i][0]
        cfg.set("island.compact_view", view)
        island = self.island
        if island is not None and getattr(island, "compact", None) is not None:
            island.compact.set_view(view)
            island._kick()

    def _on_expand(self, i: int):
        mode = _EXPAND_MODES[i][0]
        island = self.island
        if island is not None and hasattr(island, "set_expand_mode"):
            # set_expand_mode 内部会写 expand_mode + pinned，无需再 cfg.set
            island.set_expand_mode(mode)
        else:
            cfg.set("island.expand_mode", mode)

    def _on_hover(self, v: float):
        ms = int(round(float(v) * _HOVER_MS_MAX))
        cfg.set("island.hover_expand_ms", ms)
        self._sync_hover(ms)

    def _sync_hover(self, ms: int):
        ms = max(0, min(_HOVER_MS_MAX, int(ms or 0)))
        self.hover_ms.setText(f"{ms} ms")
        self.hover_slider.set_value(ms / _HOVER_MS_MAX, animate=False)

    # ---------------- 开关 ----------------
    @staticmethod
    def _pill_on(btn: PillButton, on: bool):
        btn.set_text("开" if on else "关")
        btn.glyph = G.CHECK if on else G.CLOSE
        btn.update()

    def _toggle_edge(self):
        island = self.island
        if island is None:
            return
        island.set_edge_strip(not island.edge_strip)
        self._pill_on(self.edge_btn, island.edge_strip)

    def _toggle_passthrough(self):
        island = self.island
        if island is None:
            return
        island.set_passthrough(not island.passthrough())
        self._pill_on(self.pt_btn, island.passthrough())

    def _toggle_capture(self):
        island = self.island
        if island is None:
            return
        island.set_capture_visible(not island.capture_visible())
        self._pill_on(self.cap_btn, island.capture_visible())

    def _toggle_boot(self):
        from ...app import autostart_enabled, set_autostart
        on = not autostart_enabled()
        set_autostart(on)
        self._pill_on(self.boot_btn, on)

    def _reload(self):
        ctx = self.ctx
        if ctx is not None and hasattr(ctx, "reload_cfg"):
            ctx.reload_cfg()
            self.on_show()

    # ---------------- 初始反显 ----------------
    def on_show(self):
        super().on_show()
        self._sync_from_cfg()
        self._build_pages()

    def _sync_from_cfg(self):
        mode = cfg.get("island.theme", "auto")
        names = [m for m, _ in _theme_items()]
        self.theme_seg.set_index(names.index(mode) if mode in names else 0, emit=False)

        view = cfg.get("island.compact_view", "clock")
        keys = [k for k, _ in _COMPACT_VIEWS]
        self.compact_seg.set_index(keys.index(view) if view in keys else 0, emit=False)

        island = self.island
        emode = island.expand_mode() if island is not None else cfg.get("island.expand_mode", "hover")
        ekeys = [k for k, _ in _EXPAND_MODES]
        self.expand_seg.set_index(ekeys.index(emode) if emode in ekeys else 0, emit=False)

        try:
            ms = int(round(float(cfg.get("island.hover_expand_ms", 120) or 0)))
        except (TypeError, ValueError):
            ms = 120
        self._sync_hover(ms)

        if island is not None:
            self._pill_on(self.edge_btn, island.edge_strip)
            self._pill_on(self.pt_btn, island.passthrough())
            self._pill_on(self.cap_btn, island.capture_visible())
        else:
            self._pill_on(self.edge_btn, bool(cfg.get("island.edge_strip", False)))
            self._pill_on(self.pt_btn, bool(cfg.get("island.passthrough", False)))
            self._pill_on(self.cap_btn, not bool(cfg.get("island.exclude_from_capture", False)))

        from ...app import autostart_enabled
        try:
            self._pill_on(self.boot_btn, autostart_enabled())
        except OSError:
            self._pill_on(self.boot_btn, False)

    def _build_pages(self):
        """显示页面分区依赖 ctx.pages / island.nav，只在 on_show 时构建。"""
        if self._pages_built:
            return
        ctx = self.ctx
        pages = getattr(ctx, "pages", None) if ctx is not None else None
        if not pages:
            return
        while self.pages_body.count():
            it = self.pages_body.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        for key, page in pages.items():
            if key in ("home", "set"):
                continue
            btn = PillButton("", height=28)
            btn.clicked.connect(lambda _=False, k=key, b=btn: self._toggle_page(k, b))
            # 页面名放左侧行标签；_pill_on 会把按钮文字覆盖成「开/关」，不能靠按钮显示标题
            row = QtWidgets.QWidget()
            row.setLayout(hbox(Label(page.title, 12.5, W.Medium), None, btn, spacing=8))
            self.pages_body.addWidget(row)
            self._pill_on(btn, self._page_enabled(key))
        self.pages_body.addStretch(1)
        self._pages_built = True

    @staticmethod
    def _page_enabled(key: str) -> bool:
        hidden = cfg.get("island.hidden_pages") or []
        return key not in hidden

    def _toggle_page(self, key: str, btn: PillButton):
        ctx = self.ctx
        on = not self._page_enabled(key)
        if ctx is not None and hasattr(ctx, "set_page_enabled"):
            ctx.set_page_enabled(key, on)
        else:
            hidden = list(cfg.get("island.hidden_pages") or [])
            if on:
                hidden = [k for k in hidden if k != key]
            elif key not in hidden:
                hidden.append(key)
            cfg.set("island.hidden_pages", hidden)
        self._pill_on(btn, self._page_enabled(key))
