from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton

from ..widgets.common import api_async, card, primary_button
from .base import Page, safe_name

QUALITY_LABELS = {127: "8K", 126: "杜比视界", 125: "HDR", 120: "4K", 116: "1080P 60帧", 112: "1080P 高码率", 80: "1080P", 74: "720P 60帧", 64: "720P", 32: "480P", 16: "360P"}


class VideoPage(Page):
    title = "视频"
    desc = "解析后选择分 P 和可用清晰度；已下载的视频会跳过，文件名包含 BV、分 P 和实际清晰度。"

    def __init__(self, win, parent=None):
        super().__init__(win, parent)
        self.info = {}
        self.pages = []
        self._generation = 0
        self._quality_generation = 0
        self._environment_generation = 0
        self._ffmpeg = ""
        self._quality_ready = False
        self._starting = False
        bar = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("粘贴 BV 号、av 号或视频链接")
        self.input.returnPressed.connect(self.parse)
        self.input.textChanged.connect(self.invalidate)
        bar.addWidget(self.input, 1)
        self.btn = primary_button("解析")
        self.btn.clicked.connect(self.parse)
        bar.addWidget(self.btn)
        self.body.addLayout(bar)
        frame, layout = card()
        self.title_label = QLabel("还没有解析视频")
        self.title_label.setObjectName("SectionTitle")
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        self.meta = QLabel()
        self.meta.setWordWrap(True)
        layout.addWidget(self.meta)
        self.page_combo = QComboBox()
        self.page_combo.setMinimumWidth(120)
        self.page_combo.currentIndexChanged.connect(self._load_quality)
        layout.addWidget(self.page_combo)
        row = QHBoxLayout()
        row.addWidget(QLabel("实际可用清晰度"))
        self.q_combo = QComboBox()
        row.addWidget(self.q_combo, 1)
        self.dl_btn = primary_button("下载此分 P")
        self.dl_btn.setEnabled(False)
        self.dl_btn.clicked.connect(self.download)
        row.addWidget(self.dl_btn)
        layout.addLayout(row)
        self.body.addWidget(frame)
        self.hint = QLabel("正在检查 ffmpeg…")
        self.hint.setWordWrap(True)
        self.body.addWidget(self.hint)
        settings_button = QPushButton("设置 ffmpeg 路径")
        settings_button.clicked.connect(lambda: self.win.go_level1(6))
        self.body.addWidget(settings_button)
        self.body.addStretch(1)
        QTimer.singleShot(0, self.refresh_environment)

    def invalidate(self, *_args):
        self._generation += 1
        self._quality_generation += 1
        self.info = {}
        self.pages = []
        self._quality_ready = False
        self._starting = False
        self.page_combo.clear()
        self.q_combo.clear()
        self.dl_btn.setEnabled(False)
        self.btn.setEnabled(True)
        self.title_label.setText("等待解析新视频")
        self.meta.clear()

    def refresh_environment(self):
        self._environment_generation += 1
        generation = self._environment_generation
        self._ffmpeg = ""
        self._update_download()

        def ready(result):
            if generation != self._environment_generation:
                return
            self._ffmpeg = result.get("ffmpeg", "") if result.get("available") else ""
            self.hint.setText(f"ffmpeg 已就绪：{self._ffmpeg}" if self._ffmpeg else "请先在设置中指定可用的 ffmpeg.exe，再下载视频。")
            self._update_download()

        def failed(code, message):
            if generation == self._environment_generation:
                self.hint.setText(f"ffmpeg 检查失败：{message}")
        api_async(self.core, "video_environment", {"ffmpeg": self.settings.get("ffmpeg", "")}, ready, failed)

    def _update_download(self):
        self.dl_btn.setEnabled(bool(self._ffmpeg and self.info and self._quality_ready and not self._starting))

    def parse(self):
        text = self.input.text().strip()
        if not text:
            self.notify("先粘贴视频链接或 BV 号", "warn")
            return
        self.invalidate()
        generation = self._generation
        self.btn.setEnabled(False)
        self.title_label.setText("正在解析…")
        api_async(self.core, "video_info", {"input": text},
                  lambda result: self._on_info(result) if generation == self._generation else None,
                  lambda code, message: self._on_err(code, message) if generation == self._generation else None)

    def _on_info(self, result):
        self.btn.setEnabled(True)
        self.info = result
        self.pages = result.get("pages", [])
        self.title_label.setText(result.get("title") or "未命名视频")
        self.meta.setText(f"{result.get('bvid')} · {result.get('owner')} · {len(self.pages)} P")
        self.page_combo.blockSignals(True)
        self.page_combo.clear()
        for part in self.pages:
            self.page_combo.addItem(f"P{part.get('page')} {part.get('title') or ''}", part.get("cid"))
        self.page_combo.blockSignals(False)
        self._load_quality()

    def _on_err(self, code, message):
        self.btn.setEnabled(True)
        self.title_label.setText("解析失败，请修改输入后重试")
        self.meta.setText(message)
        self._update_download()

    def _load_quality(self, *_args):
        self._quality_generation += 1
        generation = self._quality_generation
        self.q_combo.clear()
        self._quality_ready = False
        self._update_download()
        cid = self.page_combo.currentData()
        if not cid or not self.info:
            return
        self.meta.setText("正在获取此分 P 的可用清晰度…")

        def ready(result):
            if generation != self._quality_generation:
                return
            qualities = sorted({int(stream.get("quality", 0)) for stream in result.get("videos", []) if stream.get("url")}, reverse=True)
            for quality in qualities:
                self.q_combo.addItem(QUALITY_LABELS.get(quality, f"清晰度 {quality}"), quality)
            self._quality_ready = bool(qualities)
            self.meta.setText("选择的档位以下载时实际返回的视频流为准；文件名记录实际清晰度。" if qualities else "此分 P 暂无可下载视频流，请登录或重试。")
            self._update_download()

        def failed(code, message):
            if generation == self._quality_generation:
                self.meta.setText(f"获取清晰度失败：{message}；重新解析可重试。")
        api_async(self.core, "video_playurl", {"bvid": self.info.get("bvid", ""), "cid": int(cid), "qn": 127}, ready, failed)

    def download(self):
        cid = self.page_combo.currentData()
        quality = self.q_combo.currentData()
        if not self.info or not cid or not quality or not self._ffmpeg or self._starting:
            return
        generation = self._generation
        quality_generation = self._quality_generation
        self._starting = True
        self._update_download()

        def start(result):
            if generation != self._generation or quality_generation != self._quality_generation:
                self._starting = False
                self._update_download()
                return
            self._starting = False
            if not result.get("available"):
                self._ffmpeg = ""
                self.hint.setText("ffmpeg 已不可用，请到设置中重新选择。")
                self._update_download()
                return
            part = self.pages[self.page_combo.currentIndex()]
            name = safe_name(f"{self.info.get('title') or '视频'}_P{part.get('page', 1)}", 60)
            spec = {"type": "video", "out_dir": str(self.download_dir() / "videos"), "bvid": self.info.get("bvid", ""), "cid": int(cid), "qn": int(quality), "name": name, "ffmpeg": result["ffmpeg"], "title": f"{name} · {QUALITY_LABELS.get(quality, quality)}"}
            try:
                job_id = self.tracker.start(spec, meta={"title": spec["title"]})
                self.win.downloads_page.attach(job_id, spec["title"], 1)
                self.notify(f"已加入任务：{spec['title']}", "ok")
            except Exception as error:
                self.notify(f"无法开始下载：{error}", "error")
            self._update_download()

        def failed(code, message):
            if generation == self._generation:
                self._starting = False
                self._update_download()
                self.notify(f"下载前检查失败：{message}", "error")
        api_async(self.core, "video_environment", {"ffmpeg": self.settings.get("ffmpeg", "")}, start, failed)
