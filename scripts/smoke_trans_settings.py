# -*- coding: utf-8 -*-
"""设置页翻译卡片冒烟：on_show 反显 + 切服务商回填 + 保存落盘（cfg.save 已 patch）。"""
import os
import sys
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, r"D:\Xiaomi_MIMO_Project\win灵动岛\wisland")

from PySide6 import QtWidgets  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from wisland.core.config import DEFAULTS, cfg  # noqa: E402
from wisland.ui.pages.settings import SettingsPage, _TRANSLATE_PROVIDERS  # noqa: E402

with patch.dict(cfg.data, {"translate": dict(DEFAULTS["translate"])}), patch.object(cfg, "save"):
    page = SettingsPage(ctx=None)
    page.on_show()
    assert page.trans_pid == "deepseek", page.trans_pid
    assert page.trans_pro_btn.text == "DeepSeek 深度求索"
    assert page.trans_base.text() == "https://api.deepseek.com"
    assert page.trans_model.text() == "deepseek-flash"
    assert page.trans_key.text() == ""
    assert page.trans_key.placeholderText() == "API Key"
    assert page.trans_key_btn.isEnabled()

    # 已存 deepseek key → 占位符切换
    cfg.set("translate.api_key", "sk-old", save=False)
    page._sync_trans()
    assert page.trans_key.placeholderText() == "已保存，留空则不修改", page.trans_key.placeholderText()

    # 切到 dashscope：base/model 预设回填，key 空 + 占位 API Key
    page._set_trans_provider("dashscope")
    assert page.trans_pid == "dashscope"
    assert page.trans_pro_btn.text == "阿里云百炼·通义千问"
    assert page.trans_base.text() == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert page.trans_model.text() == "qwen-plus"
    assert page.trans_key.text() == ""
    assert page.trans_key.placeholderText() == "API Key"

    # provider_keys 已存 → 切换时 key 回填
    cfg.set("translate.provider_keys", {"moonshot": "sk-kimi"}, save=False)
    page._set_trans_provider("moonshot")
    assert page.trans_key.text() == "sk-kimi", page.trans_key.text()
    assert page.trans_base.text() == "https://api.moonshot.cn/v1"

    # custom：预设为空、获取密钥禁用
    page._set_trans_provider("custom")
    assert page.trans_base.text() == "" and page.trans_model.text() == ""
    assert not page.trans_key_btn.isEnabled()

    # 空 base → 校验提示，不落盘
    page._save_trans()
    assert page.trans_status.text() == "请填写接口地址", page.trans_status.text()

    # 校验通过 → 落盘 provider/base/model/api_key/provider_keys（不触发网络：patch run_bg）
    page._set_trans_provider("zhipu")
    page.trans_key.setText("sk-zhipu")
    with patch("wisland.ui.pages.settings.run_bg") as bg:
        page._save_trans()
        assert bg.called, "save 应调度后台验证"
    assert cfg.get("translate.provider") == "zhipu"
    assert cfg.get("translate.base_url") == "https://open.bigmodel.cn/api/paas/v4"
    assert cfg.get("translate.model") == "glm-4-flash"
    assert cfg.get("translate.api_key") == "sk-zhipu"
    assert cfg.get("translate.provider_keys", {}).get("zhipu") == "sk-zhipu"

    # 密钥留空且无已存 → 提示填写
    page._set_trans_provider("hunyuan")
    page.trans_base.setText("https://api.hunyuan.cloud.tencent.com/v1")
    page.trans_model.setText("hunyuan-turbos")
    page.trans_key.setText("")
    page._save_trans()
    assert page.trans_status.text() == "请填写 API Key", page.trans_status.text()

    # 空输入不清空已存 key：zhipu 再存一次留空 key → 用 provider_keys 里的旧值
    page._set_trans_provider("zhipu")
    page.trans_key.setText("")
    with patch("wisland.ui.pages.settings.run_bg"):
        page._save_trans()
    assert cfg.get("translate.api_key") == "sk-zhipu"

    # 预设表完整性
    assert len(_TRANSLATE_PROVIDERS) == 12
    assert _TRANSLATE_PROVIDERS[-1][0] == "custom" and _TRANSLATE_PROVIDERS[-1][4] == ""

print("SMOKE OK")
