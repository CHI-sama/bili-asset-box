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
    QLineEdit,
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
        self.suit_grid.checkable = False
        self.suit_grid.item_activated.connect(lambda d: self.win.open_suit(int(d.get("item_id") or 0)))
        self.card_grid = AssetGrid(self.thumbs)
        self.card_grid.checkable = False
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
        self.emote_search = QLineEdit()
        self.emote_search.setPlaceholderText("搜索表情或表情包…")
        self.emote_search.setClearButtonEnabled(True)
        self.emote_search.setFixedWidth(170)
        self.emote_search.textChanged.connect(self._on_emote_search_changed)
        ebar.addWidget(self.emote_search)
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
        self.setup_selection(self.emote_grid, self.emote_dl_sel, ebar)
        el.addWidget(self.emote_grid, 1)

        self.tabs.addTab(emote_tab, "表情包")
        self.body.addWidget(self.tabs, 1)

        bar = primary_button("刷新")
        bar.clicked.connect(self.load)
        self.body.addWidget(bar)

        self.emote_packages: list[dict] = []
        self._emote_total_packages = 0
        self._emote_total_emotes = 0
        self._generation = 0
        self._loaded = False
        self.login_btn = primary_button("登录并继续")
        self.login_btn.clicked.connect(lambda: self.win.require_login(2))
        self.body.addWidget(self.login_btn)
        self.emote_filter.setMinimumWidth(150)
        self.emote_search.setMinimumWidth(100)
        self.emote_search.setMaximumWidth(170)

    #加载
    def load(self) -> None:
        self._generation += 1
        generation = self._generation
        self.hint.setText("正在加载…")
        api_async(self.core, "my_assets", {}, lambda result: self._on_ok(result) if generation == self._generation else None,
                  lambda code, message: self._on_err(code, message) if generation == self._generation else None)
        self.emote_hint.setText("正在加载表情包…")
        api_async(self.core, "emote_panel", {"business": "reply"}, lambda result: self._on_emote_ok(result) if generation == self._generation else None,
                  lambda code, message: self._on_emote_err(code, message) if generation == self._generation else None)

    def invalidate_session(self) -> None:
        self._generation += 1
        self._loaded = False
        self.suit_grid.clear_cards()
        self.card_grid.clear_cards()
        self.emote_grid.clear_cards()
        self.emote_packages = []
        self.emote_filter.clear()
        self.hint.setText("登录后加载账号资产。")
        self.emote_hint.setText("登录后加载表情包。")
        self.login_btn.setVisible(not self.win.session_info.get("logged_in"))

    def _on_ok(self, res: dict) -> None:
        self._loaded = True
        self.login_btn.hide()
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
            self.login_btn.show()
            self.notify("「我的」页面需要登录，请先到「账号」页扫码", "warn")
        else:
            self.notify(f"加载失败：{msg}", "error")

    #表情包
    def _on_emote_ok(self, res: dict) -> None:
        self.emote_grid.clear_cards()
        self.emote_packages = res.get("packages", [])
        self._emote_total_packages = res.get("total_packages", len(self.emote_packages))
        self._emote_total_emotes = res.get("total_emotes", 0)
        self._rebuild_emote_combo()

    def _on_emote_err(self, code: int, msg: str) -> None:
        self.emote_hint.setText(f"表情包加载失败：{msg}")
        if code == -4:
            self.notify("表情包需要登录，请先到「账号」页扫码", "warn")
        else:
            self.notify(f"表情包加载失败：{msg}", "error")

    def _on_emote_search_changed(self) -> None:
        self._rebuild_emote_combo()

    @staticmethod
    def _emote_haystack(e: dict) -> str:
        return f"{e.get('alias') or ''}\n{e.get('text') or ''}".casefold()

    def _rebuild_emote_combo(self) -> None:
        packages = self.emote_packages
        if not packages:
            return
        kw = self.emote_search.text().strip().casefold()
        rows: list[tuple[int, str, int, int]] = []
        for i, p in enumerate(packages):
            name = str(p.get("name") or f"表情包 {p.get('pkg_id')}")
            all_emotes = p.get("emoticons", [])
            n = len(all_emotes)
            hits = 0
            if kw:
                pkg_hit = kw in name.casefold()
                hits = sum(1 for e in all_emotes if kw in self._emote_haystack(e))
                if not pkg_hit and not hits:
                    continue
            rows.append((i, name, n, hits))
        self.emote_filter.blockSignals(True)
        self.emote_filter.clear()
        self.emote_filter.addItem("请选择表情包…", -1)
        for i, name, n, hits in rows:
            label = f"{name}（匹配 {hits}/{n}）" if kw and hits else f"{name}（{n}）"
            self.emote_filter.addItem(label, i)
        self.emote_filter.blockSignals(False)

        target = -1
        if kw:
            if rows:
                target = rows[0][0]
        else:
            #优先选中第一个收藏集表情包，方便直接看到收藏集表情
            for i, p in enumerate(packages):
                if "收藏集" in str(p.get("name") or ""):
                    target = i
                    break
        for ci in range(self.emote_filter.count()):
            if target >= 0 and self.emote_filter.itemData(ci) == target:
                self.emote_filter.setCurrentIndex(ci)
                break
        else:
            self.emote_filter.setCurrentIndex(0)
            self.emote_grid.clear_cards(preserve_selection=True)

        if kw:
            if rows:
                self.emote_hint.setText(f"搜索「{kw}」：匹配 {len(rows)} 个表情包，选一个查看。")
            else:
                self.emote_hint.setText(f"没有找到包含「{kw}」的表情包或表情。")
        else:
            self.emote_hint.setText(
                f"共 {self._emote_total_packages} 个表情包、{self._emote_total_emotes} 个表情（来自 B 站评论表情面板，"
                "含收藏集/装扮表情包）；选一个表情包查看。动图会同时保存 gif 与 webp 原图。"
            )

    def _apply_emote_filter(self, *_args) -> None:
        row = self.emote_filter.currentData()
        self.emote_grid.clear_cards(preserve_selection=True)
        if row is None or row == -1 or not (0 <= row < len(self.emote_packages)):
            return
        p = self.emote_packages[row]
        pkg_name = safe_name(p.get("name") or f"pkg_{p.get('pkg_id')}")
        kw = self.emote_search.text().strip().casefold()
        first_match = None
        for e in p.get("emoticons", []):
            preview = e.get("webp_url") or e.get("gif_url") or e.get("url") or ""
            if not preview:
                continue
            data = dict(e)
            data["_pkg"] = pkg_name
            data["_pkg_id"] = p.get("pkg_id")
            title = safe_name(e.get("alias") or e.get("text") or f"表情 {e.get('id')}", 40)
            sub = "动图" if e.get("dynamic") else "静态"
            item = self.emote_grid.add_card(data, title, sub, preview)
            if kw and first_match is None and kw in self._emote_haystack(e):
                first_match = item
        if first_match is not None:
            self.emote_grid.scrollToItem(first_match)
        self.emote_sel_all.setText(f"全选当前（{self.emote_grid.count()}）")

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
