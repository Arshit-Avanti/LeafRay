"""Advanced Engine Diagnostics panel: worker PID, codecs, AppContainer, RAM/disk, and roadmap."""

from typing import Any

from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..theme import COLORS, apply_glass_shadow, mono_font, ui_font
from ..widgets.common import MetricTile, StatusBadge, format_bytes


class EngineStatusView(QWidget):
    """Dedicated diagnostics view keeping low-level worker telemetry out of creative workspaces."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(4, 8, 4, 24)
        lay.setSpacing(16)

        m_row = QHBoxLayout()
        m_row.setSpacing(12)
        self._m_worker = MetricTile("Worker Process", "-", "Named Pipe IPC")
        self._m_ram = MetricTile("Available RAM", "-", "Target 16 GiB")
        self._m_disk = MetricTile("Data Storage Free", "-", "Local D: Root")
        self._m_slots = MetricTile("Job Slots", "-", "1 heavy · 2 light")
        for m in (self._m_worker, self._m_ram, self._m_disk, self._m_slots):
            m_row.addWidget(m, 1)
        lay.addLayout(m_row)

        cap_card = QFrame()
        cap_card.setObjectName("GlassCard")
        apply_glass_shadow(cap_card, blur=18, y_offset=5, alpha=14)
        cl = QVBoxLayout(cap_card)
        cl.setContentsMargins(18, 16, 18, 16)
        cl.setSpacing(8)
        ct = QLabel("Worker & Sandboxed Decoder Diagnostics")
        ct.setObjectName("SectionTitle")
        cl.addWidget(ct)
        self._cap_details = QLabel("Loading worker diagnostics...")
        self._cap_details.setFont(mono_font(9))
        self._cap_details.setStyleSheet(f"color: {COLORS['ink_secondary']};")
        self._cap_details.setWordWrap(True)
        cl.addWidget(self._cap_details)
        lay.addWidget(cap_card)

        ext_card = QFrame()
        ext_card.setObjectName("GlassCard")
        apply_glass_shadow(ext_card, blur=18, y_offset=5, alpha=14)
        el = QVBoxLayout(ext_card)
        el.setContentsMargins(18, 16, 18, 16)
        el.setSpacing(10)
        eh = QHBoxLayout()
        et = QLabel("Planned Platform Capabilities")
        et.setObjectName("SectionTitle")
        eh.addWidget(et)
        eh.addStretch(1)
        eh.addWidget(StatusBadge("Architectural Extension Points", "planned"))
        el.addLayout(eh)

        grid = QGridLayout()
        grid.setSpacing(10)
        extensions = [
            ("AI Creative Director & Semantic Niche", "Autonomous story assembly, semantic tagging, and niche intelligence (Codex planned)."),
            ("Production Stack Integrations (No Blender)", "Extension points prepared for Faster-Whisper, HyperFrames, Remotion, GSAP, Three.js, OpenCV, MediaPipe, OpenVINO, ONNX Runtime, Skia & resvg."),
            ("Motion Graphics & Multilingual Captions", "Animated typography, lower thirds, audio mix/mastering, and speech captions (planned)."),
            ("Controlled RSI & Opt-In Publishing", "Revision/approval feedback hooks and opt-in Private-default YouTube upload (disabled by default)."),
        ]
        for idx, (name, desc) in enumerate(extensions):
            box = QFrame()
            box.setObjectName("SoftInsetCard")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(14, 12, 14, 12)
            bl.setSpacing(4)
            top = QHBoxLayout()
            nl = QLabel(name)
            nl.setFont(ui_font(10.5, weight=ui_font().Weight.DemiBold))
            top.addWidget(nl, 1)
            top.addWidget(StatusBadge("Planned", "planned"))
            bl.addLayout(top)
            dl = QLabel(desc)
            dl.setObjectName("CaptionText")
            dl.setWordWrap(True)
            bl.addWidget(dl)
            grid.addWidget(box, idx // 2, idx % 2)
        el.addLayout(grid)
        lay.addWidget(ext_card)
        lay.addStretch(1)

    def update_health(self, health: dict[str, Any] | None, worker_pid: int | None) -> None:
        if not health:
            return
        self._m_worker.set_value(f"PID {worker_pid or '-'}", f"v{health.get('worker_version')} · Schema v{health.get('schema_version')}")
        self._m_ram.set_value(format_bytes(health.get("available_ram_bytes")), "Physical free")
        self._m_disk.set_value(format_bytes(health.get("free_disk_bytes")), str(health.get("data_root", "")))
        counts = health.get("active_counts", {})
        self._m_slots.set_value(f"{counts.get('heavy', 0)}H / {counts.get('light', 0)}L", "Active slots")

        caps = health.get("capabilities", {})
        self._cap_details.setText(
            f"Hardware: Intel Core Ultra 5 125H · Integrated Intel Graphics · 16 GiB RAM · Windows 11\n"
            f"SQLite Integrity: {'OK' if health.get('integrity_ok') else 'CHECK NEEDED'} (Schema v{health.get('schema_version')})\n"
            f"Sandbox: Zero-capability LeafRay.LocalDecoder AppContainer + Job Object (1536 MiB render limit)\n"
            f"Pinned Codecs: {', '.join(health.get('pinned_codecs', []))} (FFmpeg ready={health.get('ffmpeg_available')})\n"
            f"Intel QSV Encode: {caps.get('qsv_hardware_encode')}  |  CPU Fallback: {caps.get('cpu_fallback_encode')}\n"
            f"Registered Tasks: {', '.join(health.get('registered_tasks', []))}"
        )
