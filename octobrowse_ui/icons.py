"""Small monochrome paths shared by native controls and the dashboard."""

from __future__ import annotations

from functools import lru_cache

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

_PATHS = {
    "plus": "M5 12h14M12 5v14",
    "private": "M2 12l3-8 7 3 7-3 3 8H2zm0 4a4 4 0 1 0 8 0 4 4 0 0 0-8 0m12 0a4 4 0 1 0 8 0 4 4 0 0 0-8 0m-4 0h4",
    "back": "M19 12H5m7-7-7 7 7 7",
    "forward": "M5 12h14m-7-7 7 7-7 7",
    "reload": "M20 4v6h-6M20 10a8 8 0 1 0 0 5",
    "home": "M2 11 12 3l10 8M5 9v12h5v-7h4v7h5V9",
    "find": "M3 10a7 7 0 1 0 14 0 7 7 0 1 0-14 0m12 5 6 6",
    "command": "M9 9V6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3z",
    "shield": "M12 2 4 5v6q0 7 8 11 8-4 8-11V5zM8.5 12l2.3 2.3 4.8-5",
    "star": "M12 2l3.2 6.5 7.1 1-5.2 5.1 1.3 7-6.4-3.4-6.4 3.4 1.3-7-5.2-5.1 7.1-1z",
    "settings": "M3 7h4m5 0h9M3 17h9m5 0h4M7 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 0 0-5 0"
                "M12 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 0 0-5 0",
    "dashboard": "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    "library": "M3 4v16M7 4v16M11 6v14M15 5l5 15M3 7h4m-4 9h4",
    "saved": "M5 3h10l4 4v14H5zM14 3v5h5M9 14l2 2 4-5",
    "workspaces": "M3 6q0-1 1-1h6l2 2h8q1 0 1 1v11H3zM3 10h18",
    "notes": "M5 3h14v13l-5 5H5zM9 8h6m-6 4h4m1 9v-5h5",
    "boards": "M3 4h8v9H3zM15 4h6v5h-6zM15 13h6v7h-6zM3 17h8v3H3z",
    "highlight": "M4 16 15 5l4 4L8 20H4zM13 7l4 4M3 21h18",
    "export": "M12 15V3M7 8l5-5 5 5M4 13v7h16v-7",
    "more": "M5 11a1 1 0 1 1 0 2 1 1 0 1 1 0-2m7 0a1 1 0 1 1 0 2 1 1 0 1 1 0-2m7 0a1 1 0 1 1 0 2 1 1 0 1 1 0-2",
    "locate": "M5 12a7 7 0 1 0 14 0 7 7 0 1 0-14 0M2 12h5m10 0h5M12 2v5m0 10v5M11 12h2",
    "tasks": "M20 11v9H4V4h11m-7 7 4 4L21 5",
    "history": "M3 5v5h5M3 10a9 9 0 1 1 1.5 7M12 7v5l3 2",
    "downloads": "M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",
    "reading": "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
    "bookmarks": "M6 3h12v18l-6-4-6 4z",
    "news": "M4 4h14v16H5q-2 0-2-2V4zM18 8h3v10q0 2-3 2M7 8h7M7 12h7M7 16h4",
    "audit": "M9 6H5v15h14V6h-4m-6-3h6v5H9zM8 14l3 3 5-6",
    "inspect": "M5 4h14v8M5 4v16h7m2-6a3 3 0 1 0 6 0 3 3 0 0 0-6 0m5 3 3 3M8 8h5",
    "code": "M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
    "rail": "M3 4h18v16H3zM9 4v16",
    "tabs": "M4 4h13v4M4 4v12h4M8 8h13v12H8z",
    "switch": "M5 7h14M5 12h8M5 17h6M15 16l3 3 4-5",
    "split": "M3 4h18v16H3zM12 4v16",
    "compare": "M4 4h6M4 9h4M4 14h6M4 19h5M14 4h6M14 9h6M14 14h4M14 19h6M12 2v20",
    "stack": "M3 4h18v16H3zM3 12h18",
    "swap": "M3 8h17l-4-4M21 16H4l4 4",
    "balance": "M12 3v18M3 12h6l-3-3m3 3-3 3m15-3h-6l3-3m-3 3 3 3",
    "link": "M10 7l3-3a5 5 0 0 1 7 7l-3 3m-3 3-3 3a5 5 0 0 1-7-7l3-3m1 6 8-8",
    "close": "M6 6l12 12M18 6 6 18",
    "globe": "M3 12a9 9 0 1 0 18 0 9 9 0 0 0-18 0m0 0h18M12 3a14 14 0 0 1 0 18 14 14 0 0 1 0-18",
    "arrow": "M5 19 19 5M7 5h12v12",
    "pin": "M9 3h9l-1 6 3 4H5l3-4zM12 13v8",
    "calendar": "M4 5h16v16H4zM4 10h16M8 3v4m8-4v4M8 14h2m4 0h2M8 17h2",
}


def svg(name: str, color: str = "currentColor") -> str:
    return (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden="true" '
        f'stroke="{color}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="{_PATHS[name]}"/></svg>'
    )


@lru_cache(maxsize=140)
def icon(name: str, color: str) -> QIcon:
    renderer = QSvgRenderer(svg(name, color).encode("ascii"))
    result = QIcon()
    for scale in (1, 2):
        image = QPixmap(20 * scale, 20 * scale)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        image.setDevicePixelRatio(scale)
        result.addPixmap(image)
    return result
