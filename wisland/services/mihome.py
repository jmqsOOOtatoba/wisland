# -*- coding: utf-8 -*-
"""米家 / Home Assistant：通过 HA REST API 控制米家设备开关。

配置 config.json → mihome：
  base_url  Home Assistant 地址，例 http://homeassistant.local:8123；留空 = 页面提示未配置
  token     HA 长期访问令牌（HA 用户头像 → 安全 → 长期访问令牌）
  entities  要显示的实体 id 列表；留空 = 自动列出所有可开关设备
  interval  状态刷新间隔（秒）

信号 updated(dict)：
  {ok: True,  entities: [{id, name, on, state, domain}]}
  {ok: False, error: "..."}   （含未配置时的提示）
"""
from __future__ import annotations

import httpx
from PySide6 import QtCore

from ..core.bg import run_bg, ui
from ..core.config import cfg

_DOMAINS = ("switch", "light", "fan")


class MihomeService(QtCore.QObject):
    updated = QtCore.Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        ui(lambda: None)  # 确保 bg 回调 invoker 在主线程创建
        self._client = httpx.Client(trust_env=False, timeout=5.0)
        self._busy = False
        self._again = False
        self._running = False
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.refresh)

    # ---------- lifecycle ----------
    def start(self):
        self._running = True
        self.refresh()

    def stop(self):
        self._running = False
        self._timer.stop()

    def _schedule(self):
        """下个 interval 再试（成功 / 失败都只排一次，不快速重试）。"""
        if not self._running:
            return
        try:
            sec = float(cfg.get("mihome.interval", 15) or 15)
        except (TypeError, ValueError):
            sec = 15.0
        self._timer.start(max(5, int(sec * 1000)))

    # ---------- refresh ----------
    def refresh(self):
        base = str(cfg.get("mihome.base_url") or "").strip().rstrip("/")
        token = str(cfg.get("mihome.token") or "").strip()
        if not base or not token:
            # 未配置：不发请求、不排轮询；配好后手动刷新即可接上
            self.updated.emit({"ok": False, "error": "未配置 Home Assistant（mihome.base_url / mihome.token）"})
            return
        if self._busy:
            self._again = True
            return
        raw = cfg.get("mihome.entities")
        allow = [str(x) for x in raw] if isinstance(raw, list) else []
        self._busy = True
        run_bg(self._fetch, base, token, allow, on_done=self._done, on_error=self._fail)

    def _fetch(self, base: str, token: str, allow: list[str]) -> dict:
        r = self._client.get(base + "/api/states", headers={"Authorization": "Bearer " + token})
        r.raise_for_status()
        states = r.json()
        allow_set = set(allow)
        out: list[dict] = []
        for st in states if isinstance(states, list) else []:
            if not isinstance(st, dict):
                continue
            eid = str(st.get("entity_id") or "")
            domain = eid.split(".", 1)[0]
            if domain not in _DOMAINS:
                continue
            state = str(st.get("state") or "")
            if allow:
                # 指定了实体：列表内的都显示（state 原样，即使不是 on/off）
                if eid not in allow_set:
                    continue
            elif state not in ("on", "off"):
                continue
            attrs = st.get("attributes") if isinstance(st.get("attributes"), dict) else {}
            out.append({
                "id": eid,
                "name": str(attrs.get("friendly_name") or eid),
                "on": state == "on",
                "state": state,
                "domain": domain,
            })
        if allow:
            order = {e: i for i, e in enumerate(allow)}
            out.sort(key=lambda x: order.get(x["id"], len(order)))
        return {"ok": True, "entities": out}

    def _done(self, d: dict):
        self._busy = False
        self.updated.emit(d)
        if self._again:
            self._again = False
            self.refresh()
        else:
            self._schedule()

    def _fail(self, e: Exception):
        self._busy = False
        self.updated.emit({"ok": False, "error": self._friendly(e)})
        if self._again:
            self._again = False
            self.refresh()
        else:
            self._schedule()

    # ---------- toggle ----------
    def toggle(self, entity_id: str):
        base = str(cfg.get("mihome.base_url") or "").strip().rstrip("/")
        token = str(cfg.get("mihome.token") or "").strip()
        if not base or not token:
            self.updated.emit({"ok": False, "error": "未配置 Home Assistant（mihome.base_url / mihome.token）"})
            return

        def post():
            r = self._client.post(base + "/api/services/homeassistant/toggle",
                                  headers={"Authorization": "Bearer " + token},
                                  json={"entity_id": entity_id})
            r.raise_for_status()
            return True

        run_bg(post, on_done=lambda _: self.refresh(),
               on_error=lambda e: self.updated.emit({"ok": False, "error": self._friendly(e)}))

    @staticmethod
    def _friendly(e: Exception) -> str:
        if isinstance(e, httpx.HTTPStatusError):
            code = e.response.status_code
            return {401: "HA 令牌无效（mihome.token）",
                    403: "HA 令牌无权限",
                    404: "HA 地址错误（mihome.base_url）"}.get(code, f"Home Assistant 错误 HTTP {code}")
        if isinstance(e, httpx.TimeoutException):
            return "连接 Home Assistant 超时"
        if isinstance(e, httpx.TransportError):
            return "无法连接 Home Assistant"
        if isinstance(e, ValueError) and str(e):
            return str(e)
        return f"米家请求失败：{str(e)[:60]}"
