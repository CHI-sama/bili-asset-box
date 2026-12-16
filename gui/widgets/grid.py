"""grid.py —— 素材网格（卡片列表）。

QListWidget 的 IconMode 已经能自动换行、选中、滚动，比手写 QListView+delegate
少一半代码；每张卡片的数据都塞在 item 的 UserRole 里，双击时直接取出来用。
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QListWidget, QListWidgetItem

from .thumbs import IMAGE_EXT, ThumbPool, ext_of_url, placeholder_image

THUMB = 150
#卡片：上方 150px 缩略图 + 下方两行文字
CARD_W = THUMB + 34
CARD_H = THUMB + 92


class AssetGrid(QListWidget):
    """可复用的素材网格。

    data 里建议放：name/url/size/part/kind… 由各页面自己决定。
    """

    item_activated = Signal(dict)   #双击 / 回车
    item_checked = Signal(dict, bool)  #勾选状态变化（用于批量下载）
    selection_changed = Signal(int)

    def __init__(self, thumbs: ThumbPool, columns_hint: int = 5, parent=None):
        super().__init__(parent)
        self.thumbs = thumbs
        self.setObjectName("AssetGrid")
        self.setStyleSheet("QListWidget::indicator { width: 16px; height: 16px; border: 1px solid #7A8598; border-radius: 3px; background: #292F3B; } QListWidget::indicator:checked { background: #F35D93; border-color: #F35D93; }")
        self.setViewMode(QListWidget.IconMode)
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Static)
        self.setIconSize(QSize(THUMB, THUMB))
        self.setGridSize(QSize(CARD_W, CARD_H))
        self.setSpacing(2)
        self.setViewportMargins(4, 4, 12, 4)
        self.setWordWrap(True)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QListWidget.NoSelection)
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.itemChanged.connect(self._on_check)
        self.thumbs.image_ready.connect(self._on_image)
        self._items_by_url: dict[str, list[QListWidgetItem]] = {}
        self._checked: dict[str, dict] = {}
        self.checkable = True
        self._double_click = False
        self._pending_item = None
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(self._toggle_current)

    @staticmethod
    def _key(data: dict) -> str:
        return str(data.get("url") or data.get("img") or data.get("webp_url") or data.get("gif_url") or (data.get("_pkg_id"), data.get("id"), data.get("name")))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.setCurrentItem(self.itemAt(event.position().toPoint()))
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.currentItem() is not None:
            if self._double_click:
                self._double_click = False
            elif self.checkable:
                if self._click_timer.isActive() and self._pending_item is not self.currentItem():
                    self._click_timer.stop()
                    self._toggle_current()
                self._pending_item = self.currentItem()
                self._click_timer.start(QApplication.doubleClickInterval())
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        self._click_timer.stop()
        self._double_click = True
        item = self.itemAt(event.position().toPoint())
        if item is not None:
            self._on_double(item)
        event.accept()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.currentItem():
            self._on_double(self.currentItem())
        elif event.key() == Qt.Key_Space and self.checkable:
            self._pending_item = self.currentItem()
            self._toggle_current()
        else:
            super().keyPressEvent(event)

    def _toggle_current(self) -> None:
        item = self._pending_item
        self._pending_item = None
        if item is not None:
            item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked)

    #添加
    def add_card(self, data: dict, title: str, subtitle: str = "", image_url: str = "") -> QListWidgetItem:
        item = QListWidgetItem()
        item.setText(f"{title}\n{subtitle}" if subtitle else title)
        item.setToolTip(title + (f"\n{subtitle}" if subtitle else ""))
        item.setData(Qt.UserRole, data)
        item.setSizeHint(QSize(CARD_W - 8, CARD_H - 8))
        item.setFlags(item.flags() & ~Qt.ItemIsUserCheckable)
        if self.checkable:
            item.setCheckState(Qt.Checked if self._key(data) in self._checked else Qt.Unchecked)
        item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.addItem(item)
        ext = ext_of_url(image_url)
        if image_url and ext in IMAGE_EXT:
            #图片：异步加载，加载好之前先放占位块
            item.setIcon(QIcon(QPixmap.fromImage(placeholder_image("…", THUMB))))
            self._items_by_url.setdefault(image_url, []).append(item)
            img = self.thumbs.get(image_url)
            if img is not None:
                item.setIcon(QIcon(QPixmap.fromImage(img)))
        elif image_url:
            # json/bin/zip/mp4 之类没法当图显示，用扩展名占位
            item.setIcon(QIcon(QPixmap.fromImage(placeholder_image(ext.lstrip(".").upper() or "FILE", THUMB))))
        return item

    def _on_image(self, url: str, image) -> None:
        for item in self._items_by_url.pop(url, []):
            item.setIcon(QIcon(QPixmap.fromImage(image)))

    def _on_double(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.UserRole) or {}
        if data:
            self.item_activated.emit(dict(data))

    def _on_check(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.UserRole) or {}
        if data:
            checked = item.checkState() == Qt.Checked
            if checked:
                self._checked[self._key(data)] = dict(data)
            else:
                self._checked.pop(self._key(data), None)
            self.item_checked.emit(dict(data), checked)
            self.selection_changed.emit(len(self._checked))

    #工具
    def checked_items(self) -> list[dict]:
        return list(self._checked.values())

    def is_checked(self, data: dict) -> bool:
        return self._key(data) in self._checked

    def toggle_data(self, data: dict) -> bool:
        checked = not self.is_checked(data)
        identity = self._key(data)
        if checked:
            self._checked[identity] = dict(data)
        else:
            self._checked.pop(identity, None)
        self.blockSignals(True)
        for index in range(self.count()):
            item = self.item(index)
            if self._key(item.data(Qt.UserRole) or {}) == identity:
                item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.blockSignals(False)
        self.selection_changed.emit(len(self._checked))
        return checked

    def select_all(self, checked: bool = True) -> None:
        self.blockSignals(True)
        if not checked:
            self._checked.clear()
        state = Qt.Checked if checked else Qt.Unchecked
        for index in range(self.count()):
            item = self.item(index)
            item.setCheckState(state)
            if checked:
                data = dict(item.data(Qt.UserRole) or {})
                self._checked[self._key(data)] = data
        self.blockSignals(False)
        self.selection_changed.emit(len(self._checked))

    def clear_cards(self, preserve_selection: bool = False) -> None:
        self._click_timer.stop()
        self._pending_item = None
        self.blockSignals(True)
        self.clear()
        self._items_by_url.clear()
        if not preserve_selection:
            self._checked.clear()
        self.blockSignals(False)
        self.selection_changed.emit(len(self._checked))
