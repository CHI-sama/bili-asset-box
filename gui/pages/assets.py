"""assets.py —— 我拥有的装扮 / 收藏集，以及评论表情面板。

装扮和收藏集来自 garb/right/collection/list（内核按游标翻完所有页）；评论/收藏集
表情包来自 /x/emote/user/panel/web（内核解析出 png / gif / webp 原始链接）。匿名或
登录失效时内核返回 -4，这里提示去账号页登录；其他错误原样显示。
"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QTimer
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
        self.emote_filter.setMinimumWidth(180)
        self.emote_filter.setMaxVisibleItems(20)
        self.emote_filter.currentIndexChanged.connect(self._apply_emote_filter)
        ebar.addWidget(self.emote_filter)
        self.emote_state_filter = QComboBox()
        self.emote_state_filter.addItem("全部状态", "all")
        self.emote_state_filter.addItem("仅看未下载", "undownloaded")
        self.emote_state_filter.addItem("仅看已下载", "downloaded")
        self.emote_state_filter.currentIndexChanged.connect(self._on_emote_state_changed)
        ebar.addWidget(self.emote_state_filter)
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
        el.addWidget(self.emote_grid, 1)

        self.tabs.addTab(emote_tab, "表情包")
        self.body.addWidget(self.tabs, 1)

        bar = primary_button("刷新")
        bar.clicked.connect(self.load)
        self.body.addWidget(bar)

        self.emote_packages: list[dict] = []
        self._emote_total_packages = 0
        self._emote_total_emotes = 0
        self._emote_stats = (0, 0, 0)
        self._shown_emotes: list[dict] = []
        self._emote_search_timer = QTimer(self)
        self._emote_search_timer.setSingleShot(True)
        self._emote_search_timer.setInterval(220)
        self._emote_search_timer.timeout.connect(self._rebuild_emote_combo)
        self.tracker.job_finished.connect(self._on_job_finished)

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
        self._emote_search_timer.stop()
        self.emote_grid.clear_cards()
        self.emote_filter.blockSignals(True)
        self.emote_filter.clear()
        self.emote_filter.blockSignals(False)
        self.emote_packages = res.get("packages", [])
        self._emote_total_packages = res.get("total_packages", len(self.emote_packages))
        self._emote_total_emotes = res.get("total_emotes", 0)
        self._rebuild_emote_combo(preserve_pkg_id=-1)

    def _on_emote_err(self, code: int, msg: str) -> None:
        self.emote_hint.setText(f"表情包加载失败：{msg}")
        if code == -4:
            self.notify("表情包需要登录，请先到「账号」页扫码", "warn")
        else:
            self.notify(f"表情包加载失败：{msg}", "error")

    def _on_emote_search_changed(self) -> None:
        self._emote_search_timer.start()

    def _on_emote_state_changed(self) -> None:
        self._emote_search_timer.stop()
        self._rebuild_emote_combo()

    def _on_job_finished(self, _rec: dict) -> None:
        #不在当前页时不扫目录，回到页面时由主窗口统一刷新
        if self.emote_packages and self.isVisible():
            self._rebuild_emote_combo()

    def refresh_emote_download_state(self) -> None:
        if not self.emote_packages:
            return
        self._rebuild_emote_combo()

    @staticmethod
    def _emote_haystack(e: dict) -> str:
        return f"{e.get('alias') or ''}\n{e.get('text') or ''}".casefold()

    @staticmethod
    def _emote_preview_url(e: dict) -> str:
        return e.get("webp_url") or e.get("gif_url") or e.get("url") or ""

    def _build_downloaded_set(self) -> set[str]:
        """一次遍历表情包目录，避免为每个表情单独 stat 整个路径。"""
        found: set[str] = set()
        base = self.download_dir() / "表情包"
        if not base.is_dir():
            return found
        for dirpath, _dirnames, filenames in os.walk(base):
            for filename in filenames:
                path = Path(dirpath) / filename
                try:
                    if path.stat().st_size > 0:
                        found.add(os.path.normcase(str(path)))
                except OSError:
                    pass
        return found

    def _emote_is_downloaded(
        self, e: dict, pkg_name: str, downloaded: set[str] | None = None
    ) -> bool:
        d = dict(e)
        d["_pkg"] = pkg_name
        files = self._emote_files([d])
        if not files:
            return False
        if downloaded is None:
            return self.is_downloaded(files)
        entries = self.resolve_file_entries(files)
        if not entries:
            return False
        return all(os.path.normcase(entry["path"]) in downloaded for entry in entries)

    def _rebuild_emote_combo(self, preserve_pkg_id: int | None = None) -> None:
        packages = self.emote_packages
        if not packages:
            self.emote_grid.clear_cards()
            self._shown_emotes = []
            self.emote_sel_all.setText("全选（0）")
            self.emote_dl_all.setEnabled(False)
            return
        if preserve_pkg_id is None:
            cur_idx = self.emote_filter.currentData()
            if cur_idx is not None and 0 <= cur_idx < len(packages):
                preserve_pkg_id = packages[cur_idx].get("pkg_id")

        kw = self.emote_search.text().strip().casefold()
        state_mode = self.emote_state_filter.currentData() or "all"
        downloaded = self._build_downloaded_set()
        rows: list[tuple[int, str, int, int, int, int]] = []
        all_total = 0
        all_dl = 0
        for i, p in enumerate(packages):
            name = str(p.get("name") or f"表情包 {p.get('pkg_id')}")
            pkg_name = safe_name(p.get("name") or f"pkg_{p.get('pkg_id')}")
            valid_emotes = [e for e in p.get("emoticons", []) if self._emote_preview_url(e)]
            n = len(valid_emotes)
            states = [(e, self._emote_is_downloaded(e, pkg_name, downloaded)) for e in valid_emotes]
            dl_count = sum(1 for _e, ok in states if ok)
            undl_count = n - dl_count
            all_total += n
            all_dl += dl_count

            if state_mode == "undownloaded":
                pool = [e for e, ok in states if not ok]
            elif state_mode == "downloaded":
                pool = [e for e, ok in states if ok]
            else:
                pool = valid_emotes
            if state_mode != "all" and not pool:
                continue

            hits = 0
            if kw:
                pkg_hit = kw in name.casefold()
                hits = sum(1 for e in pool if kw in self._emote_haystack(e))
                if not pkg_hit and not hits:
                    continue
            rows.append((i, name, n, dl_count, undl_count, hits))

        self._emote_stats = (all_total, all_dl, all_total - all_dl)

        self.emote_filter.blockSignals(True)
        self.emote_filter.clear()
        self.emote_filter.addItem("请选择表情包…", -1)
        for i, name, n, dl_count, undl_count, hits in rows:
            if state_mode == "undownloaded":
                suffix = f"匹配 {hits} · 未下载 {undl_count}/{n}" if kw and hits else f"未下载 {undl_count}/{n}"
            elif state_mode == "downloaded":
                suffix = f"匹配 {hits} · 已下载 {dl_count}/{n}" if kw and hits else f"已下载 {dl_count}/{n}"
            elif kw and hits:
                suffix = f"匹配 {hits}/{n}"
            elif dl_count > 0:
                suffix = f"未下载 {undl_count}/{n}"
            else:
                suffix = f"{n}"
            self.emote_filter.addItem(f"{name}（{suffix}）", i)
        self.emote_filter.blockSignals(False)

        target = -1
        if preserve_pkg_id not in (None, -1):
            for i, *_ in rows:
                if packages[i].get("pkg_id") == preserve_pkg_id:
                    target = i
                    break
        if target == -1:
            if (kw or state_mode != "all") and rows:
                target = rows[0][0]
            elif state_mode == "all":
                #优先选中第一个收藏集表情包，方便直接看到收藏集表情
                for i, p in enumerate(packages):
                    if "收藏集" in str(p.get("name") or ""):
                        target = i
                        break

        self.emote_filter.blockSignals(True)
        for ci in range(self.emote_filter.count()):
            if target >= 0 and self.emote_filter.itemData(ci) == target:
                self.emote_filter.setCurrentIndex(ci)
                break
        else:
            self.emote_filter.setCurrentIndex(0)
        self.emote_filter.blockSignals(False)

        self._apply_emote_filter()

        if not rows:
            if kw:
                mode_text = "未下载" if state_mode == "undownloaded" else "已下载" if state_mode == "downloaded" else ""
                self.emote_hint.setText(f"没有找到包含「{kw}」的{mode_text}表情包或表情。")
            elif state_mode == "undownloaded":
                self.emote_hint.setText(f"太棒了！全部 {all_total} 个表情都已下载。")
            elif state_mode == "downloaded":
                self.emote_hint.setText("当前下载目录还没有已下载的表情包。")

    def _apply_emote_filter(self, *_args) -> None:
        row = self.emote_filter.currentData()
        state_mode = self.emote_state_filter.currentData() or "all"
        self.emote_grid.clear_cards()
        self._shown_emotes = []
        all_total, all_dl, all_undl = self._emote_stats
        if row is None or row == -1 or not (0 <= row < len(self.emote_packages)):
            self.emote_sel_all.setText("全选（0）")
            self.emote_dl_all.setEnabled(False)
            if state_mode == "undownloaded":
                self.emote_dl_all.setText("下载当前未下载（0）")
            elif state_mode == "downloaded":
                self.emote_dl_all.setText("当前均已下载（0）")
            else:
                self.emote_dl_all.setText("下载当前分组（0）")
            if self.emote_packages:
                self.emote_hint.setText(
                    f"共 {self._emote_total_packages} 个表情包、{all_total} 个表情（未下载 {all_undl}，已下载 {all_dl}）；"
                    "请选择表情包查看，或切换状态筛选。"
                )
            return

        p = self.emote_packages[row]
        pkg_name = safe_name(p.get("name") or f"pkg_{p.get('pkg_id')}")
        kw = self.emote_search.text().strip().casefold()
        downloaded = self._build_downloaded_set()
        first_match = None
        pkg_total = 0
        pkg_dl = 0
        for e in p.get("emoticons", []):
            preview = self._emote_preview_url(e)
            if not preview:
                continue
            pkg_total += 1
            data = dict(e)
            data["_pkg"] = pkg_name
            data["_pkg_id"] = p.get("pkg_id")
            is_dl = self._emote_is_downloaded(data, pkg_name, downloaded)
            if is_dl:
                pkg_dl += 1
            if state_mode == "undownloaded" and is_dl:
                continue
            if state_mode == "downloaded" and not is_dl:
                continue
            self._shown_emotes.append(data)
            title = safe_name(e.get("alias") or e.get("text") or f"表情 {e.get('id')}", 40)
            kind_label = "动图" if e.get("dynamic") else "静态"
            state_label = "已下载" if is_dl else "未下载"
            sub = f"{kind_label} · {state_label}"
            item = self.emote_grid.add_card(data, title, sub, preview)
            if kw and first_match is None and kw in self._emote_haystack(e):
                first_match = item
        if first_match is not None:
            self.emote_grid.scrollToItem(first_match)
        shown_count = len(self._shown_emotes)
        self.emote_sel_all.setText(f"全选（{shown_count}）")
        self.emote_dl_all.setEnabled(shown_count > 0 and state_mode != "downloaded")
        if state_mode == "undownloaded":
            self.emote_dl_all.setText(f"下载当前未下载（{shown_count}）")
        elif state_mode == "downloaded":
            self.emote_dl_all.setText(f"当前均已下载（{shown_count}）")
        else:
            self.emote_dl_all.setText(f"下载当前分组（{shown_count}）")
        pkg_undl = pkg_total - pkg_dl
        pkg_title = p.get("name") or pkg_name
        if kw:
            self.emote_hint.setText(
                f"搜索「{kw}」· {pkg_title}：当前显示 {shown_count} 个（本包未下载 {pkg_undl}/{pkg_total}，总未下载 {all_undl}/{all_total}）。"
            )
        else:
            self.emote_hint.setText(
                f"{pkg_title}：未下载 {pkg_undl} / {pkg_total}（总计 {self._emote_total_packages} 个包，未下载 {all_undl}/{all_total}）；"
                "动图会同时保存 gif 与 webp 原图。"
            )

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
        checked = self.emote_grid.checked_items()
        if not checked:
            self.notify("先勾选要下载的表情", "warn")
            return
        downloaded = self._build_downloaded_set()
        rows = [
            r for r in checked
            if not self._emote_is_downloaded(r, r.get("_pkg") or "表情包", downloaded)
        ]
        if not rows:
            self.notify("选中的表情都已下载，无需重复下载", "info")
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
        if not self._shown_emotes:
            self.notify("当前筛选下没有可下载的表情", "warn")
            return
        downloaded = self._build_downloaded_set()
        rows = [
            r for r in self._shown_emotes
            if not self._emote_is_downloaded(r, r.get("_pkg") or "表情包", downloaded)
        ]
        if not rows:
            self.notify("当前分组没有需要下载的表情（都下载过了）", "info")
            return
        files = self._emote_files(rows)
        if not files:
            self.notify("这个分组没有可下载的表情", "warn")
            return
        state_mode = self.emote_state_filter.currentData() or "all"
        tag = "未下载 " if state_mode == "undownloaded" else ""
        self.start_files(files, f"表情包 {p.get('name') or pkg_name}（{tag}{len(rows)} 个表情）")
