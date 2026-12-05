# -*- coding: utf-8 -*-
"""米家：通过 Home Assistant 控制米家设备开关。"""
from __future__ import annotations

from PySide6 import QtCore, QtGui

from ...core.config import cfg
from ..theme import G, W, theme, ui_font
from ..widgets import Hoverable, IconButton, Label, ScrollArea, hbox, painter, vbox
from .base import Page

Qt = QtCore.Qt


class DeviceRow(Hoverable):
    """设备行：名称 + 状态小字 + 右侧开关（整行可点，点开关区域也可）。"""
    toggled = QtCore.Signal(str)          # entity_id

    def __init__(self, ent: dict, parent=None):
        super().__init__(parent)
        self.ent = dict(ent)
        self.setFixedHeight(44)

    def set_ent(self, ent: dict):
        self.ent = dict(ent)
        self.update()

    def _switch_rect(self) -> QtCore.QRectF:
        return QtCore.QRectF(self.width() - 52, (self.height() - 24) / 2, 42, 24)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self._press.to(0)
            self._kick()
            self.toggled.emit(str(self.ent.get("id") or ""))
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = painter(self)
        r = QtCore.QRectF(self.rect()).adjusted(1, 1, -1, -1)
        s = self.press_scale()
        p.translate(r.center())
        p.scale(s, s)
        p.translate(-r.center())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.card(1.0 + 0.6 * self._hover.x))
        p.drawRoundedRect(r, 14, 14)

        on = bool(self.ent.get("on"))
        state = str(self.ent.get("state") or "")
        state_text = "开" if on else ("关" if state == "off" else state)
        sw = self._switch_rect()
        tx = r.x() + 14
        tw = sw.left() - 8 - tx
        p.setFont(ui_font(13, W.Medium))
        p.setPen(theme.text())
        fm = QtGui.QFontMetrics(p.font())
        p.drawText(QtCore.QRectF(tx, r.y() + 5, tw, 19), Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(str(self.ent.get("name") or self.ent.get("id") or ""),
                                 Qt.TextElideMode.ElideRight, int(tw)))
        p.setFont(ui_font(11))
        p.setPen(theme.text3())
        p.drawText(QtCore.QRectF(tx, r.y() + 23, tw, 15), Qt.AlignmentFlag.AlignVCenter, state_text)

        # 右侧开关：开 = 主题强调色，关 = 灰轨（不用涨跌色）
        p.setBrush(theme.on_color() if on else theme.track())
        p.drawRoundedRect(sw, sw.height() / 2, sw.height() / 2)
        knob = 18.0
        kx = (sw.right() - 3 - knob) if on else (sw.x() + 3)
        p.setBrush(QtGui.QColor("#ffffff") if on else theme.card())
        p.drawEllipse(QtCore.QRectF(kx, sw.y() + 3, knob, knob))


class MihomePage(Page):
    key, glyph, title, height = "mihome", G.POWER, "米家", 330

    def __init__(self, ctx):
        super().__init__(ctx)
        self.rows: list[DeviceRow] = []
        self._configured = False
        self.status = Label("", 11.5, level=3)
        refresh = IconButton(G.REFRESH, 28, 12, "刷新")
        refresh.clicked.connect(lambda: ctx.mihome.refresh())
        head = hbox(self.status, None, refresh, spacing=6)

        self.empty = Label("", 13, level=2, align=Qt.AlignmentFlag.AlignCenter, wrap=True)
        self.scroll = ScrollArea()
        self.box = vbox(spacing=6)
        self.scroll.inner.setLayout(self.box)
        self.scroll.hide()
        self.setLayout(vbox(head, (self.scroll, 1), self.empty, spacing=8))

    # ---------- 数据 ----------
    def set_data(self, d: dict):
        self._configured = bool(str(cfg.get("mihome.base_url") or "").strip()) and \
            bool(str(cfg.get("mihome.token") or "").strip())
        if not self._configured:
            self.status.setText("未配置")
            self.empty.setText("未配置 Home Assistant\n在 config.json 填写 mihome.base_url 和 mihome.token 后点刷新")
            self.empty.show()
            self.scroll.hide()
            self._clear_rows()
            return
        if not d.get("ok"):
            err = str(d.get("error") or "未知错误")
            self.status.setText(f"连接失败: {err}")
            if not self.rows:
                self.empty.setText(err)
                self.empty.show()
                self.scroll.hide()
            return
        ents = list(d.get("entities") or [])
        self.status.setText(f"{len(ents)} 台设备")
        if not ents:
            self.empty.setText("没有发现可开关设备")
            self.empty.show()
            self.scroll.hide()
            self._clear_rows()
            return
        self.empty.hide()
        self.scroll.show()
        self._rebuild(ents)

    def _clear_rows(self):
        while self.box.count():
            it = self.box.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        self.rows = []

    def _rebuild(self, ents: list[dict]):
        # id 集合没变就原地更新状态（轮询时不打断 hover）；变了才整表重建
        if [e.get("id") for e in ents] == [r.ent.get("id") for r in self.rows]:
            for r, e in zip(self.rows, ents):
                r.set_ent(e)
            return
        self._clear_rows()
        for e in ents:
            row = DeviceRow(e)
            row.toggled.connect(lambda eid=str(e.get("id")): self.ctx.mihome.toggle(eid))
            self.box.addWidget(row)
            self.rows.append(row)
        self.box.addStretch(1)

    def on_show(self):
        super().on_show()
        self.ctx.mihome.refresh()
