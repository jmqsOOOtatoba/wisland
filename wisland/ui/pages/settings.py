# -*- coding: utf-8 -*-
"""岛内设置页：外观 / 收起展开 / 行为开关 / 邮件 / 翻译 / 显示页面 / 运维。即时生效，无页脚按钮。"""
from __future__ import annotations

import os
import webbrowser

from PySide6 import QtGui, QtWidgets

from ...core.bg import run_bg
from ...core.config import CONFIG_PATH, DATA_DIR, cfg
from ...services.mailcheck import MailCheckService
from ..theme import G, W, THEME_NAMES, theme
from ..widgets import Card, Label, LineEdit, PillButton, ScrollArea, Segmented, Slider, hbox, vbox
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
# 常见邮箱 IMAP 服务器（下拉选择，也可在输入框手动改）
_IMAP_SERVERS = (
    ("QQ 邮箱", "imap.qq.com"),
    ("163 邮箱", "imap.163.com"),
    ("126 邮箱", "imap.126.com"),
    ("Outlook", "outlook.office365.com"),
    ("Gmail", "imap.gmail.com"),
    ("iCloud", "imap.mail.me.com"),
    ("新浪邮箱", "imap.sina.cn"),
    ("腾讯企业邮", "imap.exmail.qq.com"),
    ("网易企业邮", "imap.qiye.163.com"),
)
# 翻译服务商预设：(id, 显示名, 默认 base_url, 默认 model, 密钥申请页)；字段均可手动改
_TRANSLATE_PROVIDERS = (
    ("deepseek", "DeepSeek 深度求索", "https://api.deepseek.com", "deepseek-flash",
     "https://platform.deepseek.com"),
    ("dashscope", "阿里云百炼·通义千问", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus",
     "https://bailian.console.aliyun.com"),
    ("zhipu", "智谱 GLM", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash",
     "https://open.bigmodel.cn"),
    ("moonshot", "月之暗面 Kimi", "https://api.moonshot.cn/v1", "moonshot-v1-8k",
     "https://platform.moonshot.cn"),
    ("siliconflow", "硅基流动", "https://api.siliconflow.cn/v1", "Qwen/Qwen2.5-7B-Instruct",
     "https://cloud.siliconflow.cn"),
    ("volcark", "火山方舟·豆包", "https://ark.cn-beijing.volces.com/api/v3", "doubao-seed-1-6",
     "https://console.volcengine.com/ark"),
    ("hunyuan", "腾讯混元", "https://api.hunyuan.cloud.tencent.com/v1", "hunyuan-turbos",
     "https://console.cloud.tencent.com/hunyuan"),
    ("baidu", "百度千帆·文心", "https://qianfan.baidubce.com/v2", "ernie-4.0-turbo-8k",
     "https://console.bce.baidu.com/qianfan"),
    ("minimax", "MiniMax", "https://api.minimax.chat/v1", "MiniMax-Text-01",
     "https://platform.minimaxi.com"),
    ("spark", "讯飞星火", "https://spark-api-open.xf-yun.com/v1", "generalv3.5",
     "https://console.xfyun.cn"),
    ("lingyi", "零一万物 Yi", "https://api.lingyiwanxi.com/v1", "yi-lightning",
     "https://platform.lingyiwanxi.com"),
    ("custom", "自定义（OpenAI 兼容）", "", "", ""),
)


def _provider(pid: str) -> tuple:
    for p in _TRANSLATE_PROVIDERS:
        if p[0] == pid:
            return p
    return _TRANSLATE_PROVIDERS[0]


def _theme_items() -> list[tuple[str, str]]:
    return [(m, _THEME_SHORT.get(m, lab)) for m, lab in THEME_NAMES]


def _verify_models(key: str, base: str) -> str:
    """对 {base}/models 发 GET（OpenAI 兼容标准端点）验证 Key，返回保存后的状态文案。"""
    import httpx
    r = httpx.get(base.rstrip("/") + "/models",
                  headers={"Authorization": "Bearer " + key},
                  timeout=10, follow_redirects=True)
    if r.status_code == 200:
        return "已保存，Key 有效"
    if r.status_code in (401, 403):
        return "已保存，但密钥验证失败"
    return "已保存（该接口不支持在线验证）"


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

        # --- 邮件（IMAP 直连，填授权码即可收新邮件提醒） ---
        self.mail_user = LineEdit("邮箱地址，如 xxx@qq.com")
        self.mail_pw = LineEdit("IMAP 授权码")
        self.mail_pw.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        self.mail_host = LineEdit("IMAP 服务器（留空默认 imap.qq.com）")
        self.mail_host_btn = PillButton("常见", G.DOWN, height=32)
        self.mail_host_btn.clicked.connect(self._pick_host)
        for le in (self.mail_user, self.mail_pw, self.mail_host):
            le.focus_wanted.connect(self.want_focus)
            le.returnPressed.connect(self._save_mail)
        self.mail_status = Label("", 11, level=3)
        self.mail_save = PillButton("保存并测试", G.CHECK, height=30, primary=True)
        self.mail_save.clicked.connect(self._save_mail)

        # --- 翻译（多服务商，OpenAI 兼容；文本翻译与实时字幕共用） ---
        self.trans_pid = "deepseek"   # 表单里选中的服务商（保存才落盘）
        self.trans_pro_btn = PillButton(_TRANSLATE_PROVIDERS[0][1], G.DOWN, height=32)
        self.trans_pro_btn.clicked.connect(self._pick_trans_provider)
        self.trans_base = LineEdit("OpenAI 兼容地址，如 https://api.deepseek.com（不带 /chat/completions 后缀）")
        self.trans_model = LineEdit("模型名，如 deepseek-flash")
        self.trans_key = LineEdit("API Key")
        self.trans_key.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        for le in (self.trans_base, self.trans_model, self.trans_key):
            le.focus_wanted.connect(self.want_focus)
            le.returnPressed.connect(self._save_trans)
        self.trans_status = Label("", 11, level=3)
        self.trans_save = PillButton("保存", G.CHECK, height=30, primary=True)
        self.trans_save.clicked.connect(self._save_trans)
        self.trans_key_btn = PillButton("获取密钥", G.OPEN, height=30)
        self.trans_key_btn.clicked.connect(self._open_key_page)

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

        mail_card = Card(radius=16)
        mail_card.setLayout(vbox(
            Label("邮件", 13.5, W.DemiBold),
            Label("IMAP 直连邮箱，只统计未读数量；授权码在邮箱设置里生成", 11, level=3),
            self.mail_user, self.mail_pw,
            hbox(self.mail_host, self.mail_host_btn, spacing=8),
            hbox(self.mail_save, self.mail_status, spacing=8),
            spacing=8, margins=(14, 10, 14, 10)))

        trans_card = Card(radius=16)
        trans_card.setLayout(vbox(
            Label("翻译", 13.5, W.DemiBold),
            Label("选服务商填密钥；文本翻译与实时字幕共用", 11, level=3),
            hbox(Label("服务商", 12.5, level=2), None, self.trans_pro_btn, spacing=8),
            self.trans_base,
            self.trans_model,
            self.trans_key,
            hbox(self.trans_save, self.trans_key_btn, self.trans_status, spacing=8),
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
            appearance, expand_card, behavior, mail_card, trans_card, self.pages_card, ops, None,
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

    # ---------------- 邮件 ----------------
    @staticmethod
    def _mail_account() -> dict:
        accts = [a for a in (cfg.get("mail.imap") or []) if isinstance(a, dict)]
        return accts[0] if accts else {}

    def _sync_mail(self):
        a = self._mail_account()
        # 不预填邮箱地址：项目要发布给他人使用，避免带出本机账号
        self.mail_host.setText(str(a.get("host") or ""))
        self.mail_pw.setText("")
        self.mail_pw.setPlaceholderText(
            "已保存，留空则不修改" if a.get("password") else "IMAP 授权码")
        self.mail_status.setText("")

    def _pick_host(self):
        """常见 IMAP 服务器下拉；选中后填入输入框，仍可手动改。"""
        from .system import styled_menu
        m = styled_menu(self)
        for label, host in _IMAP_SERVERS:
            m.addAction(f"{label}    {host}").triggered.connect(
                lambda _=False, h=host: self._set_host(h))
        m.addSeparator()
        m.addAction("手动输入…").triggered.connect(lambda: (self.mail_host.setFocus(),
                                                           self.mail_host.selectAll()))
        if self.island is not None:
            self.island.locks.add("menu")
            m.aboutToHide.connect(lambda: self.island.locks.discard("menu"))
        m.popup(QtGui.QCursor.pos())

    def _set_host(self, host: str):
        self.mail_host.setText(host)

    def _save_mail(self):
        user = self.mail_user.text().strip()
        pw = self.mail_pw.text().strip()
        host = self.mail_host.text().strip() or "imap.qq.com"
        if not user:
            self.mail_status.setText("请填写邮箱地址")
            return
        old_pw = str(self._mail_account().get("password") or "")
        if not pw and not old_pw:
            self.mail_status.setText("请填写 IMAP 授权码")
            return
        acct = {"host": host, "port": 993, "user": user, "password": pw or old_pw, "enabled": True}
        cfg.set("mail.imap", [acct])
        self.mail_status.setText("已保存，正在连接…")
        # 后台测试 IMAP 登录（只数未读，不触发 new_mail 提醒）
        run_bg(MailCheckService._unseen, acct,
               on_done=self._mail_test_ok, on_error=self._mail_test_fail)

    def _mail_test_ok(self, uids):
        n = len(uids or ())
        self.mail_status.setText(f"连接成功，未读 {n} 封；每 2 分钟自动检查")

    def _mail_test_fail(self, e: Exception):
        self.mail_status.setText(f"连接失败：{str(e)[:48]}")

    # ---------------- 翻译（多服务商） ----------------
    def _stored_key(self, pid: str) -> str:
        """该服务商已存的 Key；旧配置只有 api_key 时归到当前 provider 名下。"""
        keys = cfg.get("translate.provider_keys")
        key = str((keys or {}).get(pid, "") or "").strip() if isinstance(keys, dict) else ""
        if not key and pid == str(cfg.get("translate.provider") or "deepseek"):
            key = str(cfg.get("translate.api_key") or "").strip()
        return key

    def _sync_trans(self):
        # 不预填 Key：项目要发布给他人，避免带出本机凭据
        pid = str(cfg.get("translate.provider") or "deepseek")
        if not any(p[0] == pid for p in _TRANSLATE_PROVIDERS):
            pid = "deepseek"
        self._show_provider(pid)
        self.trans_base.setText(str(cfg.get("translate.base_url") or ""))
        self.trans_model.setText(str(cfg.get("translate.model") or ""))
        self.trans_key.setText("")
        self.trans_key.setPlaceholderText(
            "已保存，留空则不修改" if self._stored_key(pid) else "API Key")
        self.trans_status.setText("")

    def _show_provider(self, pid: str):
        """更新服务商按钮与「获取密钥」可用性（只动表单，不落盘）。"""
        _, name, _, _, url = _provider(pid)
        self.trans_pid = pid
        self.trans_pro_btn.set_text(name)
        self.trans_key_btn.setEnabled(bool(url))

    def _pick_trans_provider(self):
        """服务商下拉：选中后回填该预设默认值与已存 Key，点保存才生效。"""
        from .system import styled_menu
        m = styled_menu(self)
        for pid, name, base, _model, _url in _TRANSLATE_PROVIDERS:
            m.addAction(f"{name}    {base}" if base else name).triggered.connect(
                lambda _=False, p=pid: self._set_trans_provider(p))
        if self.island is not None:
            self.island.locks.add("menu")
            m.aboutToHide.connect(lambda: self.island.locks.discard("menu"))
        m.popup(QtGui.QCursor.pos())

    def _set_trans_provider(self, pid: str):
        _, _name, base, model, _url = _provider(pid)
        self._show_provider(pid)
        self.trans_base.setText(base)
        self.trans_model.setText(model)
        key = self._stored_key(pid)
        self.trans_key.setText(key)
        self.trans_key.setPlaceholderText("已保存，留空则不修改" if key else "API Key")
        self.trans_status.setText("")

    def _open_key_page(self):
        url = _provider(self.trans_pid)[4]
        if url:
            webbrowser.open(url)

    def _save_trans(self):
        pid = self.trans_pid
        base = self.trans_base.text().strip()
        model = self.trans_model.text().strip()
        key = self.trans_key.text().strip()
        if not pid:
            self.trans_status.setText("请选择服务商")
            return
        if not base:
            self.trans_status.setText("请填写接口地址")
            return
        if not model:
            self.trans_status.setText("请填写模型名")
            return
        stored = self._stored_key(pid)
        if not key and not stored:
            self.trans_status.setText("请填写 API Key")
            return
        key = key or stored
        keys = dict(cfg.get("translate.provider_keys") or {})
        # 换服务商前把旧 api_key 归档到旧 id，避免覆盖后旧密钥丢失
        old_pid = str(cfg.get("translate.provider") or "deepseek")
        old_key = str(cfg.get("translate.api_key") or "").strip()
        if old_key and pid != old_pid and not keys.get(old_pid):
            keys[old_pid] = old_key
        keys[pid] = key
        cfg.set("translate.provider", pid)
        cfg.set("translate.provider_keys", keys)
        cfg.set("translate.base_url", base)
        cfg.set("translate.model", model)
        cfg.set("translate.api_key", key)
        self.trans_status.setText("已保存，正在验证…")
        run_bg(_verify_models, key, base,
               on_done=self.trans_status.setText, on_error=self._trans_fail)

    def _trans_fail(self, e: Exception):
        self.trans_status.setText(f"已保存，验证失败：{str(e)[:48]}")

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

        self._sync_mail()
        self._sync_trans()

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
