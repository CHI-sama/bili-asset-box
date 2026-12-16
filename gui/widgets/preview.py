from __future__ import annotations

import urllib.request
from pathlib import PurePosixPath
from urllib.parse import urlsplit

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QImageReader, QMovie, QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout

from .common import run_async


class PreviewDialog(QDialog):
    def __init__(self, data: dict, parent=None, on_toggle=None, selected=False):
        super().__init__(parent)
        self.setWindowTitle(data.get("name") or data.get("text") or data.get("alias") or "素材预览")
        self.resize(760, 640)
        self.setMinimumSize(400, 320)
        layout = QVBoxLayout(self)
        self.image = QLabel("正在加载原图…")
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setMinimumSize(1, 1)
        layout.addWidget(self.image, 1)
        self.meta = QLabel()
        self.meta.setWordWrap(True)
        self.meta.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.meta)
        self.original = QPixmap()
        self.movie = None
        url = data.get("gif_url") or data.get("webp_url") or data.get("img") or data.get("url") or ""
        self.meta.setText(url)
        self.selection_button = QPushButton("取消选择此素材" if selected else "选中此素材")
        self.selection_button.setVisible(on_toggle is not None)
        def toggle():
            checked = on_toggle()
            self.selection_button.setText("取消选择此素材" if checked else "选中此素材")
        self.selection_button.clicked.connect(toggle)
        layout.addWidget(self.selection_button)
        self.meta.setText(f"{PurePosixPath(urlsplit(url).path).suffix.lstrip('.').upper() or '资源'} · {url}")
        if not url or url.split("?")[0].lower().endswith((".mp4", ".json", ".bin", ".zip")):
            self.image.setText("此资源可下载后使用对应软件打开")
            return

        def fetch():
            request = urllib.request.Request(url, headers={"Referer": "https://www.bilibili.com/", "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.read()

        run_async(fetch, self._loaded, self._on_error)

    def _on_error(self, code: int, message: str) -> None:
        self.image.setText(f"预览加载失败：{message}")

    def _loaded(self, content: bytes) -> None:
        format_buffer = QBuffer()
        format_buffer.setData(QByteArray(content))
        format_buffer.open(QIODevice.ReadOnly)
        image_format = bytes(QImageReader(format_buffer).format()).decode("ascii", errors="replace").upper()
        self.buffer = QBuffer(self)
        self.buffer.setData(QByteArray(content))
        self.buffer.open(QIODevice.ReadOnly)
        movie = QMovie(self.buffer, QByteArray(), self)
        if movie.isValid() and movie.frameCount() > 1:
            self.movie = movie
            self.image.setMovie(movie)
            movie.jumpToFrame(0)
            size = movie.currentImage().size()
            self.movie_size = size
            self.meta.setText(f"{image_format} · {size.width()} × {size.height()} · 动图 · {len(content):,} 字节")
            movie.start()
        else:
            image = QImage.fromData(content)
            if image.isNull():
                self.image.setText("此文件无法作为图片预览，请下载后打开")
                return
            self.original = QPixmap.fromImage(image)
            self.meta.setText(f"{image_format} · {image.width()} × {image.height()} · {len(content):,} 字节")
        self._fit()

    def _fit(self) -> None:
        if self.movie:
            self.movie.setScaledSize(self.movie_size.scaled(self.image.size(), Qt.KeepAspectRatio))
        elif not self.original.isNull():
            self.image.setPixmap(self.original.scaled(self.image.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()
