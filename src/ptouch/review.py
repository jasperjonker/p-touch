"""Native confirmation for a prepared job, with no editing or printer access."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .finishing import cut_order
from .media import DPM


class Tape(QWidget):
    def __init__(self, device):
        super().__init__()
        self.setMinimumHeight(108)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.colors = [
            QColor(device.get(k, fallback)).rgb()
            for k, fallback in (("fg", "#111111"), ("bg", "#ffffff"))
        ]
        self.image = QImage()

    def show_image(self, mono, length):
        self.image = QImage(
            mono.tobytes(),
            mono.width,
            mono.height,
            (mono.width + 7) // 8,
            QImage.Format.Format_Mono,
        ).copy()
        self.image.setColorTable(self.colors)
        self.length = length
        self.update()

    def paintEvent(self, _event):
        if self.image.isNull():
            return
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), self.palette().alternateBase())
            scale = min(
                (self.width() - 24) / self.length, (self.height() - 24) / self.image.height()
            )
            w = self.length * scale
            h = self.image.height() * scale
            target = QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)
            painter.drawImage(target, self.image)
            painter.setPen(self.palette().mid().color())
            painter.drawRect(target)


def label(value=""):
    field = QLabel()
    field.setTextFormat(Qt.TextFormat.PlainText)
    field.setWordWrap(True)
    field.setText(value)
    return field


class PrintReview(QDialog):
    def __init__(self, parent, job, device, title, details, action):
        super().__init__(parent)
        self.job = job
        self.setWindowTitle("Review print job")
        self.setMinimumWidth(490)
        dark = self.palette().window().color().lightness() < 128
        background, foreground, edge, tint, accent = (
            ("#202832", "#edf3fa", "#566c84", "#182333", "#b0d0ff")
            if dark
            else ("#ffffff", "#182b40", "#bdccdf", "#ecf2f9", "#1959c7")
        )
        self.setStyleSheet(f"""
            QDialog, QLabel, QPushButton, QComboBox, QPlainTextEdit {{
                background-color: {background}; color: {foreground}; font-size: 14px;
            }}
            QLabel#title {{font-weight: 600; font-size: 20px}}
            QLabel#target {{color: {accent}; font-weight: 600}}
            QPushButton, QComboBox {{
                border: 1px solid {edge}; border-radius: 6px; padding: 7px 10px;
            }}
            QPushButton:focus, QComboBox:focus {{border: 2px solid {accent}; padding: 6px 9px}}
            QPushButton:hover {{background: {tint}}}
            QPushButton:disabled {{color: {edge}}}
            QPushButton#submit:enabled {{background: #1959c7; color: white; border-color: #1959c7}}
            QPushButton#submit:hover {{background: #12489e}}
            QPlainTextEdit {{background-color: {tint}; border: none; border-radius: 6px; padding: 4px}}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        heading = label(title)
        heading.setObjectName("title")
        layout.addWidget(heading)
        body, _, target = details.rpartition("\n")
        destination = label(target)
        destination.setObjectName("target")
        layout.addWidget(destination)
        summary = " · ".join(job.summary.splitlines())
        if len(summary) > 100:
            summary = summary[:99] + "…"
        self.summary = label(summary + body.removeprefix(job.summary))
        layout.addWidget(self.summary)

        navigation = QHBoxLayout()
        self.choices = QComboBox()
        self.choices.setAccessibleName("Prepared label")
        self.choices.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.choices.setMinimumContentsLength(14)
        self.previous = QPushButton("Previous")
        self.next = QPushButton("Next")
        for page in job.review:
            span = str(page.first + 1)
            if page.copies > 1:
                span += "–" + str(page.first + page.copies)
            unit = "Labels" if page.copies > 1 else "Label"
            self.choices.addItem(f"{unit} {span}    {' '.join(page.name.split())[:80]}")
        navigation.addWidget(self.previous)
        navigation.addWidget(self.choices, 1)
        navigation.addWidget(self.next)
        layout.addLayout(navigation)
        self.tape = Tape(device)
        layout.addWidget(self.tape, 1)
        self.cuts = label()
        layout.addWidget(self.cuts)
        self.payloads = QPlainTextEdit()
        self.payloads.setAccessibleName("Encoded values")
        self.payloads.setReadOnly(True)
        self.payloads.setFixedHeight(57)
        layout.addWidget(self.payloads)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.confirm = self.buttons.addButton(action, QDialogButtonBox.ButtonRole.AcceptRole)
        self.confirm.setObjectName("submit")
        self.confirm.setAutoDefault(False)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        cancel = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel.setDefault(True)
        cancel.setFocus()
        self.previous.clicked.connect(
            lambda: self.choices.setCurrentIndex(self.choices.currentIndex() - 1)
        )
        self.next.clicked.connect(
            lambda: self.choices.setCurrentIndex(self.choices.currentIndex() + 1)
        )
        self.choices.currentIndexChanged.connect(self.select)
        self.select(0)
        self.resize(648, 540)

    def select(self, index):
        page = self.job.review[index]
        self.previous.setEnabled(index > 0)
        self.next.setEnabled(index + 1 < len(self.job.review))
        try:
            self.tape.show_image(self.job.artwork(index), page.length)
        except (OSError, ValueError) as exc:
            self.confirm.setEnabled(False)
            self.summary.setText(str(exc))
            return
        self.tape.setAccessibleName(page.name)
        boundaries = self.job.finishing[page.first : page.first + page.copies]
        copies = "1 copy" if page.copies == 1 else f"{page.copies} copies"
        self.cuts.setText(f"{page.length / DPM:.1f} mm · {copies} · {cut_order(boundaries)}")
        self.payloads.setVisible(bool(page.codes))
        self.payloads.setPlainText("\n".join("Encoded value · " + value for value in page.codes))
