"""Show a project-scoped video delivery draft and save the selected thumbnail."""

from base64 import b64decode
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout,
)


def show_delivery_draft(parent, draft: dict) -> None:
    dialog = QDialog(parent)
    dialog.setWindowTitle("YouTube Delivery Draft")
    dialog.resize(660, 630)
    layout = QVBoxLayout(dialog)
    jpeg = b64decode(draft["thumbnail_jpeg"], validate=True)
    image = QPixmap()
    if not image.loadFromData(jpeg, "JPEG"):
        QMessageBox.warning(parent, "Thumbnail unavailable", "LeafRay could not open the generated thumbnail.")
        return
    preview = QLabel()
    preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
    preview.setPixmap(image.scaled(620, 330, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    layout.addWidget(preview)
    layout.addWidget(QLabel(f"Frame at {draft['thumbnail_time_ms'] / 1000:.2f} s · Local draft · Private visibility"))

    metadata = draft["metadata"]
    editor = QPlainTextEdit(
        f"{metadata['title']}\n\n{metadata['description']}\n\n"
        f"Tags: {', '.join(metadata['tags'])}\n"
        f"{' '.join(metadata['hashtags'])}\n\n"
        f"Thumbnail: {metadata['thumbnail_concept']}"
    )
    layout.addWidget(editor, 1)
    advice = QLabel()
    advice.setTextFormat(Qt.TextFormat.PlainText)
    advice.setWordWrap(True)
    advice.setText(f"Review the suggested title and chapter marks before use. {metadata['positioning']}\n"
                   f"Audience suggestion: {metadata['audience']}")
    layout.addWidget(advice)
    actions = QHBoxLayout()
    save = QPushButton("Save Thumbnail…")
    copy = QPushButton("Copy Draft")
    close = QPushButton("Close")
    actions.addWidget(save)
    actions.addWidget(copy)
    actions.addStretch(1)
    actions.addWidget(close)
    layout.addLayout(actions)

    def save_thumbnail():
        target, _ = QFileDialog.getSaveFileName(dialog, "Save YouTube Thumbnail", "leafray-thumbnail.jpg", "JPEG (*.jpg)")
        if not target:
            return
        try:
            with Path(target).open("xb") as output:
                output.write(jpeg)
        except OSError:
            QMessageBox.warning(dialog, "Thumbnail could not be saved", "Choose a new file in a writable folder.")

    save.clicked.connect(save_thumbnail)
    copy.clicked.connect(lambda: QApplication.clipboard().setText(editor.toPlainText()))
    close.clicked.connect(dialog.accept)
    dialog.exec()
