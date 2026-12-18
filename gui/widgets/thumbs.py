"""thumbs.py —— 缩略图异步加载。

B 站的封面图都是 https 的 i0/i1.hdslb.com，直接 GET 就行（不需要 Cookie）。
为了不卡界面，这里用 QThreadPool + urllib 在后台线程下载，落盘缓存到
.cache/thumbs/，下次启动直接读本地。

注意：这里**不**走 C++ 内核。缩略图数量多、体积小、失败也无所谓，
用 Python 自己下载更省事，也不会占用内核的下载任务和限速额度。
"""
from __future__ import annotations

import hashlib
import logging
import ssl
import threading
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, QRect, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter

from ..core_bridge import ROOT
from ..paths import BUNDLE_DIR

CACHE_DIR = ROOT / ".cache" / "thumbs"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
_log = logging.getLogger("bili")

# Qt 能直接解码的图片扩展名；其余（json/bin/zip/mp4…）用占位图代替
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".avif", ".ico"}


def ext_of_url(url: str) -> str:
    """取 URL 的小写扩展名（带点），没有就返回空串。"""
    path = url.split("?")[0].split("#")[0]
    dot = path.rfind(".")
    return path[dot:].lower() if dot != -1 and len(path) - dot <= 6 else ""


def cache_path_for(url: str) -> Path:
    """返回 URL 对应的缩略图磁盘缓存路径。"""
    key = hashlib.md5(url.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{key}.img"


def build_ssl_context() -> ssl.SSLContext:
    """构建同时包含系统根证书与内置 CA 的 SSL 上下文。"""
    ctx = ssl.create_default_context()
    for name in ("ca-bundle.crt", "cacert.pem"):
        ca_bundle = BUNDLE_DIR / "third_party" / name
        if ca_bundle.is_file():
            try:
                ctx.load_verify_locations(cafile=str(ca_bundle))
                break
            except Exception as exc:
                _log.warning("加载内置 CA 证书失败 %s: %s", ca_bundle, exc)
    return ctx


def fetch_url_bytes(
    url: str,
    timeout: int = 15,
    stopped: threading.Event | None = None,
    proxy: str = "",
) -> bytes:
    """通过 urllib 下载资源字节，显式挂载 HTTPSHandler 与可选代理。"""
    req = urllib.request.Request(
        url, headers={"User-Agent": UA, "Referer": "https://www.bilibili.com/"}
    )
    handlers: list[urllib.request.BaseHandler] = [
        urllib.request.HTTPSHandler(context=build_ssl_context())
    ]
    proxy = (proxy or "").strip()
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    opener = urllib.request.build_opener(*handlers)
    with opener.open(req, timeout=timeout) as resp:
        chunks = []
        while not (stopped and stopped.is_set()):
            chunk = resp.read(64 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        if stopped and stopped.is_set():
            return b""
        return b"".join(chunks)


_placeholder_cache: dict[str, QImage] = {}


def placeholder_image(text: str, size: int = 150) -> QImage:
    """给非图片素材画一张占位图：深色底 + 居中类型文字（不联网）。"""
    key = f"{text}:{size}"
    if key in _placeholder_cache:
        return _placeholder_cache[key]
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(QColor("#1B1F29"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor("#39404E"))
    p.drawRoundedRect(QRect(6, 6, size - 12, size - 12), 10, 10)
    p.setPen(QColor("#8A94A6"))
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(max(14, size // 7))
    f.setBold(True)
    p.setFont(f)
    p.drawText(QRect(0, 0, size, size), Qt.AlignCenter, text)
    p.end()
    _placeholder_cache[key] = img
    return img


class _Signals(QObject):
    done = Signal(str, QImage)  # url, 图片
    failed = Signal(str, str)  # url, 失败原因


class _Fetch(QRunnable):
    def __init__(
        self,
        url: str,
        signals: _Signals,
        cache: Path,
        stopped: threading.Event,
        proxy: str = "",
    ):
        super().__init__()
        self.url = url
        self.signals = signals
        self.cache = cache
        self.stopped = stopped
        self.proxy = proxy
        self.setAutoDelete(True)

    def _emit_failed(self, reason: str) -> None:
        _log.warning("缩略图加载失败 %s: %s", self.url, reason)
        if not self.stopped.is_set():
            self.signals.failed.emit(self.url, reason)

    def run(self) -> None:
        if self.stopped.is_set():
            return
        data = b""
        img = QImage()
        # 先看磁盘缓存；若缓存损坏则删掉重拉
        if self.cache.exists():
            try:
                data = self.cache.read_bytes()
            except OSError:
                data = b""
            if data and img.loadFromData(data):
                if not self.stopped.is_set():
                    self.signals.done.emit(self.url, img)
                return
            data = b""
            try:
                self.cache.unlink(missing_ok=True)
            except OSError:
                pass
        reason = ""
        try:
            data = fetch_url_bytes(self.url, timeout=15, stopped=self.stopped, proxy=self.proxy)
        except Exception as exc:
            reason = str(exc) or type(exc).__name__
            data = b""
        if self.stopped.is_set():
            return
        if not data:
            self._emit_failed(reason or "响应为空")
            return
        if img.loadFromData(data):
            try:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                self.cache.write_bytes(data)
            except OSError as exc:
                _log.warning("写入缩略图缓存失败 %s: %s", self.cache, exc)
            if not self.stopped.is_set():
                self.signals.done.emit(self.url, img)
            return
        self._emit_failed("图片解码失败")


class ThumbPool(QObject):
    """全应用共享的缩略图加载器：按 URL 去重、内存缓存。"""

    image_ready = Signal(str, QImage)
    image_failed = Signal(str, str)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(6)
        self._signals = _Signals(self)
        self._signals.done.connect(self._on_done)
        self._signals.failed.connect(self._on_failed)
        self._stopped = threading.Event()
        self._memory: dict[str, QImage] = {}
        self._pending: set[str] = set()
        self._proxy = ""

    def set_proxy(self, proxy: str) -> None:
        self._proxy = (proxy or "").strip()

    def get(self, url: str) -> QImage | None:
        """有缓存立刻返回，没有就返回 None 并触发后台加载。"""
        if not url or self._stopped.is_set():
            return None
        if url in self._memory:
            return self._memory[url]
        if url not in self._pending:
            self._pending.add(url)
            self._pool.start(
                _Fetch(url, self._signals, cache_path_for(url), self._stopped, self._proxy)
            )
        return None

    def _on_done(self, url: str, img: QImage) -> None:
        if self._stopped.is_set():
            return
        self._pending.discard(url)
        self._memory[url] = img
        self.image_ready.emit(url, img)

    def _on_failed(self, url: str, reason: str) -> None:
        if self._stopped.is_set():
            return
        self._pending.discard(url)
        self.image_failed.emit(url, reason)

    def shutdown(self) -> None:
        self._stopped.set()
        self._pool.clear()
        self._pool.waitForDone()
        self._pending.clear()
