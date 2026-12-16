from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout

from ..widgets.common import card
from .base import Page

STATES = {"pending": "等待中", "running": "下载中", "cancelling": "正在取消", "done": "完成", "partial": "部分失败", "failed": "失败", "cancelled": "已取消", "interrupted": "未完成", "skipped": "已跳过"}
ACTIVE = {"pending", "running", "cancelling"}


class DownloadsPage(Page):
    title = "任务"
    desc = "选择任务可查看文件、打开下载目录、取消或重试未完成文件；历史会自动保存。"

    def __init__(self, win, parent=None):
        super().__init__(win, parent)
        self.rows = {}
        top = QHBoxLayout()
        self.summary = QLabel("暂无任务")
        top.addWidget(self.summary, 1)
        self.filter = QComboBox()
        self.filter.addItems(["全部任务", "进行中", "已结束"])
        self.filter.currentIndexChanged.connect(self._filter_rows)
        top.addWidget(self.filter)
        self.cancel_btn = QPushButton("取消全部")
        self.cancel_btn.clicked.connect(self._cancel_all)
        top.addWidget(self.cancel_btn)
        self.body.addLayout(top)
        frame, layout = card(padding=8)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["任务", "状态", "完成进度", "说明"])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        header = self.table.horizontalHeader()
        header.setMinimumSectionSize(60)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column, width in ((1, 78), (2, 112), (3, 140)):
            header.setSectionResizeMode(column, QHeaderView.Interactive)
            self.table.setColumnWidth(column, width)
        self.table.itemSelectionChanged.connect(self._actions)
        self.table.itemDoubleClicked.connect(lambda *_args: self._details())
        layout.addWidget(self.table)
        self.body.addWidget(frame, 1)
        actions = QHBoxLayout()
        self.stop_one = QPushButton("取消此任务")
        self.stop_one.clicked.connect(self._cancel_selected)
        self.retry_btn = QPushButton("重试未完成")
        self.retry_btn.clicked.connect(self._retry)
        self.folder_btn = QPushButton("打开目录")
        self.folder_btn.clicked.connect(self._open_folder)
        self.details_btn = QPushButton("文件详情")
        self.details_btn.clicked.connect(self._details)
        for button in (self.stop_one, self.retry_btn, self.folder_btn, self.details_btn):
            actions.addWidget(button)
        self.body.addLayout(actions)
        self.empty = QLabel("暂无下载任务；开始下载后可在这里跟踪。")
        self.empty.setWordWrap(True)
        self.body.addWidget(self.empty)
        self.tracker.job_added.connect(self._add)
        self.tracker.job_progress.connect(self._update)
        self.tracker.job_finished.connect(self._finished)
        self.tracker.job_event.connect(self._event)
        self.tracker.history_warning.connect(lambda message: self.notify(message, "warn"))
        for record in self.tracker.records.values():
            self._add(record)
        self._refresh_summary()
        self._actions()
        if self.tracker.history_error:
            self.empty.setText(self.tracker.history_error)
            self.empty.show()

    def attach(self, job_id, title, total):
        record = self.tracker.jobs.get(job_id)
        if record:
            if record["record_id"] not in self.rows:
                self._add(record)
            self.table.selectRow(self.rows[record["record_id"]])

    def _add(self, record):
        identity = record["record_id"]
        if identity in self.rows:
            self._update(record)
            return
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.rows[identity] = row
        title = QTableWidgetItem(record["title"])
        title.setData(Qt.UserRole, identity)
        self.table.setItem(row, 0, title)
        bar = QProgressBar()
        bar.setFormat("%v / %m")
        bar.setStyleSheet("QProgressBar { color: #FFFFFF; background: #292F3B; } QProgressBar::chunk { background: #A73568; }")
        self.table.setCellWidget(row, 2, bar)
        self._update(record)

    def _update(self, record):
        row = self.rows.get(record.get("record_id"))
        if row is None:
            return
        state = record.get("state", "pending")
        status = QTableWidgetItem(STATES.get(state, state))
        status.setForeground(QColor({"done": "#3DDC97", "partial": "#FFC757", "failed": "#FF6B6B", "running": "#79BAFF"}.get(state, "#9AA3B2")))
        self.table.setItem(row, 1, status)
        completed = record.get("done", 0) + record.get("skipped", 0)
        total = record.get("total", 1)
        bar = self.table.cellWidget(row, 2)
        bar.setRange(0, max(1, total))
        bar.setValue(completed)
        text = f"成功 {record.get('done', 0)} · 跳过 {record.get('skipped', 0)} · 失败 {record.get('failed', 0)}"
        if record.get("message"):
            text += " · " + record["message"]
        if record.get("phase") and state in ACTIVE:
            text += " · " + record["phase"]
        if record.get("quality"):
            text += f" · 实际清晰度 q{record['quality']}"
        detail = QTableWidgetItem(text)
        detail.setToolTip(text)
        self.table.setItem(row, 3, detail)
        self.table.item(row, 0).setToolTip(record["title"] + "\n" + record["spec"].get("out_dir", ""))
        self._filter_rows()
        self._refresh_summary()
        self._actions()

    def _event(self, event):
        if event.get("type") in ("log", "fatal", "file_error"):
            record = self.tracker.records.get(event.get("record_id"))
            if record:
                self._update(record)

    def _finished(self, record):
        self._update(record)
        state = record.get("state")
        self.notify(f"{record['title']}：{STATES.get(state, state)}；可在任务页打开目录或查看文件。", "ok" if state == "done" else "warn")

    def _selected(self):
        row = self.table.currentRow()
        if row < 0 or self.table.isRowHidden(row):
            return None
        return self.tracker.records.get(self.table.item(row, 0).data(Qt.UserRole))

    def _actions(self):
        record = self._selected()
        active = bool(record and record.get("state") in ACTIVE)
        self.stop_one.setEnabled(active)
        self.retry_btn.setEnabled(bool(record and record.get("state") in ("partial", "failed", "cancelled", "interrupted")))
        self.folder_btn.setEnabled(bool(record))
        self.details_btn.setEnabled(bool(record))

    def _filter_rows(self, *_args):
        mode = self.filter.currentIndex()
        for identity, row in self.rows.items():
            active = self.tracker.records[identity].get("state") in ACTIVE
            self.table.setRowHidden(row, (mode == 1 and not active) or (mode == 2 and active))
        self._actions()

    def _refresh_summary(self):
        records = list(self.tracker.records.values())
        active = sum(record.get("state") in ACTIVE for record in records)
        ended = len(records) - active
        self.summary.setText(f"进行中 {active} · 历史 {ended} · 共 {len(records)} 个任务" if records else "暂无任务")
        self.cancel_btn.setEnabled(bool(active))
        self.empty.setVisible(not records)

    def _cancel_all(self):
        for job_id in list(self.tracker.jobs):
            self.tracker.cancel(job_id)

    def _cancel_selected(self):
        record = self._selected()
        if record:
            self.tracker.cancel(record["job_id"])

    def _retry(self):
        record = self._selected()
        if record:
            try:
                job_id = self.tracker.retry(record["record_id"])
                self.attach(job_id, record["title"], record["total"])
                self.notify("未完成文件已加入新任务", "ok")
            except Exception as error:
                self.notify(f"无法重试：{error}", "error")

    def _open_folder(self):
        record = self._selected()
        if record:
            directory = record["spec"].get("out_dir", "")
            paths = [str(Path(item["path"]).parent) for item in record.get("files", []) if item.get("path")]
            if paths:
                import os

                directory = os.path.commonpath(paths)
            path = Path(record.get("output") or directory)
            if path.is_file():
                path = path.parent
            if path.is_dir():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))
            else:
                self.notify("下载目录已移动或尚未创建", "warn")

    def _details(self):
        record = self._selected()
        if not record:
            return
        dialog = QDialog(self)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.setWindowTitle(record["title"])
        dialog.resize(880, 480)
        layout = QVBoxLayout(dialog)
        description = QLabel(record.get("message") or "双击文件可打开已下载的文件；路径和失败原因可选中复制。")
        description.setWordWrap(True)
        layout.addWidget(description)
        files = record.get("files") or [{"name": record["title"], "path": record.get("output", ""), "state": record.get("state"), "message": record.get("message", "")}]
        table = QTableWidget(len(files), 4)
        table.setHorizontalHeaderLabels(["文件", "状态", "原因", "路径"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for row, item in enumerate(files):
            for column, value in enumerate((item.get("name", ""), STATES.get(item.get("state"), item.get("state", "")), item.get("message", ""), item.get("path", ""))):
                cell = QTableWidgetItem(str(value))
                cell.setToolTip(str(value))
                table.setItem(row, column, cell)
        def open_file(item):
            path = Path(files[item.row()].get("path") or "")
            if path.is_file():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))
        table.itemDoubleClicked.connect(open_file)
        layout.addWidget(table)
        copy_button = QPushButton("复制选中文件信息")
        def copy_selection():
            rows = sorted({item.row() for item in table.selectedItems()})
            text = "\n".join("\t".join(table.item(row, column).text() for column in range(4)) for row in rows)
            QGuiApplication.clipboard().setText(text)
        copy_button.clicked.connect(copy_selection)
        layout.addWidget(copy_button)
        dialog.show()
