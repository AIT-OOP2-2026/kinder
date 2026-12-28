"""曲の分離を開始し、処理状況と出力先を表示する画面。"""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFormLayout, QHBoxLayout, QLabel, QProgressBar,
    QPushButton, QVBoxLayout, QWidget,
)

from core.separator import separate, separation_progress


# 生成AI（ChatGPT）による実装。画面と実機での動作確認は別途実施する。
_STATUS_NAMES = {
    "waiting": "待機中", "processing": "処理中", "done": "完了", "error": "エラー",
}
_SEPARATED_DIR = Path(__file__).resolve().parents[1] / "data" / "separated"


def _song_model():
    # 担当 A のモデルを画面の生成時に参照する。
    from models import Song
    return Song


class _SeparationThread(QThread):
    progress = Signal(int)

    def __init__(self, source: str, output: str, parent=None):
        super().__init__(parent)
        self.source = source
        self.output = output
        self.result = None
        self.error = None

    def run(self):
        try:
            with separation_progress(self.progress.emit):
                self.result = separate(self.source, self.output)
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__


class SeparateView(QWidget):
    """Song 一覧から曲を選び、バックグラウンドで分離する。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._worker = None
        self._song_id = None

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("ボーカル・伴奏の分離"))
        form = QFormLayout()
        self.song_selector = QComboBox()
        self.refresh_button = QPushButton("一覧を更新")
        selection = QHBoxLayout()
        selection.addWidget(self.song_selector, 1)
        selection.addWidget(self.refresh_button)
        form.addRow("曲", selection)
        layout.addLayout(form)

        self.start_button = QPushButton("分離開始")
        layout.addWidget(self.start_button)
        self.status_label = QLabel("待機中")
        self.status_label.setTextFormat(Qt.PlainText)
        layout.addWidget(self.status_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)
        self.paths_label = QLabel()
        self.paths_label.setTextFormat(Qt.PlainText)
        self.paths_label.setWordWrap(True)
        self.paths_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.paths_label)
        self.error_label = QLabel()
        self.error_label.setTextFormat(Qt.PlainText)
        self.error_label.setWordWrap(True)
        self.error_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.error_label)
        layout.addStretch()

        self.refresh_button.clicked.connect(self.refresh_songs)
        self.song_selector.currentIndexChanged.connect(self._show_selection)
        self.start_button.clicked.connect(self._start)
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._wait_for_worker)
        self.refresh_songs()

    def showEvent(self, event):
        super().showEvent(event)
        if self._worker is None:
            self.refresh_songs()

    def refresh_songs(self):
        if self._worker is not None:
            return
        selected_id = self.song_selector.currentData()
        try:
            Song = _song_model()
            songs = list(Song.select().order_by(Song.created_at.desc()))
        except Exception as exc:
            self.song_selector.clear()
            self.status_label.setText("曲一覧を読み込めませんでした。")
            self.error_label.setText(f"曲一覧を読み込めませんでした: {exc}")
            self.paths_label.clear()
            self.start_button.setEnabled(False)
            return
        self.song_selector.blockSignals(True)
        try:
            self.song_selector.clear()
            for song in songs:
                self.song_selector.addItem(song.title, song.id)
            index = self.song_selector.findData(selected_id) if selected_id is not None else -1
            if index >= 0:
                self.song_selector.setCurrentIndex(index)
        finally:
            self.song_selector.blockSignals(False)
        self._show_selection()

    def _show_selection(self, *_):
        self.paths_label.clear()
        self.error_label.clear()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        if self.song_selector.currentData() is None:
            self.status_label.setText("曲を追加してください。")
            self.start_button.setEnabled(False)
            return
        self.start_button.setEnabled(self._worker is None)
        try:
            song = _song_model().get_by_id(self.song_selector.currentData())
            self._display_song(song)
        except Exception as exc:
            self.error_label.setText(f"曲を読み込めませんでした: {exc}")
            self.start_button.setEnabled(False)

    def _display_song(self, song):
        self.status_label.setText(f"状態: {_STATUS_NAMES.get(song.status, song.status)}")
        if song.status == "done":
            self.progress_bar.setValue(100)
        if song.status == "processing":
            self.progress_bar.setRange(0, 0)
        self.paths_label.setText("\n".join(
            f"{label}: {path}" for label, path in (
                ("ボーカル", song.vocals_path), ("伴奏", song.accomp_path),
            ) if path
        ))
        self.error_label.setText(song.error_message or "")

    @staticmethod
    def _save_status(song, status, error=None, result=None):
        song.status = status
        song.error_message = error
        if result is not None:
            song.vocals_path, song.accomp_path = result
        if hasattr(song, "updated_at"):
            song.updated_at = datetime.now()
        song.save()

    def _start(self):
        if self._worker is not None or self.song_selector.currentData() is None:
            return
        self._song_id = self.song_selector.currentData()
        try:
            song = _song_model().get_by_id(self._song_id)
            self._save_status(song, "processing")
        except Exception as exc:
            self.error_label.setText(f"分離を開始できませんでした: {exc}")
            return
        self._display_song(song)
        self.song_selector.setEnabled(False)
        self.refresh_button.setEnabled(False)
        self.start_button.setEnabled(False)
        self._worker = _SeparationThread(
            song.source_path, str(_SEPARATED_DIR / str(song.id)), self,
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._finish)
        self._worker.start()

    def _on_progress(self, value):
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(value)

    def _finish(self):
        worker = self._worker
        if worker is None:
            return
        error = worker.error
        if not error and worker.result is None:
            error = "分離結果を取得できませんでした。"
        save_error = None
        try:
            song = _song_model().get_by_id(self._song_id)
            if error:
                self._save_status(song, "error", error=error)
            else:
                self._save_status(song, "done", result=worker.result)
        except Exception as exc:
            save_error = f"分離結果を保存できませんでした: {exc}"
        self._worker = None
        worker.deleteLater()
        self.song_selector.setEnabled(True)
        self.refresh_button.setEnabled(True)
        self.refresh_songs()
        if save_error:
            self.error_label.setText("\n".join(filter(None, (save_error, error))))

    def _wait_for_worker(self):
        # 実行中の QThread を破棄しないよう、終了時に結果を保存してから閉じる。
        if self._worker is not None:
            self._worker.wait()
            self._finish()
