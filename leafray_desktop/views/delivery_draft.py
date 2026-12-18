"""Show a project-scoped video delivery draft and save the selected thumbnail."""

from base64 import b64decode
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout,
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
    preview.setPixmap(image.scaled(620, 260, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    layout.addWidget(preview)
    layout.addWidget(QLabel(f"Frame at {draft['thumbnail_time_ms'] / 1000:.2f} s · Local draft · Private visibility"))

    metadata = draft["metadata"]
    fields = QFormLayout()
    title = QLineEdit(metadata["title"])
    title.setMaxLength(100)
    description = QPlainTextEdit(metadata["description"] + "\n\n" + " ".join(metadata["hashtags"]))
    description.setMinimumHeight(80)
    tags = QLineEdit(", ".join(metadata["tags"]))
    fields.addRow("Title", title)
    fields.addRow("Description", description)
    fields.addRow("Tags", tags)
    layout.addLayout(fields)
    advice = QLabel()
    advice.setTextFormat(Qt.TextFormat.PlainText)
    advice.setWordWrap(True)
    advice.setText(f"Review the suggested title and chapter marks before use. {metadata['positioning']}\n"
                   f"Audience suggestion: {metadata['audience']}")
    layout.addWidget(advice)
    actions = QHBoxLayout()
    save = QPushButton("Save Thumbnail…")
    save_draft = QPushButton("Save Draft...")
    copy = QPushButton("Copy Draft")
    concept = QPushButton("Copy Thumbnail Brief")
    close = QPushButton("Close")
    actions.addWidget(save)
    actions.addWidget(save_draft)
    actions.addWidget(copy)
    actions.addWidget(concept)
    actions.addStretch(1)
    actions.addWidget(close)
    layout.addLayout(actions)

    def save_thumbnail():
        from leafray_stack.runtime_paths import outputs_dir

        target, _ = QFileDialog.getSaveFileName(dialog, "Save YouTube Thumbnail", str(outputs_dir() / "leafray-thumbnail.jpg"), "JPEG (*.jpg)")
        if not target:
            return
        try:
            with Path(target).open("xb") as output:
                output.write(jpeg)
        except OSError:
            QMessageBox.warning(dialog, "Thumbnail could not be saved", "Choose a new file in a writable folder.")

    def export_draft():
        from leafray_stack.runtime_paths import outputs_dir

        target, _ = QFileDialog.getSaveFileName(dialog, "Save Local Draft", str(outputs_dir() / "leafray-draft.json"), "JSON (*.json)")
        if not target:
            return
        payload = {
            "visibility": "private",
            "video_sha256": draft["video_sha256"],
            "thumbnail_sha256": draft["thumbnail_sha256"],
            "thumbnail_time_ms": draft["thumbnail_time_ms"],
            "title": title.text().strip(),
            "description": description.toPlainText().strip(),
            "tags": [tag.strip() for tag in tags.text().split(",") if tag.strip()],
            "thumbnail_concept": metadata["thumbnail_concept"],
            "audience": metadata["audience"],
            "positioning": metadata["positioning"],
        }
        try:
            with Path(target).open("x", encoding="utf8") as output:
                json.dump(payload, output, indent=2, ensure_ascii=False)
        except OSError:
            QMessageBox.warning(dialog, "Draft could not be saved", "Choose a new file in a writable folder.")

    save_draft.clicked.connect(export_draft)
    concept.clicked.connect(lambda: QApplication.clipboard().setText(metadata["thumbnail_concept"]))
    save.clicked.connect(save_thumbnail)
    copy.clicked.connect(lambda: QApplication.clipboard().setText(
        f"{title.text()}\n\n{description.toPlainText()}\n\nTags: {tags.text()}\n\n"
        f"Thumbnail: {metadata['thumbnail_concept']}"
    ))
    close.clicked.connect(dialog.accept)
    dialog.exec()
