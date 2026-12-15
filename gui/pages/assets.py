"""assets.py —— 我拥有的装扮 / 收藏集，以及评论表情面板。

装扮和收藏集来自 garb/right/collection/list（内核按游标翻完所有页）；评论/收藏集
表情包来自 /x/emote/user/panel/web（内核解析出 png / gif / webp 原始链接）。匿名或
登录失效时内核返回 -4，这里提示去账号页登录；其他错误原样显示。
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..widgets.common import api_async, primary_button
from ..widgets.grid import AssetGrid
from .base import Page, ext_of, safe_name


class AssetsPage(Page):
    title = "我的"
    desc = "这里列出账号里已拥有的装扮、收藏集和表情包，点开就能下载整套素材。"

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

        # 表情包页签：默认不一次性加载全部分组（避免几百上千张缩略图请求）
        emote_tab = QWidget()
        el = QVBoxLayout(emote_tab)
        el.setContentsMargins(0, 8, 0, 0)
        el.setSpacing(10)

        ebar = QHBoxLayout()
        ebar.addWidget(QLabel("表情包"))
        self.emote_filter = QComboBox()
        self.emote_filter.setMinimumWidth(260)
        self.emote_filter.setMaxVisibleItems(20)
        self.emote_filter.currentIndexChanged.connect(self._apply_emote_filter)
        ebar.addWidget(self.emote_filter)
        ebar.addStretch(1)
        self.emote_sel_all = primary_button("全选")
        self.emote_sel_all.clicked.connect(lambda: self.emote_grid.select_all(True))
        ebar.addWidget(self.emote_sel_all)
        self.emote_dl_sel = primary_button("下载选中")
        self.emote_dl_sel.clicked.connect(self._download_emotes_checked)
        ebar.addWidget(self.emote_dl_sel)
        self.emote_dl_all = primary_button("下载当前分组")
        self.emote_dl_all.clicked.connect(self._download_emotes_group)
        ebar.addWidget(self.emote_dl_all)
        el.addLayout(ebar)

        self.emote_hint = QLabel("登录后加载 B 站评论表情面板；选择表情包后预览并下载原图 / 动图。")
        self.emote_hint.setObjectName("Faint")
        self.emote_hint.setWordWrap(True)
        el.addWidget(self.emote_hint)

        self.emote_grid = AssetGrid(self.thumbs)
        el.addWidget(self.emote_grid, 1)

        self.tabs.addTab(emote_tab, "表情包")
        self.body.addWidget(self.tabs, 1)

        bar = primary_button("刷新")
        bar.clicked.connect(self.load)
        self.body.addWidget(bar)

        self.emote_packages: list[dict] = []

    #加载
    def load(self) -> None:
        self.hint.setText("正在加载…")
        api_async(self.core, "my_assets", {}, self._on_ok, self._on_err)
        self.emote_hint.setText("正在加载表情包…")
        api_async(self.core, "emote_panel", {"business": "reply"}, self._on_emote_ok, self._on_emote_err)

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

    #表情包
    def _on_emote_ok(self, res: dict) -> None:
        packages = res.get("packages", [])
        self.emote_packages = packages
        self.emote_filter.blockSignals(True)
        self.emote_filter.clear()
        self.emote_filter.addItem("请选择表情包…", -1)
        for i, p in enumerate(packages):
            n = len(p.get("emoticons", []))
            name = p.get("name") or f"表情包 {p.get('pkg_id')}"
            self.emote_filter.addItem(f"{name}（{n}）", i)
        self.emote_filter.blockSignals(False)
        self.emote_grid.clear_cards()
        total_pkgs = res.get("total_packages", len(packages))
        total_emotes = res.get("total_emotes", 0)
        self.emote_hint.setText(
            f"共 {total_pkgs} 个表情包、{total_emotes} 个表情（来自 B 站评论表情面板，"
            "含收藏集/装扮表情包）；选一个表情包查看。动图会同时保存 gif 与 webp 原图。"
        )
        # 优先选中第一个收藏集表情包，方便直接看到收藏集表情
        pick = -1
        for i, p in enumerate(packages):
            if "收藏集" in str(p.get("name") or ""):
                pick = i
                break
        self.emote_filter.setCurrentIndex(pick + 1 if pick >= 0 else 0)

    def _on_emote_err(self, code: int, msg: str) -> None:
        self.emote_hint.setText(f"表情包加载失败：{msg}")
        if code == -4:
            self.notify("表情包需要登录，请先到「账号」页扫码", "warn")
        else:
            self.notify(f"表情包加载失败：{msg}", "error")

    def _apply_emote_filter(self, *_args) -> None:
        row = self.emote_filter.currentData()
        self.emote_grid.clear_cards()
        if row is None or row == -1 or not (0 <= row < len(self.emote_packages)):
            return
        p = self.emote_packages[row]
        pkg_name = safe_name(p.get("name") or f"pkg_{p.get('pkg_id')}")
        for e in p.get("emoticons", []):
            preview = e.get("webp_url") or e.get("gif_url") or e.get("url") or ""
            if not preview:
                continue
            data = dict(e)
            data["_pkg"] = pkg_name
            data["_pkg_id"] = p.get("pkg_id")
            title = safe_name(e.get("alias") or e.get("text") or f"表情 {e.get('id')}", 40)
            sub = "动图" if e.get("dynamic") else "静态"
            self.emote_grid.add_card(data, title, sub, preview)

    def _emote_files(self, rows: list[dict]) -> list[dict]:
        out: list[dict] = []
        for e in rows:
            pkg = e.get("_pkg") or "表情包"
            base = safe_name(e.get("alias") or e.get("text") or f"emote_{e.get('id')}", 40)
            folder = f"表情包/{pkg}"
            gif = e.get("gif_url") or ""
            webp = e.get("webp_url") or ""
            url = e.get("url") or ""
            if gif:
                out.append({"url": gif, "name": f"{folder}/{base}.gif"})
            if webp:
                out.append({"url": webp, "name": f"{folder}/{base}.webp"})
            if not gif and not webp and url:
                out.append({"url": url, "name": f"{folder}/{base}{ext_of(url)}"})
        return out

    def _download_emotes_checked(self) -> None:
        rows = self.emote_grid.checked_items()
        if not rows:
            self.notify("先勾选要下载的表情", "warn")
            return
        files = self._emote_files(rows)
        if not files:
            self.notify("没有可下载的表情链接", "warn")
            return
        self.start_files(files, f"表情包（选中 {len(rows)} 个表情）")

    def _download_emotes_group(self) -> None:
        row = self.emote_filter.currentData()
        if row is None or row == -1 or not (0 <= row < len(self.emote_packages)):
            self.notify("先选一个表情包", "warn")
            return
        p = self.emote_packages[row]
        pkg_name = safe_name(p.get("name") or f"pkg_{p.get('pkg_id')}")
        mapped = []
        for e in p.get("emoticons", []):
            d = dict(e)
            d["_pkg"] = pkg_name
            mapped.append(d)
        files = self._emote_files(mapped)
        if not files:
            self.notify("这个分组没有可下载的表情", "warn")
            return
        self.start_files(files, f"表情包 {p.get('name') or pkg_name}（{len(mapped)} 个表情）")
