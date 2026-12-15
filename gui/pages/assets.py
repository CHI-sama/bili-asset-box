"""assets.py —— 我拥有的装扮 / 收藏集。

数据来自 garb/right/collection/list（内核按游标翻完所有页），匿名或登录失效时
内核返回 -4，这里提示去账号页登录；其他错误原样显示，不再吞成“没有资产”。
"""
from __future__ import annotations

from PySide6.QtWidgets import QLabel, QTabWidget

from ..widgets.common import api_async, primary_button
from ..widgets.grid import AssetGrid
from .base import Page


class AssetsPage(Page):
    title = "我的"
    desc = "这里列出账号里已拥有的装扮和收藏集，点开就能下载整套素材。"

    def __init__(self, win, parent=None):
        super().__init__(win, parent)

        self.hint = QLabel("登录后点「刷新」加载。")
        self.hint.setObjectName("Faint")
        self.body.addWidget(self.hint)

        self.tabs = QTabWidget()
        self.suit_grid = AssetGrid(self.thumbs)
        self.suit_grid.item_activated.connect(lambda d: self.win.open_suit(int(d.get("item_id") or 0)))
        self.card_grid = AssetGrid(self.thumbs)
        self.card_grid.item_activated.connect(
            lambda d: self.win.open_collection(int(d.get("act_id") or 0), int(d.get("lottery_id") or 0))
        )
        self.tabs.addTab(self.suit_grid, "我的装扮")
        self.tabs.addTab(self.card_grid, "我的收藏集")
        self.body.addWidget(self.tabs, 1)

        bar = primary_button("刷新")
        bar.clicked.connect(self.load)
        self.body.addWidget(bar)

    #加载
    def load(self) -> None:
        self.hint.setText("正在加载…")
        api_async(self.core, "my_assets", {}, self._on_ok, self._on_err)

    def _on_ok(self, res: dict) -> None:
        suits = res.get("suits", [])
        collections = res.get("collections", [])
        self.suit_grid.clear_cards()
        for s in suits:
            self.suit_grid.add_card(
                dict(s), s.get("name") or f"装扮 {s.get('item_id')}", "装扮", s.get("cover", "")
            )
        self.card_grid.clear_cards()
        for c in collections:
            owned = c.get("owned")
            total = c.get("total")
            sub = f"已拥有 {owned} / {total} 张" if owned is not None and total else "收藏集"
            self.card_grid.add_card(
                dict(c), c.get("name") or f"收藏集 {c.get('act_id')}", sub, c.get("image", "")
            )
        self.hint.setText(f"我的装扮 {len(suits)} 个、收藏集 {len(collections)} 个。双击打开详情。")
        if not suits and not collections:
            self.hint.setText("没有查到已拥有的资产；如果确实有，可能是登录过期或接口变动。")

    def _on_err(self, code: int, msg: str) -> None:
        self.hint.setText(f"加载失败：{msg}")
        if code == -4:
            self.notify("「我的」页面需要登录，请先到「账号」页扫码", "warn")
        else:
            self.notify(f"加载失败：{msg}", "error")
