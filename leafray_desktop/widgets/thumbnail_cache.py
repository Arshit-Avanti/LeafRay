"""Bounded LRU in-memory QPixmap cache backed by worker AppContainer thumbnails."""

import base64
from collections import OrderedDict
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from ..bridge import WorkerBridge


class ThumbnailCache:
    """Caches decoded QPixmaps keyed by (project_id, asset_id, sha256) with bounded eviction."""

    def __init__(self, bridge: WorkerBridge, max_entries: int = 64):
        self.bridge = bridge
        self.max_entries = max_entries
        self._cache: OrderedDict[str, QPixmap] = OrderedDict()
        self._waiters: dict[str, list[Callable[[QPixmap | None], None]]] = {}

    @staticmethod
    def _key(project_id: str, asset_id: str, sha256: str) -> str:
        return f"{project_id}:{asset_id}:{sha256[:16]}"

    def get_cached(self, project_id: str, asset_id: str, sha256: str) -> QPixmap | None:
        k = self._key(project_id, asset_id, sha256)
        pix = self._cache.get(k)
        if pix is not None:
            self._cache.move_to_end(k)
        return pix

    def fetch(
        self,
        project_id: str,
        asset_id: str,
        sha256: str,
        on_ready: Callable[[QPixmap | None], None],
    ) -> None:
        k = self._key(project_id, asset_id, sha256)
        cached = self.get_cached(project_id, asset_id, sha256)
        if cached is not None:
            on_ready(cached)
            return
        if k in self._waiters:
            self._waiters[k].append(on_ready)
            return
        self._waiters[k] = [on_ready]

        def _notify_all(pix: QPixmap | None) -> None:
            cbs = self._waiters.pop(k, [])
            for cb in cbs:
                try:
                    cb(pix)
                except RuntimeError:
                    pass

        def _done(res: dict) -> None:
            b64 = res.get("data_b64")
            if not b64:
                _notify_all(None)
                return
            raw = base64.b64decode(b64)
            pix = QPixmap()
            if pix.loadFromData(raw, "JPEG"):
                pix = pix.scaled(320, 180, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                self._cache[k] = pix
                self._cache.move_to_end(k)
                while len(self._cache) > self.max_entries:
                    self._cache.popitem(last=False)
                _notify_all(pix)
            else:
                _notify_all(None)

        def _err(_code: str, _msg: str) -> None:
            _notify_all(None)

        self.bridge.call_async(
            "media_thumbnail",
            {"project_id": project_id, "asset_id": asset_id},
            _done,
            _err,
        )
