"""browse.py —— 首页：按关键词搜索装扮 / 收藏集。

搜索结果里收藏集和装扮混在一起，这里按 kind 区分：双击收藏集进卡片列表，
双击装扮进素材列表。
"""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton

from ..widgets.common import api_async, primary_button
from ..widgets.grid import AssetGrid
from .base import Page


class BrowsePage(Page):
    title = "发现"
    desc = "搜索装扮或收藏集；点开一项就能看到全部素材并一键下载原图。"

    def __init__(self, win, parent=None):
        super().__init__(win, parent)
        self._results: dict | None = None
        self._generation = 0
        self._page = 0
        self._keyword = ""
        self._loading = False
        self._has_more = False

        bar = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("输入关键词，例如：初音未来、洛天依、东方project……")
        self.input.returnPressed.connect(self.search)
        bar.addWidget(self.input, 1)
        self.kind = QComboBox()
        self.kind.addItems(["全部", "只看收藏集", "只看装扮"])
        bar.addWidget(self.kind)
        self.btn = primary_button("搜索")
        self.btn.clicked.connect(self.search)
        bar.addWidget(self.btn)
        self.body.addLayout(bar)

        self.hint = QLabel("支持 B 站装扮/收藏集搜索接口，结果来自官方商城。")
        self.hint.setObjectName("Faint")
        self.body.addWidget(self.hint)

        self.grid = AssetGrid(self.thumbs)
        self.grid.checkable = False
        self.grid.item_activated.connect(self._open)
        self.body.addWidget(self.grid, 1)
        self.kind.currentIndexChanged.connect(self._apply_filter)
        footer = QHBoxLayout()
        self.clear_filter = QPushButton("显示全部类型")
        self.clear_filter.hide()
        self.clear_filter.clicked.connect(lambda: self.kind.setCurrentIndex(0))
        footer.addWidget(self.clear_filter)
        self.more = QPushButton("加载更多")
        self.more.setEnabled(False)
        self.more.clicked.connect(self.load_more)
        footer.addWidget(self.more)
        self.body.addLayout(footer)

    #搜索
    def search(self) -> None:
        kw = self.input.text().strip()
        if not kw:
            self.notify("先输入关键词", "warn")
            return
        self._generation += 1
        self._keyword = kw
        self._page = 0
        self._results = {"items": [], "total": 0}
        self._has_more = False
        self.grid.clear_cards()
        self.hint.setText(f"正在搜索「{kw}」…")
        self._request_page(1)

    def load_more(self):
        if not self._loading and self._has_more:
            self._request_page(self._page + 1)

    def _request_page(self, page):
        generation = self._generation
        self._loading = True
        self.btn.setEnabled(False)
        self.more.setEnabled(False)
        self.more.setText("正在加载…")
        api_async(self.core, "garb_search", {"keyword": self._keyword, "pn": page, "ps": 30},
                  lambda result: self._on_result({**result, "pn": page}) if generation == self._generation else None,
                  lambda code, message: self._on_error(code, message) if generation == self._generation else None)

    def _on_result(self, res: dict) -> None:
        self.btn.setEnabled(True)
        self._loading = False
        items = list((self._results or {}).get("items", []))
        def identity(item):
            return (item.get("kind"), item.get("item_id"), item.get("act_id"), item.get("lottery_id"))
        seen = {identity(item) for item in items}
        incoming = res.get("items", [])
        added = 0
        for item in incoming:
            if identity(item) not in seen:
                items.append(item)
                seen.add(identity(item))
                added += 1
        self._page = res.get("pn", self._page + 1)
        total = int(res.get("total") or 0)
        self._results = {"items": items, "total": total}
        self._has_more = bool(incoming and added and (len(items) < total if total else len(incoming) >= 30))
        self.more.setEnabled(self._has_more)
        self.more.setText("加载更多" if self._has_more else "已加载全部")
        self._apply_filter()

    def _apply_filter(self) -> None:
        if self._results is None:
            return
        items = self._results.get("items", [])
        mode = self.kind.currentIndex()
        scroll = self.grid.verticalScrollBar().value()
        self.grid.clear_cards()
        shown = 0
        for it in items:
            kind = it.get("kind")
            if mode == 1 and kind != "collection":
                continue
            if mode == 2 and kind != "suit":
                continue
            shown += 1
            title = it.get("name") or "未命名"
            sub = "收藏集" if kind == "collection" else "装扮"
            price = it.get("price") or 0
            if price:
                sub += f" · ¥{price / 100:.2f}"
            data = dict(it)
            data["_kind"] = kind
            self.grid.add_card(data, title, sub, it.get("cover", ""))
        self.grid.doItemsLayout()
        self.grid.verticalScrollBar().setValue(scroll)
        total = self._results.get("total", 0)
        total_text = f"接口共 {total} 条 · " if total else ""
        self.hint.setText(f"{total_text}已加载 {len(items)} 条 · 当前类型显示 {shown} 条；双击或按回车查看详情。")
        self.clear_filter.setVisible(mode != 0)
        if shown == 0:
            if self._loading and not items:
                self.hint.setText(f"正在搜索「{self._keyword}」…")
            else:
                self.hint.setText("当前已加载结果中没有此类型，可显示全部类型或继续加载。" if items else "没有搜索结果，请换个关键词。")

    def _on_error(self, code: int, msg: str) -> None:
        self.btn.setEnabled(True)
        self._loading = False
        self.more.setEnabled(self._has_more)
        self.more.setText("重试加载更多" if self._has_more else "加载更多")
        self.hint.setText(f"搜索失败：{msg}")
        self.notify(f"搜索失败：{msg}", "error")

    #打开详情
    def _open(self, data: dict) -> None:
        if data.get("_kind") == "collection" or (data.get("act_id") and not data.get("item_id")):
            self.win.open_collection(int(data.get("act_id") or 0), int(data.get("lottery_id") or 0))
        else:
            self.win.open_suit(int(data.get("item_id") or 0))
