import sys
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget,
    QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QStackedWidget
)
from PySide6.QtCore import Qt


class HomePage(QWidget):
    """ホーム画面"""
    def __init__(self, switch_page_callback):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(16)

        title = QLabel("ホーム画面")
        title.setStyleSheet("font-size: 24px; font-weight: bold;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # 3つの画面に飛ぶボタン
        btn1 = QPushButton("画面 1 へ移動")
        btn2 = QPushButton("画面 2 へ移動")
        btn3 = QPushButton("画面 3 へ移動")

        for btn, index in [(btn1, 1), (btn2, 2), (btn3, 3)]:
            btn.setMinimumSize(200, 44)
            btn.setStyleSheet("font-size: 16px;")
            # クリック時に指定したインデックスの画面へ切り替え
            btn.clicked.connect(lambda checked=False, i=index: switch_page_callback(i))
            layout.addWidget(btn)


class SubPage(QWidget):
    """遷移先の各画面（共通テンプレート）"""
    def __init__(self, title_text, go_home_callback):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(20)

        label = QLabel(title_text)
        label.setStyleSheet("font-size: 22px; font-weight: bold;")
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(label)

        back_btn = QPushButton("ホームに戻る")
        back_btn.setMinimumSize(160, 40)
        back_btn.clicked.connect(go_home_callback)
        layout.addWidget(back_btn)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("デスクトップアプリ（ベース）")
        self.resize(600, 400)

        # 画面を重ねて切り替えるウィジェット
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        # 各画面を作成して登録
        self.home_page = HomePage(self.switch_page)
        self.page1 = SubPage("画面 1 の中身", lambda: self.switch_page(0))
        self.page2 = SubPage("画面 2 の中身", lambda: self.switch_page(0))
        self.page3 = SubPage("画面 3 の中身", lambda: self.switch_page(0))

        self.stack.addWidget(self.home_page)  # index 0
        self.stack.addWidget(self.page1)      # index 1
        self.stack.addWidget(self.page2)      # index 2
        self.stack.addWidget(self.page3)      # index 3

    def switch_page(self, index: int):
        self.stack.setCurrentIndex(index)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())