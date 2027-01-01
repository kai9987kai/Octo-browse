#!/usr/bin/env python3
"""
OctoBrowse: a PyQt6/QtWebEngine desktop browser prototype.

The app keeps the original browsing, sidebar, AI, speech, page-tool, bookmark,
history, weather, news, and extension-lab features while consolidating the
experimental alpha improvements into one maintained entry point.
"""

from __future__ import annotations

import ast
import hashlib
import ipaddress
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import html
from dataclasses import asdict, dataclass, field
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote_plus

from octobrowse.frecency import frecency, rank_entries
from octobrowse.filtering import (
    FilterRuleSet,
    domain_suffix_match as _domain_suffix_match,
    resource_type_name,
)
from octobrowse.ai_context import (
    build_qa_prompt,
    build_summary_prompt,
    clean_page_text as normalize_plain_text,
    split_page_text,
)
from octobrowse.extensions import (
    ExtensionManifestError,
    extension_review_text,
    inspect_extension_source,
)
from octobrowse.blockstats import BlockStats
from octobrowse.boards import ResearchBoards, web_key
from octobrowse.commands import load_pins
from octobrowse.evidence import capture_quote_anchor, check_quotes, same_source_url
from octobrowse.library_index import LibraryIndex
from octobrowse.local_summary import LocalSummary, summarize
from octobrowse.page_changes import source_quotes
from octobrowse.quote_anchor import QuoteAnchor
from octobrowse.reader import MAX_READER_HTML_ENCODED_BYTES as MAX_READER_HTML_ENCODED_BYTES
from octobrowse.reader import ReaderStyle, keywords, render_reader
from octobrowse import optional_deps
from octobrowse.research import (
    MAX_NOTE_QUOTE_CHARS,
    MAX_RESEARCH_NOTES,
    make_research_note,
    normalize_research_notes,
    research_note_to_markdown,
    workspace_research_to_markdown,
)
from octobrowse.readability import (
    READABLE_PAGE_SCRIPT,
    ReadablePage,
    normalize_readable_page,
)
from octobrowse.session import make_session_snapshot, normalize_session_snapshot
from octobrowse.saved_pages import SavedPage, SavedPages, prepare_copy, source_key
from octobrowse.snapshots import (
    SnapshotVerification,
    snapshot_filename,
    verify_snapshot_bundle,
    write_snapshot_manifest,
)
from octobrowse.urls import (
    can_dispatch_octo_command,
    is_internal_url as classify_internal_url,
    is_trusted_internal_url,
)
from octobrowse.version import __version__
from octobrowse.workspaces import make_workspace, normalize_workspaces, workspace_to_markdown
from octobrowse_ui import chrome
from octobrowse_ui.backups import BackupDialog
from octobrowse_ui.commands import CommandPalette
from octobrowse_ui.dashboard import Dashboard, render_dashboard
from octobrowse_ui.find import PageFindBar
from octobrowse_ui.highlights import research_url
from octobrowse_ui.icons import icon
from octobrowse_ui.library import LibrarySearchDialog
from octobrowse_ui.link_split import BrowserView, add_beside_action
from octobrowse_ui.pane_compare import PaneComparison
from octobrowse_ui.reader import ReaderBar, ReaderSession, session as reader_session
from octobrowse_ui.saved import STORAGE_ERRORS, ReviewPageDialog, SavedPagesDialog
from octobrowse_ui.split import BrowserTabs
from octobrowse_ui.tab_search import TabSearch
from octobrowse_ui.tabs import TabSwitcher
from octobrowse_ui.widgets import WorkspaceRail
from octobrowse_ui.workspaces import WorkspaceDialog

if TYPE_CHECKING:
    from octobrowse_ui.boards import BoardPanel

try:
    import keyring
    from keyring.errors import KeyringError
except ImportError:  # pragma: no cover - dependency fallback for source checkouts
    keyring = None
    KeyringError = Exception

# requests, cryptography, gtts, openai and speech_recognition are loaded on
# first use instead of at import. They cost over a second of cold start between
# them — openai alone is more than half of `import main` — and every one of
# them is only reached from a background worker or an explicit user action.
# See octobrowse/optional_deps.py; frozen builds need matching --hidden-import
# entries in packaging/build_common.ps1.

from PyQt6.QtCore import (
    QCoreApplication,
    QEvent,
    QSize,
    QStandardPaths,
    QStringListModel,
    QThread,
    QTimer,
    QUrl,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import QAction, QColor, QDesktopServices, QIcon
from PyQt6.QtWebEngineCore import (
    QWebEngineDownloadRequest,
    QWebEnginePermission,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineScript,
    QWebEngineSettings,
    QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor,
    qWebEngineChromiumSecurityPatchVersion,
    qWebEngineChromiumVersion,
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QCompleter,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTextEdit,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QCalendarWidget,
)


AD_BLOCK_LIST = {
    "2mdn.net",
    "ad.doubleclick.net",
    "adform.net",
    "adnxs.com",
    "adservice.google.com",
    "adzerk.net",
    "ads.facebook.com",
    "ads.linkedin.com",
    "ads.pubmatic.com",
    "ads.twitter.com",
    "ads.youtube.com",
    "adsrvr.org",
    "advertising.com",
    "amazon-adsystem.com",
    "criteo.com",
    "doubleclick.net",
    "googleadservices.com",
    "googlesyndication.com",
    "openx.net",
    "outbrain.com",
    "pubmatic.com",
    "rubiconproject.com",
    "scorecardresearch.com",
    "taboola.com",
    # Analytics and session-tracking endpoints commonly blocked by tracker lists.
    "adcolony.com",
    "adroll.com",
    "adsafeprotected.com",
    "agkn.com",
    "amplitude.com",
    "bidswitch.net",
    "bluekai.com",
    "casalemedia.com",
    "chartbeat.com",
    "clarity.ms",
    "crwdcntrl.net",
    "demdex.net",
    "exelator.com",
    "fullstory.com",
    "google-analytics.com",
    "googletagmanager.com",
    "googletagservices.com",
    "hotjar.com",
    "indexww.com",
    "krxd.net",
    "mathtag.com",
    "media.net",
    "mgid.com",
    "mixpanel.com",
    "moatads.com",
    "mouseflow.com",
    "quantserve.com",
    "revcontent.com",
    "rlcdn.com",
    "segment.io",
    "sharethrough.com",
    "smartadserver.com",
    "triplelift.com",
    "yieldmo.com",
}

SEARCH_ENGINES = {
    "google": "https://www.google.com/search?q={query}",
    "duckduckgo": "https://duckduckgo.com/?q={query}",
    "bing": "https://www.bing.com/search?q={query}",
    "brave": "https://search.brave.com/search?q={query}",
    "startpage": "https://www.startpage.com/sp/search?query={query}",
}
DEFAULT_SEARCH_ENGINE = "google"

EASYLIST_URL = "https://easylist.to/easylist/easylist.txt"

DEFAULT_HOMEPAGE = "https://www.google.com"
DEFAULT_OPENAI_MODEL = os.environ.get("OCTOBROWSE_OPENAI_MODEL", "gpt-5.6-luna")
OCTO_BROWSER_NAME = "Octo Browser"
OCTO_BROWSER_VERSION = __version__
LEGACY_OCTO_BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) OctoBrowser/3.1 Chrome/126.0.0.0 Safari/537.36"
)
MAX_HISTORY_ITEMS = 500

DOWNLOAD_PATH_ROLE = Qt.ItemDataRole.UserRole
DOWNLOAD_REQUEST_ROLE = Qt.ItemDataRole.UserRole + 1
DOWNLOAD_PRIVATE_ROLE = Qt.ItemDataRole.UserRole + 2
DOWNLOAD_SNAPSHOT_ROLE = Qt.ItemDataRole.UserRole + 3


def resource_path(relative_path: str) -> Path:
    """Resolve an asset in both source checkouts and PyInstaller bundles."""
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return bundle_root / relative_path


@dataclass
class BrowserSettings:
    homepage: str = DEFAULT_HOMEPAGE
    openai_api_key: str = field(default_factory=lambda: os.environ.get("OPENAI_API_KEY", ""))
    openai_model: str = DEFAULT_OPENAI_MODEL
    weather_location: str = "London"
    weather_api_key: str = field(default_factory=lambda: os.environ.get("OPENWEATHER_API_KEY", ""))
    news_api_key: str = field(default_factory=lambda: os.environ.get("NEWS_API_KEY", ""))
    theme: str = "default"
    custom_theme: str | None = None
    ad_block_enabled: bool = False
    # Empty means use Qt WebEngine's real, internally consistent Chromium UA.
    user_agent: str = ""
    search_engine: str = DEFAULT_SEARCH_ENGINE
    https_only: bool = False
    gpc_enabled: bool = True
    dnt_enabled: bool = False
    block_third_party_cookies: bool = False
    tab_hibernation_enabled: bool = True
    hibernation_minutes: int = 15
    python_automation_enabled: bool = False
    compact_rail: bool = False
    boards: ResearchBoards = field(default_factory=ResearchBoards)
    reader_style: ReaderStyle = field(default_factory=ReaderStyle)
    pinned_commands: tuple[str, ...] = ()
    board_highlights: bool = True


@dataclass
class BrowserCommand:
    label: str
    hint: str
    handler: Any


class CredentialStore:
    """Small OS-keyring adapter with a plaintext compatibility fallback."""

    SERVICE = "OctoBrowse"

    def get(self, name: str) -> str:
        if keyring is None:
            return ""
        try:
            return str(keyring.get_password(self.SERVICE, name) or "")
        except (KeyringError, RuntimeError):
            return ""

    def set(self, name: str, value: str) -> bool:
        if keyring is None:
            return False
        try:
            if self.get(name) == value:
                return True
            if value:
                keyring.set_password(self.SERVICE, name, value)
            else:
                try:
                    keyring.delete_password(self.SERVICE, name)
                except KeyringError:
                    pass
            return True
        except (KeyringError, RuntimeError):
            return False


_SETTINGS_REPLACE_LOCK = threading.Lock()


def _write_settings_json(path: Path, content: str) -> None:
    """Publish a complete file, even if a Windows reader briefly holds the previous one."""
    pending: Path | None = None
    try:
        # A failed or concurrent save must never share another writer's stage.
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=".settings.", suffix=".tmp", delete=False,
        ) as stream:
            pending = Path(stream.name)
            stream.write(content)
        # Retry only the rename. In particular, never repeat credential operations.
        delays = (0.01, 0.025, 0.05)
        with _SETTINGS_REPLACE_LOCK:
            for attempt in range(len(delays) + 1):
                try:
                    pending.replace(path)
                except PermissionError as error:
                    if getattr(error, "winerror", None) not in (5, 32, 33) or attempt == len(delays):
                        raise
                    time.sleep(delays[attempt])
                else:
                    pending = None
                    return
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


class SettingsStore:
    """JSON settings store with migration from the original cwd file."""

    def __init__(self) -> None:
        app_data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        if app_data:
            self.directory = Path(app_data)
        else:
            self.directory = Path.home() / ".octobrowse"
        self.path = self.directory / "settings.json"
        self.legacy_path = Path.cwd() / "octobrowse_settings.json"
        self.credentials = CredentialStore()

    def load(
        self,
    ) -> tuple[
        BrowserSettings,
        list[dict[str, Any]],
        list[str],
        list[dict[str, str]],
        list[str],
        dict[str, Any],
        list[str],
        dict[str, dict[str, bool]],
        dict[str, dict[str, bool]],
        list[dict[str, Any]],
        dict[str, dict[str, Any]],
        list[dict[str, Any]],
    ]:
        data: dict[str, Any] = {}
        source = self.path if self.path.exists() else self.legacy_path
        if source.exists():
            try:
                data = json.loads(source.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = {}
        if not isinstance(data, dict):
            data = {}

        try:
            hibernation_minutes = max(1, int(data.get("hibernation_minutes") or 15))
        except (TypeError, ValueError):
            hibernation_minutes = 15
        user_agent = str(data.get("user_agent") or "").strip()
        if user_agent == LEGACY_OCTO_BROWSER_USER_AGENT:
            # v3.1 advertised Chrome 126 even when Qt shipped a newer engine.
            # Migrate that generated value back to the compatible native UA.
            user_agent = ""

        openai_key = self._load_secret(
            data, "openai_api_key", "OPENAI_API_KEY", legacy_key="openai_key"
        )
        weather_key = self._load_secret(data, "weather_api_key", "OPENWEATHER_API_KEY")
        news_key = self._load_secret(data, "news_api_key", "NEWS_API_KEY")

        settings = BrowserSettings(
            homepage=str(data.get("homepage") or DEFAULT_HOMEPAGE),
            openai_api_key=openai_key,
            openai_model=str(data.get("openai_model") or DEFAULT_OPENAI_MODEL),
            weather_location=str(data.get("weather_location") or "London"),
            weather_api_key=weather_key,
            news_api_key=news_key,
            theme=str(data.get("theme") or "default"),
            custom_theme=data.get("custom_theme") or None,
            compact_rail=data.get("compact_rail") is True,
            reader_style=ReaderStyle.load(data.get("reader_style")),
            pinned_commands=load_pins(data.get("pinned_commands")),
            board_highlights=data.get("board_highlights", True) is True,
            ad_block_enabled=bool(data.get("ad_block_enabled", False)),
            user_agent=user_agent,
            search_engine=str(data.get("search_engine") or DEFAULT_SEARCH_ENGINE).lower(),
            https_only=bool(data.get("https_only", False)),
            gpc_enabled=bool(data.get("gpc_enabled", True)),
            dnt_enabled=bool(data.get("dnt_enabled", False)),
            block_third_party_cookies=bool(data.get("block_third_party_cookies", False)),
            tab_hibernation_enabled=bool(data.get("tab_hibernation_enabled", True)),
            hibernation_minutes=hibernation_minutes,
            python_automation_enabled=bool(data.get("python_automation_enabled", False)),
        )
        if settings.search_engine not in SEARCH_ENGINES:
            settings.search_engine = DEFAULT_SEARCH_ENGINE
        history = self._coerce_history(data.get("history", []))[-MAX_HISTORY_ITEMS:]
        bookmarks = self._unique_strings(data.get("bookmarks", []))
        notes = self._coerce_notes(data.get("notes", []))
        settings.boards = ResearchBoards.load(data.get("research_boards"), notes)
        todos = self._unique_strings(data.get("todos", []))
        session_snapshot = normalize_session_snapshot(
            data.get("session", data.get("session_tabs", []))
        )
        reading_list = self._unique_strings(data.get("reading_list", []))
        site_permissions = self._coerce_site_permissions(data.get("site_permissions", {}))
        site_content = self._coerce_site_permissions(data.get("site_content", {}))
        downloads_history = self._coerce_downloads(data.get("downloads_history", []))
        plugin_grants = self._coerce_plugin_grants(data.get("plugin_grants", {}))
        workspaces = normalize_workspaces(data.get("workspaces", []))
        return (
            settings,
            history,
            bookmarks,
            notes,
            todos,
            session_snapshot,
            reading_list,
            site_permissions,
            site_content,
            downloads_history,
            plugin_grants,
            workspaces,
        )

    def save(
        self,
        settings: BrowserSettings,
        bookmarks: list[str],
        notes: list[dict[str, Any]],
        todos: list[str],
        session_snapshot: dict[str, Any] | list[Any],
        reading_list: list[str],
        site_permissions: dict[str, dict[str, bool]],
        site_content: dict[str, dict[str, bool]],
        downloads_history: list[dict[str, Any]],
        plugin_grants: dict[str, dict[str, Any]],
        workspaces: list[dict[str, Any]],
    ) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        openai_fallback = "" if self.credentials.set("openai_api_key", settings.openai_api_key) else settings.openai_api_key
        weather_fallback = "" if self.credentials.set("weather_api_key", settings.weather_api_key) else settings.weather_api_key
        news_fallback = "" if self.credentials.set("news_api_key", settings.news_api_key) else settings.news_api_key
        normalized_notes = normalize_research_notes(notes)
        payload = {
            "homepage": settings.homepage,
            "openai_api_key": openai_fallback,
            "openai_model": settings.openai_model,
            "weather_location": settings.weather_location,
            "weather_api_key": weather_fallback,
            "news_api_key": news_fallback,
            "theme": settings.theme,
            "custom_theme": settings.custom_theme,
            "compact_rail": settings.compact_rail,
            "ad_block_enabled": settings.ad_block_enabled,
            "user_agent": settings.user_agent,
            "search_engine": settings.search_engine,
            "https_only": settings.https_only,
            "gpc_enabled": settings.gpc_enabled,
            "dnt_enabled": settings.dnt_enabled,
            "block_third_party_cookies": settings.block_third_party_cookies,
            "tab_hibernation_enabled": settings.tab_hibernation_enabled,
            "hibernation_minutes": settings.hibernation_minutes,
            "python_automation_enabled": settings.python_automation_enabled,
            "bookmarks": bookmarks,
            "notes": normalized_notes,
            "todos": todos,
            "session": normalize_session_snapshot(session_snapshot),
            "reading_list": reading_list,
            "site_permissions": site_permissions,
            "site_content": site_content,
            "downloads_history": downloads_history[-100:],
            "plugin_grants": plugin_grants,
            "workspaces": normalize_workspaces(workspaces),
        }
        boards = settings.boards.retain(normalized_notes)
        if boards != ResearchBoards():
            payload["research_boards"] = boards.to_dict()
        if not settings.board_highlights:
            payload["board_highlights"] = False
        if settings.reader_style != ReaderStyle():
            payload["reader_style"] = asdict(settings.reader_style)
        if pins := load_pins(settings.pinned_commands):
            payload["pinned_commands"] = list(pins)
        _write_settings_json(self.path, json.dumps(payload, indent=2, sort_keys=True))

    def _load_secret(
        self,
        data: dict[str, Any],
        key: str,
        environment_name: str,
        *,
        legacy_key: str | None = None,
    ) -> str:
        stored = self.credentials.get(key)
        if stored:
            return stored
        legacy = str(
            data.get(key)
            or (data.get(legacy_key) if legacy_key else "")
            or os.environ.get(environment_name, "")
        )
        if legacy:
            self.credentials.set(key, legacy)
        return legacy

    @staticmethod
    def _unique_strings(values: Any) -> list[str]:
        result: list[str] = []
        if not isinstance(values, list):
            return result
        for value in values:
            text = str(value).strip()
            if text and text not in result:
                result.append(text)
        return result

    @staticmethod
    def _coerce_history(values: Any) -> list[dict[str, Any]]:
        """Accept both the legacy list-of-URL format and rich history entries."""
        result: list[dict[str, Any]] = []
        seen: set[str] = set()
        if not isinstance(values, list):
            return result
        for item in values:
            if isinstance(item, dict):
                url = str(item.get("url", "")).strip()
                title = str(item.get("title", "")).strip()
                try:
                    visits = max(1, int(item.get("visits", 1)))
                except (TypeError, ValueError):
                    visits = 1
                try:
                    last_visit = float(item.get("last_visit", 0.0))
                except (TypeError, ValueError):
                    last_visit = 0.0
            else:
                url = str(item).strip()
                title = ""
                visits = 1
                last_visit = 0.0
            if url and url not in seen:
                seen.add(url)
                result.append({"url": url, "title": title, "visits": visits, "last_visit": last_visit})
        return result

    @staticmethod
    def _coerce_plugin_grants(values: Any) -> dict[str, dict[str, Any]]:
        """Normalize plugin grants to {name: {permissions: [...], sha256: ...}}.

        Accepts the legacy {name: [permissions]} form; legacy entries get an
        empty sha256 so they are re-confirmed on next run (they predate
        file-identity binding).
        """
        result: dict[str, dict[str, Any]] = {}
        if not isinstance(values, dict):
            return result
        for name, record in values.items():
            if isinstance(record, list):
                permissions, sha256 = record, ""
            elif isinstance(record, dict):
                permissions = record.get("permissions", [])
                sha256 = str(record.get("sha256", ""))
                if not isinstance(permissions, list):
                    permissions = []
            else:
                continue
            cleaned = [str(p) for p in permissions if str(p) in PLUGIN_PERMISSIONS]
            result[str(name)] = {"permissions": cleaned, "sha256": sha256}
        return result

    @staticmethod
    def _coerce_downloads(values: Any) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        if not isinstance(values, list):
            return result
        for item in values:
            if not isinstance(item, dict):
                continue
            file_path = str(item.get("file", "")).strip()
            if not file_path:
                continue
            try:
                finished = float(item.get("time", 0.0))
            except (TypeError, ValueError):
                finished = 0.0
            result.append(
                {
                    "file": file_path,
                    "url": str(item.get("url", "")),
                    "status": str(item.get("status", "complete")),
                    "time": finished,
                }
            )
        return result

    @staticmethod
    def _coerce_site_permissions(values: Any) -> dict[str, dict[str, bool]]:
        result: dict[str, dict[str, bool]] = {}
        if not isinstance(values, dict):
            return result
        for origin, features in values.items():
            if not isinstance(features, dict):
                continue
            cleaned = {str(name): bool(allowed) for name, allowed in features.items() if str(name).strip()}
            if cleaned:
                result[str(origin)] = cleaned
        return result

    @staticmethod
    def _coerce_notes(values: Any) -> list[dict[str, Any]]:
        return normalize_research_notes(values)


class _IsolatedCredentials(CredentialStore):
    """Discard test secrets without touching the OS credential vault."""

    def get(self, name: str) -> str:
        return ""

    def set(self, name: str, value: str) -> bool:
        # Success prevents SettingsStore's plaintext compatibility fallback.
        return True


class IsolatedSettingsStore(SettingsStore):
    """Temporary smoke-test state with no legacy, environment, or vault secrets."""

    isolated = True

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)
        self.path = self.directory / "settings.json"
        self.legacy_path = self.path
        self.credentials = _IsolatedCredentials()

    def _load_secret(
        self,
        data: dict[str, Any],
        key: str,
        environment_name: str,
        *,
        legacy_key: str | None = None,
    ) -> str:
        return ""


class HistoryDatabase:
    """SQLite-backed browsing history (Firefox places-style schema).

    Replaces the old rewrite-the-whole-JSON-per-navigation persistence with
    one upsert per visit.
    """

    def __init__(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "history.sqlite"
        self.conn = sqlite3.connect(str(self.path))
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS visits (
                url TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT '',
                visits INTEGER NOT NULL DEFAULT 1,
                last_visit REAL NOT NULL DEFAULT 0
            )
            """
        )
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_visits_last ON visits(last_visit)")
        self.conn.commit()

    def load(self, limit: int = MAX_HISTORY_ITEMS) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT url, title, visits, last_visit FROM visits ORDER BY last_visit DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {"url": url, "title": title, "visits": visits, "last_visit": last_visit}
            for url, title, visits, last_visit in reversed(rows)
        ]

    def record_visit(self, url: str, when: float) -> None:
        self.conn.execute(
            """
            INSERT INTO visits(url, last_visit) VALUES(?, ?)
            ON CONFLICT(url) DO UPDATE SET visits = visits + 1, last_visit = excluded.last_visit
            """,
            (url, when),
        )
        self.conn.commit()

    def set_title(self, url: str, title: str) -> None:
        self.conn.execute("UPDATE visits SET title = ? WHERE url = ?", (title, url))
        self.conn.commit()

    def remove(self, url: str) -> None:
        self.conn.execute("DELETE FROM visits WHERE url = ?", (url,))
        self.conn.commit()

    def clear(self) -> None:
        self.conn.execute("DELETE FROM visits")
        self.conn.commit()

    def import_entries(self, entries: list[dict[str, Any]]) -> None:
        self.conn.executemany(
            """
            INSERT INTO visits(url, title, visits, last_visit) VALUES(?, ?, ?, ?)
            ON CONFLICT(url) DO NOTHING
            """,
            [
                (
                    str(entry.get("url", "")),
                    str(entry.get("title", "")),
                    int(entry.get("visits", 1)),
                    float(entry.get("last_visit", 0.0)),
                )
                for entry in entries
                if entry.get("url")
            ],
        )
        self.conn.commit()

    def prune(self, keep: int = MAX_HISTORY_ITEMS) -> None:
        self.conn.execute(
            "DELETE FROM visits WHERE url NOT IN (SELECT url FROM visits ORDER BY last_visit DESC LIMIT ?)",
            (keep,),
        )
        self.conn.commit()

    def close(self) -> None:
        try:
            self.prune()
            self.conn.close()
        except sqlite3.Error:
            pass


# Schemes allowed in hrefs on generated internal (octobrowse.local) pages.
# Everything else - javascript:, data:, vbscript:, blob: - is neutralized so a
# crafted bookmark/history/title cannot run script in the internal origin.
SAFE_LINK_SCHEMES = {"http", "https", "file", "ftp", "mailto", "octo"}


def safe_link_href(url: str) -> str:
    """Return an attribute-safe href, blanking out dangerous URL schemes."""
    text = str(url).strip()
    scheme, sep, _ = text.partition(":")
    if sep and scheme.lower() not in SAFE_LINK_SCHEMES:
        return "#"
    return html.escape(text, quote=True)


def is_blocked_fetch_host(host: str) -> bool:
    """True when a host resolves to a private/loopback/link-local/reserved address.

    Used to keep plugin fetch() from reaching internal services or cloud
    metadata endpoints (basic SSRF guardrail; redirects are also disabled).
    """
    host = host.strip().strip("[]").lower()
    if not host or host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        return True
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError, OSError):
        return True  # Unresolvable -> fail closed.
    for info in infos:
        raw_ip = info[4][0].split("%", 1)[0]
        try:
            addr = ipaddress.ip_address(raw_ip)
        except ValueError:
            return True
        if (
            addr.is_private
            or addr.is_loopback
            or addr.is_link_local
            or addr.is_reserved
            or addr.is_multicast
            or addr.is_unspecified
        ):
            return True
    return False


class FilterParseWorker(QThread):
    parsed = pyqtSignal(object)

    def __init__(self, texts: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.texts = texts

    def run(self) -> None:
        rules = FilterRuleSet()
        for text in self.texts:
            try:
                rules.parse_text(text)
            except Exception:  # pragma: no cover - malformed list defensive guard
                continue
        self.parsed.emit(rules)


class ApiFetchWorker(QThread):
    data_ready = pyqtSignal(str, object)
    failed = pyqtSignal(str, str)

    def __init__(self, kind: str, url: str, parent: QWidget | None = None, as_json: bool = True) -> None:
        super().__init__(parent)
        self.kind = kind
        self.url = url
        self.as_json = as_json

    def run(self) -> None:
        requests = optional_deps.load("requests")
        if requests is None:
            self.failed.emit(self.kind, optional_deps.install_hint("requests"))
            return
        try:
            response = requests.get(self.url, timeout=6 if self.as_json else 30)
            response.raise_for_status()
            self.data_ready.emit(self.kind, response.json() if self.as_json else response.text)
        except Exception as exc:  # pragma: no cover - network dependent
            self.failed.emit(self.kind, str(exc))


class OpenAIWorker(QThread):
    result = pyqtSignal(str, str)
    failed = pyqtSignal(str, str)

    def __init__(
        self,
        task: str,
        api_key: str,
        model: str,
        instructions: str,
        input_text: str,
        max_output_tokens: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.task = task
        self.api_key = api_key
        self.model = model
        self.instructions = instructions
        self.input_text = input_text
        self.max_output_tokens = max_output_tokens

    def run(self) -> None:
        openai_module = optional_deps.load("openai")
        if openai_module is None:
            self.failed.emit(
                self.task, optional_deps.install_hint("openai") + " AI features need it."
            )
            return
        try:
            client = openai_module.OpenAI(api_key=self.api_key, timeout=30.0, max_retries=1)
            response = client.responses.create(
                model=self.model,
                instructions=self.instructions,
                input=self.input_text,
                max_output_tokens=self.max_output_tokens,
                store=False,
            )
            text = getattr(response, "output_text", "") or self._extract_output_text(response)
            if not text:
                raise RuntimeError("The model returned an empty response.")
            self.result.emit(self.task, text.strip())
        except Exception as exc:  # pragma: no cover - network dependent
            self.failed.emit(self.task, str(exc))

    @staticmethod
    def _extract_output_text(response: Any) -> str:
        chunks: list[str] = []
        for item in getattr(response, "output", []) or []:
            for part in getattr(item, "content", []) or []:
                text = getattr(part, "text", None)
                if text:
                    chunks.append(str(text))
        return "\n".join(chunks)


class SpeechWorker(QThread):
    """Generate cloud speech without blocking the Qt event loop."""

    ready = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.text = text

    def run(self) -> None:
        output_file = ""
        try:
            gtts_module = optional_deps.load("gtts")
            if gtts_module is None:
                raise RuntimeError(optional_deps.install_hint("gtts"))
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as temp_file:
                output_file = temp_file.name
            gtts_module.gTTS(self.text, lang="en", slow=False).save(output_file)
            if self.isInterruptionRequested():
                Path(output_file).unlink(missing_ok=True)
                return
            self.ready.emit(output_file)
        except Exception as exc:
            if output_file:
                Path(output_file).unlink(missing_ok=True)
            self.failed.emit(str(exc))


class SnapshotManifestWorker(QThread):
    """Hash a completed MHTML archive without blocking the browser UI."""

    completed = pyqtSignal(str, str)
    failed = pyqtSignal(str, str)

    def __init__(
        self,
        archive_path: str,
        metadata: dict[str, Any],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.archive_path = archive_path
        self.metadata = dict(metadata)

    def run(self) -> None:
        try:
            manifest_path = write_snapshot_manifest(
                self.archive_path,
                **self.metadata,
            )
            self.completed.emit(self.archive_path, str(manifest_path))
        except Exception as exc:
            self.failed.emit(self.archive_path, str(exc))


class SnapshotVerificationWorker(QThread):
    """Verify large snapshot archives away from the Qt event loop."""

    completed = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, selected_path: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.selected_path = selected_path

    def run(self) -> None:
        try:
            self.completed.emit(verify_snapshot_bundle(self.selected_path))
        except Exception as exc:
            self.failed.emit(str(exc))


class OctoRequestInterceptor(QWebEngineUrlRequestInterceptor):
    """Single request interceptor handling ad blocking, HTTPS-only upgrades, and GPC.

    Domain matching walks the host's label suffixes against a set, so each
    request costs O(host labels) instead of O(blocklist size).
    """

    def __init__(self, block_list: set[str]) -> None:
        super().__init__()
        self.block_list = {domain.lower() for domain in block_list}
        # interceptRequest runs on Chromium's IO thread while the UI thread
        # reads these tallies from Qt slots; BlockStats owns the locking.
        self.stats = BlockStats()
        self.ad_block_enabled = False
        self.https_only = False
        self.gpc_enabled = True
        self.dnt_enabled = False
        self.filter_rules: FilterRuleSet | None = None

    def interceptRequest(self, info: Any) -> None:
        url = info.requestUrl()
        host = url.host().lower()
        if self.ad_block_enabled:
            rules = self.filter_rules
            request_type = resource_type_name(info.resourceType())
            first_party_host = info.firstPartyUrl().host().lower()
            # The top-level URL owns telemetry; domain= filters use the frame
            # that initiated a request. Qt supplies an empty URL for browser-
            # initiated navigation and an opaque "null" origin for some frames.
            initiator = info.initiator() if hasattr(info, "initiator") else QUrl()
            document_host = first_party_host if initiator.isEmpty() else initiator.host().lower()
            excepted = (
                rules.allows_request(
                    url.toString(), host, request_type, first_party_host, document_host=document_host,
                )
                if rules is not None
                else False
            )
            if not excepted:
                match = self._matching_domain(host)
                if match:
                    self.stats.record(first_party_host, match)
                    info.block(True)
                    return
                if rules is not None and rules.should_block(
                    url.toString(), host, request_type, first_party_host, document_host=document_host,
                ):
                    self.stats.record(first_party_host, host or "pattern-rule")
                    info.block(True)
                    return
        if self.https_only and url.scheme() == "http" and self._upgradable_host(host):
            if info.resourceType() == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame:
                secure = QUrl(url)
                secure.setScheme("https")
                self.stats.record_https_upgrade()
                info.redirect(secure)
                return
        if self.gpc_enabled:
            info.setHttpHeader(b"Sec-GPC", b"1")
        if self.dnt_enabled:
            info.setHttpHeader(b"DNT", b"1")

    def reset_stats(self) -> None:
        self.stats.reset()

    @property
    def https_upgrades(self) -> int:
        return self.stats.https_upgrades

    def total_blocked(self) -> int:
        return self.stats.total()

    def blocked_for_site(self, host: str) -> int:
        return self.stats.for_site(host)

    def top_blocked_for_site(
        self, host: str, limit: int = 5
    ) -> list[tuple[str, int]]:
        return self.stats.top_for_site(host, limit)

    def top_blocked_domains(self, limit: int = 8) -> list[tuple[str, int]]:
        return self.stats.top_domains(limit)

    def _matching_domain(self, host: str) -> str | None:
        return _domain_suffix_match(host, self.block_list)

    @staticmethod
    def _upgradable_host(host: str) -> bool:
        if not host or host == "localhost" or host.endswith(".local"):
            return False
        # Skip bare IPv4/IPv6 hosts; certificates rarely match them.
        if host.replace(".", "").isdigit() or ":" in host:
            return False
        return "." in host


class PasswordManager:
    """Session-only encrypted password scratchpad."""

    def __init__(self) -> None:
        self.passwords: dict[str, str] = {}
        self._cipher: Any = None
        # The check-then-act in `cipher` is not atomic. Two callers could each
        # generate a key and the second assignment would discard the first,
        # leaving anything encrypted with the lost key permanently unreadable.
        self._cipher_lock = threading.Lock()

    @property
    def cipher(self) -> Any:
        """Create the session key on first use, not during browser startup."""
        cipher = self._cipher
        if cipher is not None:
            return cipher
        with self._cipher_lock:
            if self._cipher is None:
                fernet_module = optional_deps.load("cryptography.fernet")
                if fernet_module is not None:
                    self._cipher = fernet_module.Fernet(
                        fernet_module.Fernet.generate_key()
                    )
            return self._cipher

    def available(self) -> bool:
        """Whether the manager can actually encrypt.

        This gates the password dialog, so it must reflect a *constructed*
        cipher rather than a resolvable module spec: cryptography commonly
        resolves and then fails to import its `_rust` backend on Windows, which
        used to open a dialog that could never save anything.
        """
        return self.cipher is not None

    def encrypt(self, password: str) -> str:
        cipher = self.cipher
        if cipher is None:
            raise RuntimeError(optional_deps.install_hint("cryptography.fernet"))
        return cipher.encrypt(password.encode("utf-8")).decode("utf-8")

    def decrypt(self, encrypted_password: str) -> str:
        cipher = self.cipher
        if cipher is None:
            raise RuntimeError(optional_deps.install_hint("cryptography.fernet"))
        return cipher.decrypt(encrypted_password.encode("utf-8")).decode("utf-8")

    def save_password(self, url: str, password: str) -> None:
        self.passwords[url] = self.encrypt(password)

    def get_password(self, url: str) -> str | None:
        encrypted = self.passwords.get(url)
        if not encrypted:
            return None
        return self.decrypt(encrypted)


PLUGIN_PERMISSIONS = {
    "tabs": "Open, list, switch, and close tabs",
    "navigation": "Navigate and reload the current tab",
    "page": "Read the current page's URL, title, and text",
    "history": "Read browsing history",
    "bookmarks": "Read and add bookmarks",
    "notes": "Add notes and todo items",
    "ui": "Show status messages and dialogs",
    "clipboard": "Read and write the clipboard",
    "network": "Fetch public web resources over HTTP(S) (private/loopback hosts blocked)",
}

PLUGIN_FETCH_LIMIT = 2_000_000  # bytes of response text a plugin may receive


def make_safe_builtins(print_fn: Any) -> dict[str, Any]:
    """Reduce accidental misuse in trusted automation; this is not a sandbox."""
    return {
        "Exception": Exception,
        "PermissionError": PermissionError,
        "ValueError": ValueError,
        "False": False,
        "True": True,
        "None": None,
        "abs": abs,
        "all": all,
        "any": any,
        "bool": bool,
        "dict": dict,
        "enumerate": enumerate,
        "filter": filter,
        "float": float,
        "int": int,
        "isinstance": isinstance,
        "len": len,
        "list": list,
        "map": map,
        "max": max,
        "min": min,
        "print": print_fn,
        "range": range,
        "repr": repr,
        "reversed": reversed,
        "round": round,
        "set": set,
        "sorted": sorted,
        "str": str,
        "sum": sum,
        "tuple": tuple,
        "zip": zip,
    }


class OctoPluginAPI:
    """Convenience API for trusted Python automation with declared capabilities."""

    def __init__(self, browser_window: "OctoBrowse", plugin_name: str, granted: set[str]) -> None:
        self._browser = browser_window
        self.plugin_name = plugin_name
        self.granted = frozenset(granted)

    def _require(self, permission: str) -> None:
        if permission not in self.granted:
            raise PermissionError(
                f"Plugin '{self.plugin_name}' was not granted the '{permission}' permission."
            )

    # --- tabs ---
    def open_tab(self, url: str) -> None:
        self._require("tabs")
        self._browser.add_tab(self._browser.build_url(str(url)), "Plugin Tab", private=False)

    def list_tabs(self) -> list[dict[str, Any]]:
        self._require("tabs")
        tabs = []
        for index in range(self._browser.tabs.count()):
            widget = self._browser.tabs.widget(index)
            if isinstance(widget, QWebEngineView):
                tabs.append(
                    {
                        "index": index,
                        "title": self._browser.tabs.tabText(index),
                        "url": widget.url().toString(),
                    }
                )
        return tabs

    def switch_to_tab(self, index: int) -> None:
        self._require("tabs")
        if 0 <= int(index) < self._browser.tabs.count():
            self._browser.tabs.setCurrentIndex(int(index))

    def close_tab(self, index: int) -> None:
        self._require("tabs")
        if 0 <= int(index) < self._browser.tabs.count():
            self._browser.close_tab(int(index))

    # --- navigation ---
    def navigate(self, url: str) -> None:
        self._require("navigation")
        browser = self._browser.current_browser()
        if browser:
            browser.setProperty("generated_page", False)
            browser.setProperty("internal_page", "")
            browser.setUrl(self._browser.build_url(str(url)))

    def reload(self) -> None:
        self._require("navigation")
        self._browser.refresh_page()

    # --- page ---
    def page_url(self) -> str:
        self._require("page")
        browser = self._browser.current_browser()
        return browser.url().toString() if browser else ""

    def page_title(self) -> str:
        self._require("page")
        index = self._browser.tabs.currentIndex()
        return self._browser.tabs.tabText(index) if index >= 0 else ""

    def get_page_text(self, callback: Any) -> None:
        self._require("page")
        browser = self._browser.current_browser()
        if browser:
            browser.page().toPlainText(callback)

    # --- collections ---
    def history(self, limit: int = 50) -> list[dict[str, Any]]:
        self._require("history")
        return [dict(entry) for entry in self._browser.history[-max(1, int(limit)):]]

    def bookmarks(self) -> list[str]:
        self._require("bookmarks")
        return list(self._browser.bookmarks)

    def add_bookmark(self, url: str) -> None:
        self._require("bookmarks")
        url = str(url).strip()
        if url and url not in self._browser.bookmarks:
            self._browser.bookmarks.append(url)
            self._browser.bookmarks_sidebar.addItem(QListWidgetItem(url))
            self._browser.save_settings()

    def add_note(self, note: str) -> None:
        self._require("notes")
        note = str(note).strip()
        if not note:
            return
        browser = self._browser.current_browser()
        url = browser.url().toString() if browser else ""
        title = (
            browser.page().title()
            if browser
            else f"{self.plugin_name} plugin note"
        )
        self._browser.save_research_note(
            url=url,
            title=title,
            body=note,
            kind="plugin",
            source_private=bool(browser and browser.property("private")),
        )

    def add_todo(self, text: str) -> None:
        self._require("notes")
        text = str(text).strip()
        if not text:
            return
        self._browser.todos.append(text)
        self._browser.todo_sidebar.addItem(QListWidgetItem(text))
        self._browser.save_settings()

    # --- ui ---
    def set_status(self, message: str) -> None:
        self._require("ui")
        self._browser.set_status(f"[{self.plugin_name}] {message}")

    def show_message(self, title: str, text: str) -> None:
        self._require("ui")
        QMessageBox.information(self._browser, f"{self.plugin_name}: {title}", str(text)[:4000])

    # --- clipboard ---
    def clipboard_text(self) -> str:
        self._require("clipboard")
        return QApplication.clipboard().text()

    def set_clipboard_text(self, text: str) -> None:
        self._require("clipboard")
        QApplication.clipboard().setText(str(text))

    # --- network ---
    def fetch(self, url: str, timeout: float = 10.0) -> str:
        self._require("network")
        requests = optional_deps.load("requests")
        if requests is None:
            raise RuntimeError(
                optional_deps.install_hint("requests")
                + " Plugin networking needs it."
            )
        url = str(url)
        if not url.lower().startswith(("http://", "https://")):
            raise ValueError("Plugins may only fetch http(s) URLs.")
        host = QUrl(url).host()
        if is_blocked_fetch_host(host):
            raise ValueError(
                "Plugins cannot fetch private, loopback, or link-local addresses."
            )
        # Redirects are disabled so a public URL cannot bounce to an internal one.
        response = requests.get(url, timeout=min(float(timeout), 15.0), allow_redirects=False)
        response.raise_for_status()
        return response.text[:PLUGIN_FETCH_LIMIT]


class OctoWebPage(QWebEnginePage):
    def __init__(self, browser_window: "OctoBrowse", profile: QWebEngineProfile, private: bool, parent: QWidget) -> None:
        super().__init__(profile, parent)
        self.browser_window = browser_window
        self.private = private

    def createWindow(
        self, _window_type: QWebEnginePage.WebWindowType
    ) -> QWebEnginePage | None:
        # Let QWebEnginePage emit newWindowRequested so the window can enforce
        # user-gesture popup policy before allocating another tab.
        return None

    def acceptNavigationRequest(
        self,
        url: QUrl,
        navigation_type: QWebEnginePage.NavigationType,
        is_main_frame: bool,
    ) -> bool:
        if is_main_frame and url.scheme().lower() == "octo":
            parent_view = self.parent()
            internal_page = (
                str(parent_view.property("internal_page") or "")
                if isinstance(parent_view, QWebEngineView)
                else ""
            )
            if internal_page and parent_view.property("generated_page") and can_dispatch_octo_command(
                url.toString(), internal_page, self.url().toString()
            ):
                # Qt reports rejecting a command navigation as a failed page
                # load. Keep the generated document and dispatch outside the
                # navigation callback, where opening a modal is safe.
                parent_view.setProperty("internal_command", True)
                command = url.toString()

                def dispatch() -> None:
                    try:
                        if (
                            not self.browser_window.shutting_down
                            and self.browser_window.current_browser() is parent_view
                            and parent_view.property("generated_page")
                            and parent_view.property("internal_page") == internal_page
                            and is_trusted_internal_url(self.url().toString())
                        ):
                            self.browser_window.handle_octo_command(command)
                    except RuntimeError:
                        return  # the view closed before dispatch

                QTimer.singleShot(0, dispatch)
            else:
                self.browser_window.set_status("Blocked an untrusted page from invoking an Octo command")
            return False
        if is_main_frame and navigation_type not in {
            QWebEnginePage.NavigationType.NavigationTypeReload,
            QWebEnginePage.NavigationType.NavigationTypeOther,
        }:
            parent_view = self.parent()
            generated_load = bool(
                isinstance(parent_view, QWebEngineView)
                and parent_view.property("generated_navigation_pending")
            )
            if isinstance(parent_view, QWebEngineView) and not generated_load:
                parent_view.setProperty("generated_page", False)
                parent_view.setProperty("internal_page", "")
        return super().acceptNavigationRequest(url, navigation_type, is_main_frame)


class SettingsDialog(QDialog):
    def __init__(self, settings: BrowserSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setModal(True)

        layout = QFormLayout(self)
        self.homepage_edit = QLineEdit(settings.homepage)
        self.openai_key_edit = QLineEdit(settings.openai_api_key)
        self.openai_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.openai_model_edit = QLineEdit(settings.openai_model)
        self.user_agent_edit = QLineEdit(settings.user_agent)
        self.user_agent_edit.setPlaceholderText("Native Qt Chromium identity (recommended)")
        self.weather_location_edit = QLineEdit(settings.weather_location)
        self.weather_key_edit = QLineEdit(settings.weather_api_key)
        self.news_key_edit = QLineEdit(settings.news_api_key)
        self.weather_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.news_key_edit.setEchoMode(QLineEdit.EchoMode.Password)

        self.search_engine_combo = QComboBox()
        for engine in SEARCH_ENGINES:
            self.search_engine_combo.addItem(engine.title(), engine)
        current_index = self.search_engine_combo.findData(settings.search_engine)
        self.search_engine_combo.setCurrentIndex(max(0, current_index))

        self.https_only_check = QCheckBox("Upgrade http:// page loads to https://")
        self.https_only_check.setChecked(settings.https_only)
        self.gpc_check = QCheckBox("Send Global Privacy Control (Sec-GPC) and DNT headers")
        self.gpc_check.setChecked(settings.gpc_enabled)
        self.gpc_check.setText("Send Global Privacy Control (header and navigator signal)")
        self.dnt_check = QCheckBox("Send legacy Do Not Track (DNT) header")
        self.dnt_check.setChecked(settings.dnt_enabled)
        self.third_party_cookies_check = QCheckBox("Block third-party cookies and storage")
        self.third_party_cookies_check.setChecked(settings.block_third_party_cookies)
        self.hibernation_check = QCheckBox("Hibernate idle background tabs to save memory")
        self.hibernation_check.setChecked(settings.tab_hibernation_enabled)
        self.hibernation_minutes_spin = QSpinBox()
        self.hibernation_minutes_spin.setRange(1, 240)
        self.hibernation_minutes_spin.setValue(settings.hibernation_minutes)
        self.hibernation_minutes_spin.setSuffix(" min idle")
        self.python_automation_check = QCheckBox(
            "Enable trusted Python automation (full local account access)"
        )
        self.python_automation_check.setChecked(settings.python_automation_enabled)

        for key_edit in (self.openai_key_edit, self.weather_key_edit, self.news_key_edit):
            key_edit.setEchoMode(QLineEdit.EchoMode.Password)

        layout.addRow("Homepage URL:", self.homepage_edit)
        layout.addRow("Search Engine:", self.search_engine_combo)
        layout.addRow("Custom User-Agent:", self.user_agent_edit)
        layout.addRow("Privacy:", self.https_only_check)
        layout.addRow("", self.gpc_check)
        layout.addRow("", self.dnt_check)
        layout.addRow("", self.third_party_cookies_check)
        layout.addRow("Performance:", self.hibernation_check)
        layout.addRow("", self.hibernation_minutes_spin)
        layout.addRow("Developer Mode:", self.python_automation_check)
        layout.addRow("OpenAI API Key:", self.openai_key_edit)
        layout.addRow("OpenAI Model:", self.openai_model_edit)
        layout.addRow("Weather Location:", self.weather_location_edit)
        layout.addRow("OpenWeather API Key:", self.weather_key_edit)
        layout.addRow("NewsAPI Key:", self.news_key_edit)

        save_btn = QPushButton("Save")
        save_btn.clicked.connect(self.accept)
        layout.addRow(save_btn)

    def to_settings(self, current: BrowserSettings) -> BrowserSettings:
        homepage_text = self.homepage_edit.text().strip() or DEFAULT_HOMEPAGE
        homepage_url = QUrl.fromUserInput(homepage_text)
        if (
            not homepage_url.isValid()
            or homepage_url.scheme() not in {"http", "https", "file"}
            or (homepage_url.scheme() in {"http", "https"} and not homepage_url.host())
        ):
            homepage = DEFAULT_HOMEPAGE
        else:
            homepage = homepage_url.toString()
        return BrowserSettings(
            homepage=homepage,
            openai_api_key=self.openai_key_edit.text().strip(),
            openai_model=self.openai_model_edit.text().strip() or DEFAULT_OPENAI_MODEL,
            weather_location=self.weather_location_edit.text().strip() or "London",
            weather_api_key=self.weather_key_edit.text().strip(),
            news_api_key=self.news_key_edit.text().strip(),
            theme=current.theme,
            custom_theme=current.custom_theme,
            compact_rail=current.compact_rail,
            boards=current.boards,
            reader_style=current.reader_style,
            pinned_commands=current.pinned_commands,
            board_highlights=current.board_highlights,
            ad_block_enabled=current.ad_block_enabled,
            user_agent=self.user_agent_edit.text().strip(),
            search_engine=str(self.search_engine_combo.currentData() or DEFAULT_SEARCH_ENGINE),
            https_only=self.https_only_check.isChecked(),
            gpc_enabled=self.gpc_check.isChecked(),
            dnt_enabled=self.dnt_check.isChecked(),
            block_third_party_cookies=self.third_party_cookies_check.isChecked(),
            tab_hibernation_enabled=self.hibernation_check.isChecked(),
            hibernation_minutes=self.hibernation_minutes_spin.value(),
            python_automation_enabled=self.python_automation_check.isChecked(),
        )


class OctoBrowse(QMainWindow):
    def __init__(self, *, settings_store: SettingsStore | None = None) -> None:
        super().__init__()
        self.shutting_down = False
        self.setWindowTitle(f"{OCTO_BROWSER_NAME} {OCTO_BROWSER_VERSION}")
        icon_path = resource_path("assets/octobrowse.png")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setGeometry(100, 100, 1200, 800)

        self.store = settings_store if settings_store is not None else SettingsStore()
        (
            self.settings,
            legacy_history,
            self.bookmarks,
            self.notes,
            self.todos,
            self.session_snapshot,
            self.reading_list,
            self.site_permissions,
            self.site_content,
            self.downloads_history,
            self.plugin_grants,
            self.workspaces,
        ) = self.store.load()
        self.private_site_content: dict[str, dict[str, bool]] = {}
        self.openai_api_key = self.settings.openai_api_key
        self.plugins_dir = self.store.directory / "plugins"

        self.history_db = HistoryDatabase(self.store.directory)
        self.history = self.history_db.load()
        if not self.history and legacy_history:
            # One-time migration from the old JSON history blob.
            self.history_db.import_entries(legacy_history)
            self.history = self.history_db.load()
        self._history_index: dict[str, dict[str, Any]] = {entry["url"]: entry for entry in self.history}
        # Widget-side mirror of _history_index. Without it every navigation and
        # every title change scanned up to MAX_HISTORY_ITEMS rows, one PyQt
        # round-trip each, to find the row it already knew the key for.
        self._history_items: dict[str, QListWidgetItem] = {}
        try:
            self.library_index = LibraryIndex(self.store.directory / "library.sqlite")
        except sqlite3.Error:
            # A damaged or unavailable derived cache must not block startup.
            # Leave the file untouched and build a session-only index instead.
            self.library_index = LibraryIndex()
        self.saved_pages = SavedPages(self.store.directory / "saved-pages.sqlite")
        self._library_routes: dict[str, dict[str, Any]] = {}

        self.dark_mode = self.settings.theme == "dark"
        self.ad_block_enabled = self.settings.ad_block_enabled
        self.incognito_mode = False
        self.password_manager = PasswordManager()
        # Built on first use in voice_command; constructing it here would drag
        # speech_recognition (and PyAudio) into every cold start.
        self.voice_recognizer: Any = None
        self.vpn_enabled = False
        self.default_user_agent = ""

        self.network_workers: list[ApiFetchWorker] = []
        self.ai_workers: list[OpenAIWorker] = []
        self.speech_workers: list[SpeechWorker] = []
        self.snapshot_workers: list[QThread] = []
        self.archive_workers: list[QThread] = []
        self.pending_snapshot_saves: dict[str, dict[str, Any]] = {}
        self.snapshot_targets_in_progress: set[str] = set()
        self.ai_task_metadata: dict[str, dict[str, Any]] = {}
        self.downloads: list[dict[str, str | QWebEngineDownloadRequest]] = []
        self.closed_tabs: list[dict[str, Any]] = []
        self.ephemeral_paths: set[Path] = set()
        self.private_profile: QWebEngineProfile | None = None
        self.private_request_interceptor: OctoRequestInterceptor | None = None
        # Qt's default profile is off-the-record. A named profile is required
        # for standard tabs to retain cookies, local storage, cache, and
        # persistent permission decisions across restarts.
        webengine_root = self.store.directory / "webengine"
        webengine_root.mkdir(parents=True, exist_ok=True)
        self.profile = QWebEngineProfile("OctoBrowse", self)
        self.profile.setPersistentStoragePath(str(webengine_root / "storage"))
        self.profile.setCachePath(str(webengine_root / "cache"))
        if self.profile.isOffTheRecord():
            raise RuntimeError("The standard browser profile must be persistent.")
        self.native_user_agent = self.profile.httpUserAgent()
        self.apply_browser_identity(self.profile)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies)
        self.apply_cookie_policy(self.profile)
        self.profile.downloadRequested.connect(
            lambda download: self.handle_download_requested(download, private=False)
        )
        self.request_interceptor = OctoRequestInterceptor(AD_BLOCK_LIST)
        self.request_interceptor.ad_block_enabled = self.ad_block_enabled
        self.request_interceptor.https_only = self.settings.https_only
        self.request_interceptor.gpc_enabled = self.settings.gpc_enabled
        self.request_interceptor.dnt_enabled = self.settings.dnt_enabled
        self.profile.setUrlRequestInterceptor(self.request_interceptor)
        self.install_privacy_script(self.profile)

        self.filter_workers: list[FilterParseWorker] = []
        self.filter_list_dir = self.store.directory / "filterlists"
        QTimer.singleShot(0, self.reload_filter_lists)
        QTimer.singleShot(5_000, self.refresh_stale_filter_lists)

        # Coalesces address-bar completer rebuilds; see
        # refresh_address_suggestions. Created before create_toolbar so the
        # first rebuild there is not queued behind an uninitialised timer.
        self._suggestions_timer = QTimer(self)
        self._suggestions_timer.setSingleShot(True)
        self._suggestions_timer.setInterval(300)
        self._suggestions_timer.timeout.connect(self._rebuild_address_suggestions)

        self.hibernation_timer = QTimer(self)
        self.hibernation_timer.timeout.connect(self.hibernate_idle_tabs)
        self.hibernation_timer.start(60_000)

        # An atomic session snapshot every 30 seconds survives crashes and
        # forced shutdowns instead of relying only on closeEvent.
        self.session_autosave_timer = QTimer(self)
        self.session_autosave_timer.timeout.connect(self.save_settings)
        self.session_autosave_timer.start(30_000)

        self.tabs = BrowserTabs()
        self.tabs.setTabsClosable(True)
        self.tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.setIconSize(QSize(16, 16))
        self.switch_tabs_button = QToolButton()
        self.switch_tabs_button.setObjectName("SwitchTabs")
        self.switch_tabs_button.setAccessibleName("Search and switch tabs")
        self.switch_tabs_button.setToolTip("Switch tabs (Ctrl+Shift+A)")
        self.switch_tabs_button.clicked.connect(self.open_tab_switcher)
        self.tabs.setCornerWidget(self.switch_tabs_button)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.companionChanged.connect(self._companion_changed)
        self.tabs.compareRequested.connect(self.compare_panes)
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.tabs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self.show_context_menu)
        self._active_browser: QWebEngineView | None = None
        self._visible_companion: QWebEngineView | None = None
        self._tab_generation = 0
        self._view_sequence = 0
        self._dashboard_digest = ""

        self.notes_sidebar = QListWidget()
        self.notes_sidebar.setToolTip("Saved research notes")
        self.notes_sidebar.itemDoubleClicked.connect(
            lambda item: self.open_research_note(str(item.data(Qt.ItemDataRole.UserRole) or ""))
        )
        self.notes_sidebar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.notes_sidebar.customContextMenuRequested.connect(self.show_notes_context_menu)
        self.notes_sidebar.hide()

        self.calendar_sidebar = QCalendarWidget()
        self.calendar_sidebar.hide()

        self.todo_sidebar = QListWidget()
        self.todo_sidebar.hide()
        self.todo_sidebar.itemDoubleClicked.connect(self.remove_todo_item)

        self.history_sidebar = QListWidget()
        self.history_sidebar.hide()
        self.history_sidebar.itemDoubleClicked.connect(self.load_history_url)

        self.news_sidebar = QListWidget()
        self.news_sidebar.hide()
        self.news_sidebar.itemDoubleClicked.connect(self.load_news_url)

        self.downloads_sidebar = QListWidget()
        self.downloads_sidebar.hide()
        self.downloads_sidebar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.downloads_sidebar.customContextMenuRequested.connect(self.show_downloads_context_menu)

        self.reading_sidebar = QListWidget()
        self.reading_sidebar.hide()
        self.reading_sidebar.itemDoubleClicked.connect(self.load_reading_item)
        self.reading_sidebar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.reading_sidebar.customContextMenuRequested.connect(self.show_reading_context_menu)

        self.bookmarks_sidebar = QListWidget()
        self.bookmarks_sidebar.hide()
        self.bookmarks_sidebar.itemDoubleClicked.connect(self.load_bookmark)
        self.bookmarks_sidebar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.bookmarks_sidebar.customContextMenuRequested.connect(self.show_bookmarks_context_menu)

        self.history_sidebar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.history_sidebar.customContextMenuRequested.connect(self.show_history_context_menu)

        self.extension_tab = QTextEdit()
        self.extension_tab.setPlaceholderText("Enter trusted OctoBrowse extension code here...")
        self.extension_tab.hide()

        self.side_panels = [
            self.notes_sidebar,
            self.calendar_sidebar,
            self.todo_sidebar,
            self.history_sidebar,
            self.news_sidebar,
            self.downloads_sidebar,
            self.reading_sidebar,
            self.bookmarks_sidebar,
            self.extension_tab,
        ]

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        for widget in (self.tabs, *self.side_panels):
            self.splitter.addWidget(widget)
        self.setCentralWidget(self.splitter)
        self.splitter.setSizes([980, 260])

        self.create_toolbar()
        self.populate_sidebars()
        self.restore_startup_tabs()

        QTimer.singleShot(0, self.prune_nonpersistent_permission_records)
        QTimer.singleShot(0, self.update_weather)
        QTimer.singleShot(0, self.update_news)

    def create_toolbar(self) -> None:
        self.toolbar = QToolBar("Navigation")
        self.toolbar.setMovable(False)
        self.toolbar.setObjectName("BrowserToolbar")
        self.toolbar.setIconSize(QSize(18, 18))
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.addToolBar(self.toolbar)
        self._icon_actions: dict[QAction, str] = {}
        self._add_action("Back", "Back (Alt+Left)", self.navigate_back, "Alt+Left", "back")
        self._add_action("Forward", "Forward (Alt+Right)", self.navigate_forward, "Alt+Right", "forward")
        self.reload_action = self._add_action("Reload", "Reload (F5)", self.refresh_page, "F5", "reload")
        self._add_action("Home", "Open homepage", self.go_home, icon_name="home")

        self.security_badge = QPushButton("Octo")
        self.security_badge.setObjectName("SecurityBadge")
        self.security_badge.setToolTip("Open site trust and privacy details")
        self.security_badge.clicked.connect(self.show_site_info)
        self.toolbar.addWidget(self.security_badge)

        self.url_bar = QLineEdit()
        self.url_bar.setObjectName("AddressBar")
        self.url_bar.setPlaceholderText("Enter URL or search term... (Ctrl+L)")
        self.url_bar.returnPressed.connect(self.navigate_to_url)
        self.url_bar.setMinimumWidth(150)
        self.url_bar.setAccessibleName("Address or search")
        self.url_bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.url_suggestions_model = QStringListModel(self.address_suggestions(), self)
        self.url_completer = QCompleter(self.url_suggestions_model, self)
        self.url_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.url_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.url_completer.activated[str].connect(self.apply_address_suggestion)
        self.url_bar.setCompleter(self.url_completer)
        self.toolbar.addWidget(self.url_bar)

        self._add_action("Bookmark", "Add bookmark (Ctrl+D)", self.add_bookmark, "Ctrl+D", "star")
        self.shield_action = self._add_action("Shield", "Toggle ad blocking", self.toggle_ad_block, icon_name="shield")
        self.shield_action.setCheckable(True)
        self._add_action("Find", "Find in page (Ctrl+F)", self.toggle_find_bar, "Ctrl+F", "find")
        self.split_action = self._add_action(
            "Split view", "Pair two tabs or end split (Ctrl+Shift+E)", self.toggle_split_view, icon_name="split",
        )
        self.split_action.setCheckable(True)
        self._add_action("Commands", "Command palette (Ctrl+K)", self.open_command_palette, "Ctrl+K", "command")
        self.toolbar.addSeparator()
        self._add_action("New tab", "New tab (Ctrl+T)", lambda: self.add_tab(QUrl(self.settings.homepage), "New Tab"), "Ctrl+T", "plus")
        self._add_action("Private", "New private tab (Ctrl+Shift+N)", self.open_private_tab, "Ctrl+Shift+N", "private")
        self._add_action("Settings", "Settings", self.open_settings, icon_name="settings")

        self.addToolBarBreak()
        self.find_toolbar = PageFindBar(self)
        self.addToolBar(self.find_toolbar)
        self.find_bar = self.find_toolbar.field
        self.find_count_label = self.find_toolbar.count
        self.find_previous_action = self.find_toolbar.previous
        self.find_next_action = self.find_toolbar.next_match
        self.find_navigation_actions = [self.find_previous_action, self.find_next_action]

        self.addToolBarBreak()
        self.reader_bar = ReaderBar(self)
        self.addToolBar(self.reader_bar)

        theme_menu = QMenu("Themes", self)
        self._add_menu_action(theme_menu, "Default", "Use the default theme", lambda: self.set_theme("default"))
        self._add_menu_action(theme_menu, "Dark", "Use the dark theme", lambda: self.set_theme("dark"))
        self._add_menu_action(theme_menu, "Blue", "Use the blue theme", lambda: self.set_theme("blue"))
        self._add_menu_action(theme_menu, "Custom", "Pick a custom window colour", lambda: self.set_theme("custom"))

        panels_menu = QMenu("Panels", self)
        self._add_menu_action(
            panels_menu,
            "Research Notes",
            "Show saved research notes",
            lambda: self.toggle_panel(self.notes_sidebar),
        )
        self._add_menu_action(panels_menu, "Calendar", "Show calendar", lambda: self.toggle_panel(self.calendar_sidebar))
        self._add_menu_action(panels_menu, "Todo", "Show todo list", lambda: self.toggle_panel(self.todo_sidebar))
        self._add_menu_action(panels_menu, "History", "Show history", lambda: self.toggle_panel(self.history_sidebar), "Ctrl+H")
        self._add_menu_action(panels_menu, "News", "Show news", lambda: self.toggle_panel(self.news_sidebar))
        self._add_menu_action(panels_menu, "Downloads", "Show downloads", lambda: self.toggle_panel(self.downloads_sidebar), "Ctrl+J")
        self._add_menu_action(panels_menu, "Reading List", "Show reading list", lambda: self.toggle_panel(self.reading_sidebar))
        self._add_menu_action(panels_menu, "Bookmarks", "Show bookmarks", self.toggle_bookmarks)
        self._add_menu_action(panels_menu, "Extensions", "Show extension lab", self.toggle_extensions)

        tools_menu = QMenu("Tools", self)
        self._add_menu_action(tools_menu, "Privacy Report", "Show ad-block and privacy state", self.show_privacy_report)
        self._add_menu_action(
            tools_menu,
            "Inspect MV3 Extension...",
            "Review a Manifest V3 package without installing or running it",
            self.open_extension_inspector,
        )
        self._add_menu_action(tools_menu, "Site Permissions", "Review saved per-site permissions", self.open_site_permissions)
        self._add_menu_action(tools_menu, "Site Controls", "Per-site JavaScript and image toggles", self.open_site_controls)
        self._add_menu_action(tools_menu, "Update EasyList", "Download and apply the EasyList filter list", self.update_easylist)
        self._add_menu_action(tools_menu, "Load Filter List...", "Import an Adblock-format filter list file", self.load_filter_list_file)
        self._add_menu_action(tools_menu, "Hibernate Background Tabs", "Free memory used by background tabs", self.hibernate_background_tabs_now)
        self._add_menu_action(tools_menu, "Mute/Unmute Tab", "Toggle audio for the current tab", self.toggle_mute_current_tab, "Ctrl+M")
        self._add_menu_action(tools_menu, "Feature Audit", "Show implemented feature checklist", self.open_feature_audit)
        self._add_menu_action(tools_menu, "Library Search", "Search all browser collections", self.open_library_search, "Ctrl+Shift+F")
        self._add_menu_action(tools_menu, "Research Workspaces", "Save and restore named tab sets", self.open_workspace_manager)
        self._add_menu_action(tools_menu, "Save Tabs as Workspace", "Capture ordinary tabs as a named workspace", self.save_current_workspace)
        self._add_menu_action(tools_menu, "Page Insights", "Show word count and keywords", self.show_page_insights)
        self._add_menu_action(tools_menu, "Upscale Page", "Open a 2x screenshot preview", self.upscale_page)
        self._add_menu_action(tools_menu, "Read Aloud", "Read page text aloud", self.read_aloud)
        self._add_menu_action(tools_menu, "Save Screenshot", "Save current viewport as PNG", self.save_screenshot)
        self._add_menu_action(
            tools_menu,
            "Save Verified Offline Snapshot",
            "Save a complete MHTML page with SHA-256 provenance",
            self.save_offline_snapshot,
        )
        self._add_menu_action(
            tools_menu,
            "Verify Offline Snapshot",
            "Check a saved MHTML page against its provenance sidecar",
            self.verify_offline_snapshot,
        )
        self._add_menu_action(tools_menu, "Save as PDF", "Print the current page to a PDF file", self.save_page_as_pdf, "Ctrl+Shift+P")
        self._add_menu_action(tools_menu, "Duplicate Tab", "Open current page again", self.duplicate_current_tab)
        self._add_menu_action(tools_menu, "Copy URL", "Copy current URL to clipboard", self.copy_current_url)
        self._add_menu_action(tools_menu, "Copy Markdown Link", "Copy current page as a Markdown link", self.copy_markdown_link)
        self._add_menu_action(tools_menu, "Site Info", "Show current site details", self.show_site_info)
        self._add_menu_action(tools_menu, "Tab Overview", "Open a page listing current tabs", self.open_tab_overview)
        self._add_menu_action(tools_menu, "Browser Identity", "Show what sites should see", self.open_browser_identity_page)
        self._add_menu_action(tools_menu, "Test Browser Identity Online", "Open a browser detection site", self.open_browser_identity_test)
        self._add_menu_action(tools_menu, "Voice Command", "Control browser with speech", self.voice_command)
        self._add_menu_action(tools_menu, "Change User Agent", "Set a custom user agent", self.change_user_agent)
        self._add_menu_action(tools_menu, "Session Passwords", "Open session password scratchpad", self.manage_passwords)
        self._add_menu_action(tools_menu, "Plugin Manager", "Manage trusted Python automation", self.open_plugin_manager)
        self._add_menu_action(tools_menu, "Run Extension", "Run trusted Python automation with reduced builtins", self.run_extension)
        self._add_menu_action(tools_menu, "Run Trusted Extension", "Run extension with full Python access", self.run_trusted_extension)
        self.setup_menus()
        for menu in (tools_menu, panels_menu, theme_menu):
            self.menuBar().addMenu(menu)
        self.setup_workspace_rail()
        self.setup_status_bar()
        # Apply the saved theme once, after all of its actions and icons exist.
        self.set_theme(self.settings.theme, persist=False)

    def _add_action(
        self, text: str, tooltip: str, handler: Any, shortcut: str | None = None, icon_name: str = "",
    ) -> QAction:
        action = QAction(text, self)
        action.setToolTip(tooltip)
        self._icon_actions[action] = icon_name
        if shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(handler)
        self.toolbar.addAction(action)
        return action

    def _add_menu_action(
        self,
        menu: QMenu,
        text: str,
        tooltip: str,
        handler: Any,
        shortcut: str | None = None,
    ) -> QAction:
        action = QAction(text, self)
        action.setToolTip(tooltip)
        if shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(handler)
        menu.addAction(action)
        self.addAction(action)
        return action

    def setup_workspace_rail(self) -> None:
        self.workspace_rail = WorkspaceRail("Workspace")
        self.workspace_rail.setObjectName("WorkspaceRail")
        self.workspace_rail.setMovable(False)
        self.workspace_rail.setOrientation(Qt.Orientation.Vertical)
        self.workspace_rail.setIconSize(QSize(18, 18))
        self.workspace_rail.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(Qt.ToolBarArea.LeftToolBarArea, self.workspace_rail)

        self._rail_actions: dict[str, QAction] = {}
        self._add_rail_action("Dashboard", "Open dashboard", self.open_dashboard, "dashboard")
        self._add_rail_action("Library", "Search tabs and collections (Ctrl+Shift+F)", self.open_library_search, "library")
        self._add_rail_action("Saved Pages", "Read and compare saved text (Ctrl+Shift+Y)", self.open_saved_pages, "saved")
        self._add_rail_action("Workspaces", "Open research workspaces", self.open_workspace_manager, "workspaces")
        self.workspace_rail.addSeparator()
        self._panel_actions: dict[QWidget, QAction] = {}
        self._add_rail_action("Boards", "Show boards", self.toggle_boards, "boards").setCheckable(True)
        for title, name, panel in (
            ("Notes", "notes", self.notes_sidebar),
            ("Tasks", "tasks", self.todo_sidebar),
            ("History", "history", self.history_sidebar),
            ("Downloads", "downloads", self.downloads_sidebar),
            ("Reading list", "reading", self.reading_sidebar),
            ("Bookmarks", "bookmarks", self.bookmarks_sidebar),
            ("Calendar", "calendar", self.calendar_sidebar),
            ("News", "news", self.news_sidebar),
            ("Extensions", "code", self.extension_tab),
        ):
            action = self._add_rail_action(
                title, f"Show {title.lower()}", lambda _checked=False, target=panel: self.toggle_panel(target), name,
            )
            action.setCheckable(True)
            self._panel_actions[panel] = action
        self.workspace_rail.addSeparator()
        self._add_rail_action("MV3 Audit", "Inspect an extension package", self.open_extension_inspector, "inspect")
        self._add_rail_action("Feature Audit", "Review implemented features", self.open_feature_audit, "audit")
        self._add_rail_action("Compact rail", "Toggle compact rail (Ctrl+Shift+B)", self.toggle_compact_rail, "rail")
        for name in ("dashboard", "audit"):
            self._rail_actions[name].setCheckable(True)
        self._sync_rail_width()

    def _add_rail_action(self, text: str, tooltip: str, handler: Any, icon_name: str) -> QAction:
        action = QAction(text, self)
        action.setToolTip(tooltip)
        action.setStatusTip(tooltip)
        self._icon_actions[action] = icon_name
        self._rail_actions[icon_name] = action
        action.triggered.connect(handler)
        self.workspace_rail.addAction(action)
        return action

    def _sync_rail_width(self) -> None:
        compact = self.settings.compact_rail
        self.workspace_rail.setProperty("compact", compact)
        self.workspace_rail.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonIconOnly if compact else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self._rail_actions["rail"].setText("Expand rail" if compact else "Compact rail")

    def toggle_compact_rail(self) -> None:
        self.settings.compact_rail = not self.settings.compact_rail
        self._sync_rail_width()
        self.apply_browser_chrome_style()
        self.save_settings()

    def _sync_rail_selection(self) -> None:
        browser = self.current_browser()
        current = browser.property("internal_page") if browser else ""
        self._rail_actions["dashboard"].setChecked(current == "dashboard")
        self._rail_actions["audit"].setChecked(current == "features")
        for panel, action in self._panel_actions.items():
            action.setChecked(not panel.isHidden())

    def setup_menus(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("File")
        self._add_menu_action(file_menu, "New Tab", "Open a new tab", lambda: self.add_tab(QUrl(self.settings.homepage), "New Tab"))
        self._add_menu_action(file_menu, "Private Tab", "Open a private tab", self.open_private_tab)
        self._add_menu_action(file_menu, "Close Tab", "Close the active tab", lambda: self.close_tab(self.tabs.currentIndex()), "Ctrl+W")
        self._add_menu_action(file_menu, "Dashboard", "Open the OctoBrowse dashboard", self.open_dashboard)
        self._add_menu_action(file_menu, "Restore Saved Tabs", "Open tabs from the last saved session", self.restore_saved_tabs)
        self._add_menu_action(file_menu, "Reopen Closed Tab", "Restore the most recently closed tab", self.reopen_closed_tab, "Ctrl+Shift+T")
        self._add_menu_action(file_menu, "Save Page HTML...", "Save the current page HTML without resources", self.save_page)
        self._add_menu_action(file_menu, "Save Page Text…", "Review and save a searchable offline copy", self.save_page_text, "Ctrl+Alt+S")
        self._add_menu_action(
            file_menu,
            "Save Verified Offline Snapshot...",
            "Save the complete current page as MHTML with provenance",
            self.save_offline_snapshot,
            "Ctrl+Shift+S",
        )
        self._add_menu_action(
            file_menu,
            "Verify Offline Snapshot...",
            "Verify an MHTML archive and its SHA-256 provenance sidecar",
            self.verify_offline_snapshot,
        )
        self._add_menu_action(file_menu, "Save as PDF...", "Print the current page to PDF", self.save_page_as_pdf)
        self._add_menu_action(file_menu, "View Source", "View page source", self.view_page_source)

        view_menu = menu_bar.addMenu("View")
        self._add_menu_action(view_menu, "Focus Address Bar", "Select the current address", self.focus_address, "Ctrl+L")
        self._add_menu_action(view_menu, "Toggle Compact Rail", "Show or hide workspace labels", self.toggle_compact_rail, "Ctrl+Shift+B")
        self._add_menu_action(view_menu, "Command Palette", "Search commands", self.open_command_palette)
        self._add_menu_action(view_menu, "Keyboard Shortcuts", "Browse and copy the current shortcut list", self.open_shortcuts, "F1")
        self._add_menu_action(view_menu, "Switch Tabs", "Search, pin, mute or reopen a tab", self.open_tab_switcher, "Ctrl+Shift+A")
        self._add_menu_action(view_menu, "Tab Organizer…", "Preview and undo tab order by site, title, recent use or board", self.open_tab_organizer)
        self._add_menu_action(view_menu, "Toggle Split View", "Pair two tabs or end the current split", self.toggle_split_view, "Ctrl+Shift+E")
        self._add_menu_action(view_menu, "Focus Other Pane", "Switch sides in split view", self.tabs.focus_other, "Ctrl+Shift+Space")
        self._add_menu_action(view_menu, "Compare Pane Text", "Show wording differences and shared passages", self.compare_panes, "Ctrl+Shift+X")
        self._add_menu_action(view_menu, "Compare Pane Tables…", "Read public tables in this split", self.compare_pane_tables)
        self._add_menu_action(view_menu, "Page Map", "Browse headings and pin places on this page", self.open_page_map)
        self._add_menu_action(view_menu, "Tab Journey…", "Search this tab’s Back and Forward entries", self.open_tab_journey)
        self._add_menu_action(view_menu, "Match Pane Scrolling", "Align visible passages in a split pair", self.match_pane_scrolling)
        self._add_menu_action(view_menu, "Next Tab", "Switch to the next tab", self.next_tab, "Ctrl+Tab")
        self._add_menu_action(view_menu, "Previous Tab", "Switch to the previous tab", self.previous_tab, "Ctrl+Shift+Tab")
        for tab_number in range(1, 10):
            jump_action = QAction(f"Tab {tab_number}", self)
            jump_action.setShortcut(f"Ctrl+{tab_number}")
            jump_action.triggered.connect(lambda _checked=False, number=tab_number: self.jump_to_tab(number))
            self.addAction(jump_action)
        self._add_menu_action(view_menu, "Library Search", "Search tabs and collections", self.open_library_search)
        self._add_menu_action(view_menu, "Feature Audit", "Show implemented feature checklist", self.open_feature_audit)
        self._add_menu_action(view_menu, "Find in Page", "Search text on the current page", self.toggle_find_bar)
        self._add_menu_action(view_menu, "Find Across Tabs", "Search loaded tabs in this profile", self.open_tab_search, "Ctrl+Alt+F")
        self._add_menu_action(view_menu, "Reader View", "Open current page text in a clean reader tab", self.open_reader_view, "F9")
        self._add_menu_action(view_menu, "Page Insights", "Show page reading metrics", self.show_page_insights)
        self._add_menu_action(view_menu, "Dashboard", "Open workspace dashboard", self.open_dashboard)
        self._add_menu_action(view_menu, "Zoom In", "Increase zoom", self.zoom_in, "Ctrl++")
        self._add_menu_action(view_menu, "Zoom Out", "Decrease zoom", self.zoom_out, "Ctrl+-")
        self._add_menu_action(view_menu, "Fullscreen", "Toggle fullscreen", self.toggle_fullscreen, "F11")

        data_menu = menu_bar.addMenu("Data")
        self._add_menu_action(data_menu, "Add Bookmark", "Bookmark current page", self.add_bookmark)
        self._add_menu_action(data_menu, "Add to Reading List", "Save current page for later", self.add_to_reading_list)
        self._add_menu_action(data_menu, "Saved Pages", "Read, compare, export or delete saved text", self.open_saved_pages, "Ctrl+Shift+Y")
        self._add_menu_action(data_menu, "Phrase Timeline…", "Compare one or two phrases across saved editions", self.open_phrase_timeline)
        self._add_menu_action(data_menu, "Number Trails…", "Trace values and limits in saved editions", self.open_number_trails)
        self._add_menu_action(data_menu, "Table Lens…", "Explore public tables, compare rows and check rates", self.open_table_lens)
        self._add_menu_action(data_menu, "Revision Map…", "Trace paragraph returns and order changes", self.open_revision_map)
        self._add_menu_action(data_menu, "Saved Pages Backup…", "Back up or restore saved pages", self.open_page_backups, "Ctrl+Alt+B")
        self._add_menu_action(data_menu, "Research Boards", "Arrange notes and highlights beside a page", self.toggle_boards, "Ctrl+Alt+R")
        self._add_menu_action(data_menu, "Cortex Research Lab", "Explore selected sources locally", self.open_cortex)
        self._add_menu_action(data_menu, "Research Backup…", "Protect and restore notes and boards", self.open_research_backup)
        self._add_menu_action(data_menu, "Review Research Board", "Check board quotes against saved text", self.review_research_board)
        self._add_menu_action(data_menu, "Evidence Trails…", "Trace quotations through saved versions or transfer a board", self.open_evidence_trails)
        self._add_menu_action(data_menu, "Guided Transfer…", "Review and receive a board with its saved copies", self.open_guided_transfer)
        self._add_menu_action(data_menu, "Highlight on Board", "Save a selected passage as a linked research note", self.highlight_to_board, "Ctrl+Alt+H")
        self._add_menu_action(data_menu, "Add Note", "Attach a note to the current page", self.add_note_for_page)
        self._add_menu_action(
            data_menu,
            "Capture Selection as Note",
            "Save selected text with its source and your commentary",
            self.capture_selection_as_note,
            "Ctrl+Alt+N",
        )
        self._add_menu_action(data_menu, "Add Task", "Add a todo item", self.add_todo_item)
        self._add_menu_action(
            data_menu, "Check Saved Quotes", "Recheck saved quotations against this page",
            self.check_saved_quotes,
        )
        self._add_menu_action(data_menu, "Research Workspaces", "Save, restore, and export tab workspaces", self.open_workspace_manager)
        self._add_menu_action(data_menu, "Open Missing Tabs…", "Preview workspace tabs missing from this window", self.open_missing_tabs)
        self._add_menu_action(data_menu, "Link Basket…", "Collect and review links before opening or saving them", self.open_link_basket)
        self._add_menu_action(data_menu, "Save Tabs as Workspace", "Capture ordinary tabs", self.save_current_workspace)
        self._add_menu_action(data_menu, "Downloads", "Show download panel", lambda: self.toggle_panel(self.downloads_sidebar))
        self._add_menu_action(data_menu, "Clear History", "Clear browser history", self.clear_history)
        self._add_menu_action(data_menu, "Clear Browser Data", "Clear history, cookies, cache, and block stats", self.clear_browser_data)

        ai_menu = menu_bar.addMenu("AI")
        self._add_menu_action(
            ai_menu,
            "Summarize Page (On-Device)",
            "Summarize this page offline, quoting it verbatim",
            self.summarize_page_offline,
        )
        self._add_menu_action(ai_menu, "Summarize Page", "Summarize readable page text", self.summarize_page)
        self._add_menu_action(ai_menu, "Ask About Page", "Open page-aware chat", self.open_chatbot)

        extensions_menu = menu_bar.addMenu("Extensions")
        self._add_menu_action(
            extensions_menu,
            "Inspect Manifest V3 Package",
            "Review extension metadata and permissions without executing code",
            self.open_extension_inspector,
        )
        self._add_menu_action(
            extensions_menu,
            "Trusted Python Plugins",
            "Manage local Python automation",
            self.open_plugin_manager,
        )

    def setup_status_bar(self) -> None:
        self.status_state = QLabel("Ready")
        self.status_state.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status_privacy = QLabel()
        self.status_blocked = QLabel()
        self.status_zoom = QLabel()
        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("LoadProgress")
        self.progress_bar.setTextVisible(False)
        self.weather_widget = QLabel("Weather: Loading..." if self.settings.weather_api_key else "Weather: set API key")
        self.weather_widget.setObjectName("WeatherBadge")
        self.weather_widget.setMaximumWidth(240)
        self.statusBar().addWidget(self.status_state, 1)
        self.statusBar().addWidget(self.progress_bar)
        self.progress_bar.hide()
        self.statusBar().addWidget(self.weather_widget)
        for widget in (self.status_privacy, self.status_blocked, self.status_zoom):
            self.statusBar().addPermanentWidget(widget)
        for widget in (self.status_state, self.weather_widget, self.status_privacy, self.status_blocked, self.status_zoom):
            widget.setTextFormat(Qt.TextFormat.PlainText)
        self.update_status_badges()

    def apply_browser_chrome_style(self) -> None:
        self.colors = chrome.colors(self.dark_mode, self.settings.theme, self.settings.custom_theme)
        self.chrome_stylesheet = chrome.stylesheet(self.colors, resource_path("assets/tab-close.svg").as_posix())
        for action, name in self._icon_actions.items():
            action.setIcon(icon(name, self.colors.subtle))
        self.switch_tabs_button.setIcon(icon("switch", self.colors.text))
        self.tabs.ink = self.colors.text
        if (panel := vars(self).get("board_panel")) is not None:
            panel.apply_colors(self.colors)
        if (dock := vars(self).get("_cortex_dock")) is not None:
            dock.apply_colors()
        if (navigator := vars(self).get("_page_map")) is not None:
            navigator.apply_colors()
        self.tabs.refresh_split()
        for index in range(self.tabs.count()):
            self._update_tab_icon(self.tabs.widget(index))
        self.refresh_app_stylesheet()

    def refresh_app_stylesheet(self) -> None:
        self.setStyleSheet(
            getattr(self, "window_theme_stylesheet", "") + getattr(self, "chrome_stylesheet", "")
        )

    def set_status(self, message: str) -> None:
        if hasattr(self, "status_state"):
            self.status_state.setText(message)

    def update_status_badges(self) -> None:
        if not hasattr(self, "status_privacy"):
            return
        browser = self.current_browser()
        private = bool(browser and browser.property("private"))
        zoom = browser.zoomFactor() if browser else 1.0
        self.status_privacy.setText("Private tab" if private else "Standard tab")
        badge_name = "PrivateBadge" if private else "StandardBadge"
        if self.status_privacy.objectName() != badge_name:
            self.status_privacy.setObjectName(badge_name)
            self.status_privacy.style().polish(self.status_privacy)
        self.shield_action.setChecked(self.ad_block_enabled)
        self._sync_rail_selection()
        interceptor = self.request_interceptor_for_browser(browser)
        self.status_blocked.setText(
            f"Shield {'on' if self.ad_block_enabled else 'off'} | "
            f"{interceptor.total_blocked()} trackers | "
            f"{int(browser.property('blocked_popups') or 0) if browser else 0} popups"
        )
        self.status_zoom.setText(f"Zoom {int(zoom * 100)}%")

    def available_commands(self) -> list[BrowserCommand]:
        return [
            BrowserCommand("Open dashboard", "workspace overview", self.open_dashboard),
            BrowserCommand("Keyboard shortcuts", "keys bindings help reference F1", self.open_shortcuts),
            BrowserCommand("Toggle compact rail", "icons labels sidebar Ctrl+Shift+B", self.toggle_compact_rail),
            BrowserCommand("Feature audit", "implemented checklist", self.open_feature_audit),
            BrowserCommand("Library search", "tabs history bookmarks notes tasks saved pages Ctrl+Shift+F", self.open_library_search),
            BrowserCommand("Save page text", "offline searchable readable copy Ctrl+Alt+S", self.save_page_text),
            BrowserCommand("Saved pages", "offline text versions compare changes Ctrl+Shift+Y", self.open_saved_pages),
            BrowserCommand("Phrase Timeline", "saved versions wording compare phrase history count changes occurrences", self.open_phrase_timeline),
            BrowserCommand("Number Trails", "saved editions values units chart prices times changes limit crossing report pin", self.open_number_trails),
            BrowserCommand("Table Lens", "CSV TSV data filter spreadsheet columns groups totals rates mix check rows", self.open_table_lens),
            BrowserCommand("Revision Map", "saved paragraphs interval return order evidence history report", self.open_revision_map),
            BrowserCommand("Saved pages backup", "restore merge copies archive undo Ctrl+Alt+B", self.open_page_backups),
            BrowserCommand("Research boards", "arrange notes highlights cards quote history export Ctrl+Alt+R", self.toggle_boards),
            BrowserCommand("Cortex Research Lab", "local question evidence passages compare visual preview PICO", self.open_cortex),
            BrowserCommand("Research backup", "restore merge boards notes encrypted password", self.open_research_backup),
            BrowserCommand("Review research board", "check saved quotes versions changed missing", self.review_research_board),
            BrowserCommand("Evidence Trails", "board quote history saved versions changes transfer export demo", self.open_evidence_trails),
            BrowserCommand("Guided Transfer", "receive import restore research board paired backup saved copies", self.open_guided_transfer),
            BrowserCommand("Highlight on board", "save selected passage research note Ctrl+Alt+H", self.highlight_to_board),
            BrowserCommand("Research workspaces", "named tab sets save restore export HTML offline reader quote review", self.open_workspace_manager),
            BrowserCommand("Open Missing Tabs", "workspace resume background duplicates compare preview splits", self.open_missing_tabs),
            BrowserCommand("Link Basket", "collect links paste urls deduplicate reading list workspace missing tabs offline", self.open_link_basket),
            BrowserCommand("Save tabs as workspace", "capture current research session", self.save_current_workspace),
            BrowserCommand("Restore saved tabs", "last session", self.restore_saved_tabs),
            BrowserCommand("New tab", "Ctrl+T", lambda: self.add_tab(QUrl(self.settings.homepage), "New Tab")),
            BrowserCommand("Private tab", "Ctrl+Shift+N", self.open_private_tab),
            BrowserCommand("Go home", "homepage", self.go_home),
            BrowserCommand("Find in page", "Ctrl+F", self.toggle_find_bar),
            BrowserCommand("Find across tabs", "search readable text passages compare Ctrl+Alt+F", self.open_tab_search),
            BrowserCommand("Reader view", "clean readable page font appearance guide passages F9", self.open_reader_view),
            BrowserCommand("Page insights", "word count keywords", self.show_page_insights),
            BrowserCommand("Save screenshot", "PNG viewport", self.save_screenshot),
            BrowserCommand(
                "Save verified offline snapshot",
                "MHTML complete page SHA-256 provenance Ctrl+Shift+S",
                self.save_offline_snapshot,
            ),
            BrowserCommand(
                "Verify offline snapshot",
                "MHTML integrity provenance SHA-256",
                self.verify_offline_snapshot,
            ),
            BrowserCommand("Save page as PDF", "print offline document Ctrl+Shift+P", self.save_page_as_pdf),
            BrowserCommand("Duplicate tab", "open current page again", self.duplicate_current_tab),
            BrowserCommand("Reopen closed tab", "Ctrl+Shift+T", self.reopen_closed_tab),
            BrowserCommand("Copy current URL", "clipboard", self.copy_current_url),
            BrowserCommand("Copy markdown link", "title and URL", self.copy_markdown_link),
            BrowserCommand("Site info", "scheme host privacy zoom", self.show_site_info),
            BrowserCommand("Tab overview", "current tabs", self.open_tab_overview),
            BrowserCommand("Switch tabs", "search tabs duplicates pinned muted recently closed Ctrl+Shift+A", self.open_tab_switcher),
            BrowserCommand("Tab Organizer", "arrange group sort reorder tabs site board title recently used undo", self.open_tab_organizer),
            BrowserCommand("Toggle split view", "compare two tabs side by side Ctrl+Shift+E", self.toggle_split_view),
            BrowserCommand("Focus other pane", "split tab switch sides Ctrl+Shift+Space", self.tabs.focus_other),
            BrowserCommand("Compare pane text", "split side by side wording differences common passages Ctrl+Shift+X", self.compare_panes),
            BrowserCommand("Page Map", "outline heading passage reading jump back pin place navigation", self.open_page_map),
            BrowserCommand("Compare Pane Tables", "split two tables match rows by key side by side", self.compare_pane_tables),
            BrowserCommand("Tab Journey", "history back forward path origin return visit this tab", self.open_tab_journey),
            BrowserCommand("Match Pane Scrolling", "map align split common passage link sync reading", self.match_pane_scrolling),
            BrowserCommand("Browser identity", "user agent navigator brands", self.open_browser_identity_page),
            BrowserCommand("Test browser identity online", "what browser site", self.open_browser_identity_test),
            BrowserCommand(
                "Summarize page on device", "Offline", self.summarize_page_offline
            ),
            BrowserCommand("Summarize page", "OpenAI", self.summarize_page),
            BrowserCommand("Ask about page", "AI chat", self.open_chatbot),
            BrowserCommand("Toggle ad block", "privacy", self.toggle_ad_block),
            BrowserCommand("Privacy report", "blocked requests", self.show_privacy_report),
            BrowserCommand("Site permissions", "camera mic location decisions", self.open_site_permissions),
            BrowserCommand("Site controls", "per-site javascript images", self.open_site_controls),
            BrowserCommand(
                "Inspect MV3 extension package",
                "manifest permissions host access ZIP safety",
                self.open_extension_inspector,
            ),
            BrowserCommand("Update EasyList", "download ad-block filter list", self.update_easylist),
            BrowserCommand("Load filter list", "import adblock rules file", self.load_filter_list_file),
            BrowserCommand("Hibernate background tabs", "free memory now", self.hibernate_background_tabs_now),
            BrowserCommand("Mute tab", "toggle tab audio Ctrl+M", self.toggle_mute_current_tab),
            BrowserCommand("Pin tab", "protect from automatic hibernation", self.toggle_pin_current_tab),
            BrowserCommand("Next tab", "Ctrl+Tab", self.next_tab),
            BrowserCommand("Previous tab", "Ctrl+Shift+Tab", self.previous_tab),
            BrowserCommand("Add bookmark", "Ctrl+D", self.add_bookmark),
            BrowserCommand("Add to reading list", "read later", self.add_to_reading_list),
            BrowserCommand(
                "Capture selection as note",
                "quoted research note Ctrl+Alt+N",
                self.capture_selection_as_note,
            ),
            BrowserCommand("Show bookmarks", "panel", self.toggle_bookmarks),
            BrowserCommand("Show history", "panel Ctrl+H", lambda: self.toggle_panel(self.history_sidebar)),
            BrowserCommand("Show notes", "panel", lambda: self.toggle_panel(self.notes_sidebar)),
            BrowserCommand("Check saved quotes", "research evidence source text presence", self.check_saved_quotes),
            BrowserCommand("Show todos", "panel", lambda: self.toggle_panel(self.todo_sidebar)),
            BrowserCommand("Show news", "panel", lambda: self.toggle_panel(self.news_sidebar)),
            BrowserCommand("Show downloads", "panel Ctrl+J", lambda: self.toggle_panel(self.downloads_sidebar)),
            BrowserCommand("Show reading list", "panel", lambda: self.toggle_panel(self.reading_sidebar)),
            BrowserCommand("Show extensions", "panel", self.toggle_extensions),
            BrowserCommand("Plugin manager", "permissioned plugins", self.open_plugin_manager),
            BrowserCommand("Run trusted extension", "full Python access", self.run_trusted_extension),
            BrowserCommand("Add note", "current page research note", self.add_note_for_page),
            BrowserCommand("Add task", "todo", self.add_todo_item),
            BrowserCommand("Read aloud", "text to speech", self.read_aloud),
            BrowserCommand("Upscale page", "image preview", self.upscale_page),
            BrowserCommand("Settings", "keys and homepage", self.open_settings),
            BrowserCommand("Clear browser data", "history cookies cache", self.clear_browser_data),
            BrowserCommand("Back", "navigate Alt+Left", self.navigate_back),
            BrowserCommand("Forward", "navigate Alt+Right", self.navigate_forward),
            BrowserCommand("Reload", "refresh F5", self.refresh_page),
            BrowserCommand("Focus address bar", "URL location Ctrl+L", self.focus_address),
            BrowserCommand("Close tab", "current Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex())),
            BrowserCommand("Zoom in", "enlarge Ctrl++", self.zoom_in),
            BrowserCommand("Zoom out", "reduce Ctrl+-", self.zoom_out),
            BrowserCommand("Fullscreen", "toggle full screen F11", self.toggle_fullscreen),
            BrowserCommand("Save page HTML", "download source without resources", self.save_page),
            BrowserCommand("View source", "page HTML", self.view_page_source),
        ]

    def open_shortcuts(self) -> None:
        dialog = CommandPalette(self, shortcuts=True)
        dialog.exec()
        dialog.deleteLater()

    def open_cortex(self) -> None:
        view = self.current_browser()
        if self.shutting_down or view is None or view.property("private") is not False:
            self.set_status("Cortex Research Lab is available in a standard tab.")
            return
        dock = vars(self).get("_cortex_dock")
        if dock is None:
            from octobrowse_ui.cortex.lab import ResearchLab

            dock = ResearchLab(self)
            self._cortex_dock = dock
            self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        dock.present()

    def open_command_palette(self) -> None:
        dialog = CommandPalette(self)
        dialog.exec()
        dialog.deleteLater()

    def open_library_search(self) -> None:
        dialog = LibrarySearchDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def rebuild_library_index(self) -> int:
        """Atomically refresh searchable browser metadata without private tabs."""
        records: list[dict[str, str]] = []
        routes: dict[str, dict[str, Any]] = {}
        for index, entry in enumerate(self.library_entries()):
            route_id = f"route:{index}"
            routes[route_id] = dict(entry)
            records.append(
                {
                    "kind": str(entry.get("kind", "Library")),
                    "title": str(entry.get("title", "")),
                    "url": str(entry.get("url", "")),
                    "snippet": str(entry.get("snippet", "")),
                    "source_id": route_id,
                }
            )
        try:
            count = self.library_index.rebuild(records=records)
        except sqlite3.Error:
            self.library_index.close()
            self.library_index = LibraryIndex()
            count = self.library_index.rebuild(records=records)
        self._library_routes = routes
        return count

    def library_entry_for_result(self, result: dict[str, Any]) -> dict[str, Any]:
        route = self._library_routes.get(str(result.get("source_id", "")))
        return dict(route) if route is not None else dict(result)

    def address_suggestions(self) -> list[str]:
        commands = [
            "octo:dashboard",
            "octo:features",
            "octo:identity",
            "octo:tabs",
            "octo:switch",
            "octo:split",
            "octo:findtabs",
            "octo:downloads",
            "octo:reading",
            "octo:history",
            "octo:bookmarks",
            "octo:todos",
            "octo:notes",
            "octo:boards",
            "octo:library",
            "octo:saved",
            "octo:backups",
            "octo:commands",
            "octo:privacy",
            "octo:workspaces",
            "octo:permissions",
            "octo:extensions",
            "octo:plugins",
            "octo:settings",
            "!ddg ",
            "!yt ",
            "!gh ",
            "!w ",
            "!maps ",
            "!news ",
            "!pypi ",
            "!mdn ",
        ]
        ranked = rank_entries(self.history, time.time(), limit=60)
        urls = []
        for url in [entry["url"] for entry in ranked] + self.bookmarks + self.reading_list:
            if url and url not in urls:
                urls.append(url)
        return commands + urls

    def refresh_address_suggestions(self) -> None:
        """Queue a completer rebuild instead of performing one per navigation.

        Rebuilding ranks all of history and invalidates the QCompleter index,
        and this is reached from every urlChanged signal — several times per
        page load. Coalescing bursts keeps that off the navigation path.
        """
        timer = getattr(self, "_suggestions_timer", None)
        if timer is None:
            self._rebuild_address_suggestions()
            return
        timer.start()

    def _rebuild_address_suggestions(self) -> None:
        if hasattr(self, "url_suggestions_model"):
            self.url_suggestions_model.setStringList(self.address_suggestions())
            self.refresh_current_dashboard()

    def apply_address_suggestion(self, text: str) -> None:
        # Flush any queued rebuild so an accepted suggestion acts on current
        # data rather than on a list that is up to one debounce interval old.
        timer = getattr(self, "_suggestions_timer", None)
        if timer is not None and timer.isActive():
            timer.stop()
            self._rebuild_address_suggestions()
        self.url_bar.setText(text)
        if not text.endswith(" "):
            self.navigate_to_url()

    def library_entries(self) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if not isinstance(widget, QWebEngineView):
                continue
            url = widget.url().toString()
            if (
                widget.property("private")
                or widget.property("ephemeral_path")
                or self.is_internal_url(url)
            ):
                continue
            entries.append(
                {
                    "kind": "Tab",
                    "title": self.tabs.tabText(index),
                    "url": url,
                    "tab_index": index,
                    "view_id": widget.property("view_id"),
                }
            )
        for entry in reversed(self.history[-MAX_HISTORY_ITEMS:]):
            entries.append({"kind": "History", "title": entry.get("title") or entry["url"], "url": entry["url"]})
        for url in self.bookmarks:
            entries.append({"kind": "Bookmark", "title": url, "url": url})
        for url in self.reading_list:
            entries.append({"kind": "Reading", "title": url, "url": url})
        for note in self.notes:
            title = str(note.get("title") or note.get("url") or "Research note")
            searchable = "\n".join(
                part
                for part in (
                    str(note.get("quote", "")),
                    str(note.get("body", "")),
                )
                if part
            )
            entries.append(
                {
                    "kind": "Note",
                    "title": title,
                    "url": note.get("url", ""),
                    "snippet": searchable,
                    "note_id": note.get("id", ""),
                }
            )
        for todo in self.todos:
            entries.append({"kind": "Task", "title": todo, "snippet": todo})
        if self.settings.boards != ResearchBoards():
            for board in self.settings.boards.boards:
                count = len(board.cards)
                roles = ", ".join(dict.fromkeys(c.role for c in board.cards))
                entries.append({
                    "kind": "Board", "title": board.name, "board_name": board.name,
                    "snippet": f"{count} card{'' if count == 1 else 's'}" + (f" · {roles}" if roles else ""),
                })
        for workspace in self.workspaces:
            tab_summary = " | ".join(
                str(tab.get("title") or tab.get("url") or "")
                for tab in workspace.get("tabs", [])
            )
            entries.append(
                {
                    "kind": "Workspace",
                    "title": workspace["name"],
                    "snippet": tab_summary,
                    "workspace_id": workspace["id"],
                }
            )
        return entries

    def open_library_entry(self, entry: dict[str, Any]) -> None:
        if "board_name" in entry:
            for i, board in enumerate(self.settings.boards.boards):
                if board.name == entry["board_name"]:
                    self.board_panel.switch(i)
                    self.open_panel(self.board_panel)
                    return
            self.set_status("The board was renamed or deleted. Refresh Library Search.")
            return
        if entry.get("copy_id"):
            self.open_saved_pages(copy_id=int(entry["copy_id"]), query=str(entry.get("query", "")))
            return
        if entry.get("note_id"):
            self.open_research_note(str(entry["note_id"]))
            return
        if "tab_index" in entry:
            # The selected tab may have moved, navigated or closed while a
            # result was visible. Never activate a replacement at its index.
            if entry.get("view_id") is None:
                self.tabs.setCurrentIndex(int(entry["tab_index"]))
                return
            for i in range(self.tabs.count()):
                view = self.tabs.widget(i)
                if (
                    view.property("view_id") == entry["view_id"] and not view.property("private")
                    and view.url().toString() == entry["url"]
                ):
                    self.tabs.setCurrentWidget(view)
                    return
            self.set_status("The matching tab changed or closed. Refresh Library Search.")
            return
        if entry.get("workspace_id"):
            workspace = self.workspace_by_id(str(entry["workspace_id"]))
            if workspace is not None:
                self.restore_workspace(workspace)
            return
        if entry.get("url"):
            self.add_tab(QUrl(str(entry["url"])), str(entry.get("kind", "Library")))
            return
        if entry.get("kind") == "Task":
            self.open_panel(self.todo_sidebar)
        else:
            self.open_panel(self.notes_sidebar)

    def workspace_by_id(self, identifier: str) -> dict[str, Any] | None:
        return next((item for item in self.workspaces if item.get("id") == identifier), None)

    def current_workspace_tabs(self) -> tuple[list[dict[str, Any]], int]:
        """Capture ordinary web tabs and the selected position without private data."""
        return self._ordinary_tabs(workspace=True)

    def _ordinary_tabs(self, *, workspace: bool) -> tuple[list[dict[str, Any]], int]:
        tabs: list[dict[str, Any]] = []
        views: list[QWebEngineView] = []
        active_index = 0
        current = self.tabs.currentWidget()
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if not isinstance(widget, QWebEngineView) or widget.property("private"):
                continue
            if widget.property("ephemeral_path"):
                continue
            url = research_url(widget.url()) if workspace else widget.url().toString()
            if not url or self.is_internal_url(url):
                continue
            if widget is current:
                active_index = len(tabs)
            raw_title = str(widget.property("raw_title") or widget.page().title() or url)
            views.append(widget)
            tabs.append(
                {
                    "url": url,
                    "title": raw_title,
                    "pinned": bool(widget.property("pinned")),
                }
            )
        self.tabs.capture_layouts(views, tabs)
        return tabs, active_index

    def save_current_workspace(self) -> None:
        tabs, active_index = self.current_workspace_tabs()
        if not tabs:
            QMessageBox.information(
                self,
                "Research Workspaces",
                "Open at least one ordinary website tab. Private and internal tabs are never saved.",
            )
            return
        name, ok = QInputDialog.getText(self, "Save Workspace", "Workspace name:")
        if not ok or not name.strip():
            return
        clean_name = " ".join(name.split())
        existing_index = next(
            (
                index
                for index, item in enumerate(self.workspaces)
                if str(item.get("name", "")).casefold() == clean_name.casefold()
            ),
            None,
        )
        workspace = make_workspace(clean_name, tabs, active_index)
        if existing_index is not None:
            answer = QMessageBox.question(
                self,
                "Update Workspace",
                f"Replace the saved tabs in '{clean_name}'?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            existing = self.workspaces[existing_index]
            workspace["id"] = existing["id"]
            workspace["created_at"] = existing.get("created_at", workspace["created_at"])
            self.workspaces[existing_index] = workspace
            verb = "Updated"
        else:
            self.workspaces.append(workspace)
            verb = "Saved"
        self.workspaces = normalize_workspaces(self.workspaces)
        self.save_settings()
        self.set_status(f"{verb} workspace '{clean_name}' with {len(tabs)} tabs")

    def restore_workspace(self, workspace: dict[str, Any], replace: bool = False) -> None:
        normalized = normalize_workspaces([workspace])
        if not normalized:
            return
        workspace = normalized[0]
        if replace:
            answer = QMessageBox.question(
                self,
                "Replace Tabs",
                "Close all ordinary tabs and open this workspace? Private tabs stay open.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            for index in reversed(range(self.tabs.count())):
                widget = self.tabs.widget(index)
                if isinstance(widget, QWebEngineView) and not widget.property("private"):
                    self.tabs.removeTab(index)
                    widget.deleteLater()

        first_index = self.tabs.count()
        restored_views = {}
        for i, tab in enumerate(workspace["tabs"]):
            browser = self.add_tab(QUrl(tab["url"]), tab.get("title") or "Workspace", private=False)
            restored_views[i] = browser
            browser.setProperty("pinned", bool(tab.get("pinned", False)))
            self.update_tab_title(browser, tab.get("title") or browser.page().title())
        self.tabs.restore_layouts(workspace["tabs"], restored_views)
        selected = first_index + int(workspace.get("active_index", 0))
        if first_index <= selected < self.tabs.count():
            self.tabs.setCurrentIndex(selected)
        self.save_settings()
        self.set_status(
            f"Opened workspace '{workspace['name']}' ({len(workspace['tabs'])} tabs)"
        )

    def export_workspace(self, workspace: dict[str, Any]) -> None:
        default_name = re.sub(r"[^A-Za-z0-9._ -]+", "_", str(workspace.get("name", "workspace")))
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Workspace", f"{default_name}.md", "Markdown Files (*.md)"
        )
        if not file_path:
            return
        try:
            Path(file_path).write_text(workspace_to_markdown(workspace), encoding="utf-8")
            self.set_status(f"Exported workspace to {file_path}")
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Export Workspace", str(exc))

    def export_workspace_research(self, workspace: dict[str, Any]) -> None:
        default_name = re.sub(
            r"[^A-Za-z0-9._ -]+",
            "_",
            str(workspace.get("name", "workspace")),
        )
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Research Pack",
            f"{default_name}-research.md",
            "Markdown Files (*.md)",
        )
        if not file_path:
            return
        try:
            markdown = workspace_research_to_markdown(workspace, self.notes)
            Path(file_path).write_text(markdown, encoding="utf-8")
            self.set_status(f"Exported research pack to {file_path}")
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Export Research Pack", str(exc))

    def open_workspace_manager(self) -> None:
        dialog = WorkspaceDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def open_missing_tabs(self) -> None:
        from octobrowse_ui.workspace_plan import show_plan

        show_plan(self)

    def open_link_basket(self) -> None:
        from octobrowse_ui.link_basket import show_basket

        show_basket(self)

    def duplicate_current_tab(self) -> None:
        browser = self.current_browser()
        if browser:
            self.add_tab(browser.url(), "Duplicate", private=bool(browser.property("private")))

    def copy_current_url(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        QApplication.clipboard().setText(browser.url().toString())
        self.set_status("Copied URL")

    def copy_markdown_link(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        title = self.tabs.tabText(self.tabs.currentIndex()).replace("Private - ", "").strip() or "Link"
        url = browser.url().toString()
        safe_title = title.replace("[", "\\[").replace("]", "\\]")
        QApplication.clipboard().setText(f"[{safe_title}]({url})")
        self.set_status("Copied Markdown link")

    def open_tab_switcher(self) -> None:
        dialog = TabSwitcher(self)
        dialog.exec()
        dialog.deleteLater()

    def open_tab_organizer(self) -> None:
        from octobrowse_ui.tab_organizer import organize

        organize(self)

    def open_tab_search(self) -> None:
        if self.current_browser() is not None:
            dialog = TabSearch(self)
            dialog.exec()
            dialog.deleteLater()

    def toggle_split_view(self) -> None:
        if self.tabs.active_pair:
            self.tabs.end_split()
        elif self.current_browser() is not None:
            dialog = TabSwitcher(self, pairing=True)
            dialog.exec()
            dialog.deleteLater()
        self.split_action.setChecked(self.tabs.active_pair is not None)

    def open_tab_journey(self) -> None:
        from octobrowse_ui.journey import show_journey

        show_journey(self)

    def open_page_map(self) -> None:
        from octobrowse_ui.page_map import show_map

        show_map(self)

    def open_table_lens(self) -> None:
        from octobrowse_ui.table_lens import show_tables

        show_tables(self)

    def compare_pane_tables(self) -> None:
        from octobrowse_ui.table_lens import show_tables

        show_tables(self, both=True)

    def match_pane_scrolling(self) -> None:
        from octobrowse_ui.page_map import show_map

        show_map(self, match=True)

    def compare_panes(self) -> None:
        if not self.tabs.active_pair or self.tabs.page_fullscreen:
            self.set_status("Open two web tabs in split view first (Ctrl+Shift+E).")
            return
        dialog = PaneComparison(self)
        dialog.exec()
        dialog.deleteLater()

    def _companion_changed(self, other: QWebEngineView | None) -> None:
        if not self.shutting_down:
            previous = self._visible_companion
            if previous is not None and previous is not other and previous is not self.current_browser():
                if self.tabs.indexOf(previous) >= 0:
                    previous.setProperty("background_since", time.time())
            self._visible_companion = other
            self.split_action.setChecked(other is not None)
            if other is not None:
                self.wake_browser(other)

    def open_tab_overview(self) -> None:
        rows: list[str] = []
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if not isinstance(widget, QWebEngineView):
                continue
            if widget.property("private"):
                # Never copy private URLs into a standard-profile internal page.
                continue
            title = html.escape(self.tabs.tabText(index))
            url = widget.url().toString()
            safe_href = safe_link_href(url)
            safe_text = html.escape(url, quote=True)
            rows.append(f"<tr><td>{index + 1}</td><td>{title}</td><td>Standard</td><td><a href=\"{safe_href}\">{safe_text}</a></td></tr>")
        table = "\n".join(rows) or "<tr><td colspan='4'>No open tabs.</td></tr>"
        overview_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Tab Overview</title>
<style>
body {{ margin: 0; font-family: Segoe UI, Arial, sans-serif; background: #f7f9fc; color: #142033; }}
main {{ max-width: 1100px; margin: 0 auto; padding: 34px 24px; }}
table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #d9e1ec; }}
th, td {{ border-bottom: 1px solid #e2e8f0; padding: 10px 12px; text-align: left; vertical-align: top; }}
th {{ background: #edf2f7; }}
a {{ color: #0f5dcc; overflow-wrap: anywhere; }}
</style>
</head>
<body>
<main>
<h1>Tab Overview</h1>
<p>{len(rows)} ordinary tabs. Private tabs are intentionally hidden from this standard-profile page.</p>
<table><thead><tr><th>#</th><th>Title</th><th>Mode</th><th>URL</th></tr></thead><tbody>{table}</tbody></table>
</main>
</body>
</html>"""
        self.add_html_tab(overview_html, "Tab Overview", private=False, internal_page="tabs")

    def open_feature_audit(self) -> None:
        rows = []
        for category, features in self.feature_catalog().items():
            items = "".join(f"<li>{html.escape(feature)}</li>" for feature in features)
            rows.append(f"<section class='panel'><h2>{html.escape(category)}</h2><ul>{items}</ul></section>")
        feature_count = sum(len(items) for items in self.feature_catalog().values())
        audit_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Feature Audit</title>
<style>
body {{ margin: 0; font-family: Segoe UI, Arial, sans-serif; background: #f6f8fb; color: #142033; }}
main {{ max-width: 1100px; margin: 0 auto; padding: 34px 24px 56px; }}
h1 {{ margin: 0 0 6px; }}
.sub {{ color: #64748b; margin-bottom: 20px; }}
.grid {{ display: grid; grid-template-columns: repeat(2, minmax(260px, 1fr)); gap: 14px; }}
.panel {{ background: #fff; border: 1px solid #dbe3ef; border-radius: 8px; padding: 16px; }}
li {{ margin: 7px 0; }}
</style>
</head>
<body>
<main>
<h1>Feature Audit</h1>
<div class="sub">{feature_count} implemented browser capabilities across main and alpha parity plus new Octo Browser features.</div>
<div class="grid">{''.join(rows)}</div>
</main>
</body>
</html>"""
        self.add_html_tab(audit_html, "Feature Audit", private=False, internal_page="features")

    def feature_catalog(self) -> dict[str, list[str]]:
        return {
            "Core Browser": [
                "Tabbed browsing with close, duplicate, restore, and target-blank support",
                "Address/search bar with URL normalization, bang search, Octo commands, and suggestions",
                "Frecency-ranked address suggestions from titled, visit-counted history",
                "Configurable default search engine (Google, DuckDuckGo, Bing, Brave, Startpage)",
                "Back, forward, reload, home, zoom, fullscreen, and user-agent controls",
                "Tab navigation shortcuts (Ctrl+Tab, Ctrl+1-9) and per-tab audio mute",
                "Tab Organizer with a preview, stable site and board ordering, and guarded undo",
                "Open missing workspace tabs in the background while keeping current pages and splits",
                "Independent split pairs with same-profile tabs, adjustable panes, swap and keyboard focus",
                "Open web links, bookmarks, reading list and history entries beside the current tab",
                "Optional proportional scrolling between visible split panes until navigation",
                "Page Map with searchable headings, temporary reading pins and a separate jump history",
                "Matched pane scrolling with shared passages, manual pairs and an optional pause in gaps",
                "Compare wording and shared passages across two live web pages without saving either",
                "HTML5 fullscreen support for video players",
                "Built-in PDF viewer",
                "Versioned session restore with tab order, duplicates, titles, pins, and active position",
                "Render-process crash detection with automatic reload",
                "Gesture-aware popup handling that blocks automatic script windows",
            ],
            "Workspace": [
                "Dashboard first screen",
                "Command palette",
                "Transactional SQLite/FTS5 library search with safe fallback",
                "Left workspace rail and focused side panels",
                "Tab overview",
                "Search and manage tabs by profile, activity, duplicate address and recently closed status",
                "Tab Journey searches the active tab’s own Back and Forward list, including repeated visits",
                "Find passages across loaded tabs, preview excerpts and compare results side by side",
                "Named research workspaces with restore, pinned state, Markdown, and research-pack export",
                "Workspace coverage and on-device quote checks across the latest saved copies",
                "Printable offline reader with selected workspace versions and optional notes per source",
                "Saved Pages backup, duplicate detection, selective restore and guarded undo",
                "Optional password-protected Saved Pages backups with verified read-back",
                "Pinned tabs and true background-age hibernation using Qt's recommended lifecycle state",
                "Crash-resilient 30-second session autosave",
                "Find-in-page with live match counter",
                "Per-tab load, progress, and failure state across tab switches",
            ],
            "Collections": [
                "SQLite-backed history with titles, visit counts, and context actions",
                "Bookmarks with context actions",
                "Persistent reading list",
                "Explicit searchable page text with version comparison, local summaries and offline quote checks",
                "Versioned selection-anchored research notes with Markdown export",
                "Ordered research boards with linked notes, color categories, search and undo",
                "Opt-in Cortex Research Lab for locally selected articles and exact passage citations",
                "Explicit Cortex quote capture to anchored board notes with optional context",
                "Evidence Trails for quotation history across saved versions, including returns and possible edits",
                "Phrase Timeline with original saved passages, occurrence counts and offline reports",
                "Number Trails with unit-aware charts, limit crossings, cited comparisons and offline reports",
                "Table Lens with exact row keys, source cells, trial sums and shared-weight rate comparisons",
                "Revision Map for paragraph histories, repeated text and witnessed changes in reading order",
                "Link Basket for reversible address selection, saved coverage and reviewed background opening",
                "Guided Transfer with compact source selection, verified backups, conflict review and two-step undo",
                "Transfer gap review with per-copy limits, change coverage and reversible additions",
                "Pinned commands, ranked search, spelling suggestions and a live keyboard shortcut guide",
                "Encrypted research backup with selective restore, conflict preview and undo",
                "Live page highlights with selected-passage capture and contextual relocation",
                "Quote history across local Saved Pages versions",
                "Board-wide text checks across the current and previous saved versions",
                "Selected board cards as printable offline HTML or Markdown with optional commentary",
                "Private and internal-page note persistence blocked across every write path",
                "Todos",
                "Download manager with pause/resume/cancel and persistent download history",
            ],
            "Page Tools": [
                "Bounded semantic article extraction in an isolated JavaScript world",
                "Reader view and page insights use article-focused text with safe fallback",
                "Reader typography, passage search, progress and a paragraph guide for live and saved text",
                "Save page HTML",
                "Complete offline MHTML snapshots with SHA-256 provenance and verification",
                "View source",
                "Screenshot saving",
                "Native PDF export with completion reporting",
                "Native Qt upscaled screenshot preview with automatic temporary-file cleanup",
                "Copy URL and Markdown link",
            ],
            "Privacy And Identity": [
                "Ad-block interceptor with fast suffix matching and privacy report",
                "EasyList-compatible filters with resource-type, third-party, and exception semantics",
                "Public-suffix-aware site identity so third-party rules fire on shared hosting platforms",
                "Lock-guarded blocking telemetry safe to read from the UI while the IO thread writes",
                "Cosmetic element-hiding rules injected per page",
                "Automatic weekly EasyList refresh",
                "Per-site content controls (JavaScript and image toggles)",
                "HTTPS-only mode with automatic page upgrades",
                "Global Privacy Control through Sec-GPC and navigator.globalPrivacyControl",
                "Optional legacy DNT and strict third-party cookie/storage blocking",
                "Per-site permission prompts for camera, microphone, location, and notifications",
                "Connection security badge in the toolbar",
                "Private/off-the-record tabs",
                "Persistent named standard profile with durable logins, cache, and site storage",
                "Qt-native permission lifetimes with private decisions kept off disk",
                "Global private mode history pause",
                "Expanded clear-browser-data controls",
                "Native Qt Chromium identity with runtime and security-patch reporting",
                "Private URLs redacted from standard overview and download history",
                "Internal Octo command bridge restricted to generated application pages",
                "Private download provenance supplied directly by the off-record profile",
            ],
            "AI And Voice": [
                "Deterministic on-device extractive summaries that need no API key and send nothing",
                "Relocatable quote anchors that survive page edits, with honest failure when a quote is gone",
                "Verbatim summary sentences carrying source offsets, so no bullet can be invented",
                "Citation-grounded OpenAI summaries over article-focused text with privacy-aware save-to-note",
                "Query-relevant cited page assistant over shared readable content",
                "Prompt-injection-aware context boundaries, store=False, and private-tab consent",
                "Non-blocking article-focused cloud text-to-speech with per-use private-tab consent",
                "SpeechRecognition voice commands",
            ],
            "Extensibility": [
                "Non-executing Manifest V3 package and permission inspector",
                "Bounded ZIP validation with unsafe-path and oversized-package rejection",
                "Trusted Python plugin API with manifest-declared intended capabilities",
                "Python automation disabled by default behind explicit Developer Mode",
                "Reduced-builtins and full-access trusted extension execution paths",
                "Session password scratchpad",
                "Persistent settings with atomic writes and OS-keyring secrets",
            ],
        }

    def show_site_info(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        url = browser.url()
        url_text = url.toString()
        private = bool(browser.property("private"))
        profile = self.private_profile if private else self.profile
        host = url.host().lower()
        scheme = url.scheme().lower()
        if browser.property("generated_page") and is_trusted_internal_url(url_text):
            connection = "Trusted OctoBrowse-generated page"
        elif scheme == "https":
            connection = (
                "HTTPS encrypted. Encryption does not prove the site itself is trustworthy."
            )
        elif scheme == "http":
            connection = "Unencrypted HTTP connection"
        elif scheme == "chrome-extension":
            connection = "Installed browser-extension page"
        elif scheme in {"about", "data", "file"}:
            connection = "Local or embedded content (not a trusted OctoBrowse page)"
        else:
            connection = f"Non-web scheme: {scheme or 'unknown'}"

        permission_lines: list[str] = []
        if profile is not None:
            try:
                for permission in profile.listPermissionsForOrigin(url):
                    name = getattr(
                        permission.permissionType(),
                        "name",
                        str(permission.permissionType()),
                    )
                    state = getattr(
                        permission.state(), "name", "unknown"
                    ).lower()
                    permission_lines.append(f"{name}: {state}")
            except Exception:
                pass
        preferences = self.site_content_for_browser(browser).get(host, {})
        interceptor = self.request_interceptor_for_browser(browser)
        site_blocked = interceptor.blocked_for_site(host)
        top_blocked = interceptor.top_blocked_for_site(host)
        lines = [
            f"URL: {url.toString()}",
            f"Connection: {connection}",
            f"Host: {url.host() or 'local page'}",
            f"Profile: {'private, off-the-record' if private else 'standard, persistent'}",
            f"Zoom: {int(browser.zoomFactor() * 100)}%",
            f"Ad block: {'on' if self.ad_block_enabled else 'off'}",
            f"Blocked for this site: {site_blocked}",
            f"Automatic popups blocked on this tab: {int(browser.property('blocked_popups') or 0)}",
            f"JavaScript: {'allowed' if preferences.get('javascript', True) else 'blocked'}",
            f"Images: {'allowed' if preferences.get('images', True) else 'blocked'}",
            f"Third-party cookies/storage: {'blocked' if self.settings.block_third_party_cookies else 'allowed'}",
        ]
        if top_blocked:
            lines.append(
                "Top blocked: "
                + ", ".join(
                    f"{domain} ({count})" for domain, count in top_blocked
                )
            )
        lines.append(
            "Permissions: "
            + (
                ", ".join(permission_lines)
                if permission_lines
                else "none stored"
            )
        )

        dialog = QDialog(self)
        dialog.setWindowTitle("Site Trust Center")
        dialog.resize(650, 360)
        layout = QVBoxLayout(dialog)
        summary = QPlainTextEdit("\n".join(lines))
        summary.setReadOnly(True)
        layout.addWidget(summary)
        buttons = QHBoxLayout()
        controls_button = QPushButton("Site Controls...")
        reset_permissions_button = QPushButton("Reset Site Permissions")
        privacy_button = QPushButton("Session Privacy Report")
        close_button = QPushButton("Close")
        for button in (
            controls_button,
            reset_permissions_button,
            privacy_button,
            close_button,
        ):
            buttons.addWidget(button)
        layout.addLayout(buttons)

        def reset_site_permissions() -> None:
            if profile is not None:
                try:
                    for permission in profile.listPermissionsForOrigin(url):
                        permission.reset()
                except Exception:
                    pass
            origin = self._permission_key(url)
            if not private:
                self.site_permissions.pop(origin, None)
                self.save_settings()
            self.set_status(f"Reset permissions for {origin}")
            dialog.accept()

        controls_button.clicked.connect(
            lambda: (dialog.accept(), self.open_site_controls())
        )
        reset_permissions_button.clicked.connect(reset_site_permissions)
        privacy_button.clicked.connect(
            lambda: (dialog.accept(), self.show_privacy_report())
        )
        close_button.clicked.connect(dialog.accept)
        dialog.exec()

    def open_browser_identity_page(self) -> None:
        user_agent = html.escape(self.profile.httpUserAgent())
        name = html.escape(OCTO_BROWSER_NAME)
        version = html.escape(OCTO_BROWSER_VERSION)
        chromium_version = html.escape(qWebEngineChromiumVersion())
        security_patch = html.escape(qWebEngineChromiumSecurityPatchVersion())
        identity_mode = "Custom override" if self.settings.user_agent else "Native Qt WebEngine (recommended)"
        identity_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Browser Identity</title>
<style>
body {{
  margin: 0;
  font-family: Segoe UI, Arial, sans-serif;
  background: #f6f8fb;
  color: #152033;
}}
main {{
  max-width: 960px;
  margin: 0 auto;
  padding: 36px 24px;
}}
h1 {{ margin-bottom: 4px; }}
.sub {{ color: #64748b; margin-bottom: 22px; }}
.panel {{
  background: #fff;
  border: 1px solid #dbe3ef;
  border-radius: 8px;
  padding: 18px;
  margin: 14px 0;
}}
code, pre {{
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  background: #eef3f8;
  border-radius: 6px;
  padding: 10px;
  display: block;
}}
.grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
</style>
</head>
<body>
<main>
  <h1>{name}</h1>
  <div class="sub">OctoBrowse {version} uses the native engine identity for compatibility and lower fingerprinting risk.</div>
  <section class="grid">
    <div class="panel"><h2>Engine</h2><p>Chromium {chromium_version}</p></div>
    <div class="panel"><h2>Security patch base</h2><p>Chromium {security_patch}</p></div>
  </section>
  <section class="panel">
    <h2>HTTP User-Agent - {identity_mode}</h2>
    <code>{user_agent}</code>
  </section>
  <section class="grid">
    <div class="panel"><h2>Navigator</h2><pre id="nav"></pre></div>
    <div class="panel"><h2>User-Agent Client Hints</h2><pre id="hints"></pre></div>
  </section>
</main>
<script>
(async () => {{
  document.getElementById('nav').textContent = JSON.stringify({{
    appName: navigator.appName,
    appCodeName: navigator.appCodeName,
    userAgent: navigator.userAgent,
    vendor: navigator.vendor,
    platform: navigator.platform,
    octoBrowseAppVersion: {json.dumps(OCTO_BROWSER_VERSION)}
  }}, null, 2);
  let hints = null;
  if (navigator.userAgentData) {{
    hints = await navigator.userAgentData.getHighEntropyValues([
      'brands', 'fullVersionList', 'platform', 'platformVersion', 'architecture', 'bitness', 'uaFullVersion'
    ]);
  }}
  document.getElementById('hints').textContent = JSON.stringify(hints, null, 2);
}})();
</script>
</body>
</html>"""
        self.add_html_tab(identity_html, "Browser Identity", private=False, internal_page="identity")

    def open_browser_identity_test(self) -> None:
        self.add_tab(QUrl("https://www.whatismybrowser.com/"), "Identity Test", private=False)

    def populate_sidebars(self) -> None:
        for entry in self.history:
            self.history_sidebar.addItem(self._make_history_item(entry))
        for past_download in self.downloads_history[-20:]:
            file_path = str(past_download.get("file", ""))
            status = str(past_download.get("status", "complete")).title()
            item = QListWidgetItem(f"{status}: {Path(file_path).name}")
            item.setToolTip(file_path)
            item.setData(DOWNLOAD_PATH_ROLE, file_path)
            self.downloads_sidebar.addItem(item)
        for bookmark in self.bookmarks:
            self.bookmarks_sidebar.addItem(QListWidgetItem(bookmark))
        for url in self.reading_list:
            self.reading_sidebar.addItem(QListWidgetItem(url))
        for todo in self.todos:
            self.todo_sidebar.addItem(QListWidgetItem(todo))
        self.refresh_notes_sidebar()

    def current_browser(self) -> QWebEngineView | None:
        widget = self.tabs.currentWidget()
        return widget if isinstance(widget, QWebEngineView) else None

    def profile_for_tab(self, private: bool) -> QWebEngineProfile:
        if not private:
            return self.profile
        if self.private_profile is None:
            self.private_profile = QWebEngineProfile(self)
            if not self.private_profile.isOffTheRecord():
                raise RuntimeError("Private tabs require an off-the-record profile.")
            self.apply_browser_identity(self.private_profile)
            self.install_privacy_script(self.private_profile)
            self.apply_cookie_policy(self.private_profile)
            self.private_profile.downloadRequested.connect(
                lambda download: self.handle_download_requested(download, private=True)
            )
            self.private_request_interceptor = OctoRequestInterceptor(
                AD_BLOCK_LIST
            )
            self.private_request_interceptor.filter_rules = (
                self.request_interceptor.filter_rules
            )
            self.private_profile.setUrlRequestInterceptor(
                self.private_request_interceptor
            )
            self.apply_privacy_settings()
        return self.private_profile

    def request_interceptor_for_browser(
        self, browser: QWebEngineView | None = None
    ) -> OctoRequestInterceptor:
        target = browser or self.current_browser()
        if (
            target is not None
            and target.property("private")
            and self.private_request_interceptor is not None
        ):
            return self.private_request_interceptor
        return self.request_interceptor

    def site_content_for_browser(
        self, browser: QWebEngineView | None = None
    ) -> dict[str, dict[str, bool]]:
        """Return persistent or private-session content controls for a tab."""
        target = browser or self.current_browser()
        if target is not None and target.property("private"):
            return self.private_site_content
        return self.site_content

    def apply_browser_identity(self, profile: QWebEngineProfile) -> None:
        user_agent = self.settings.user_agent or self.native_user_agent
        self.default_user_agent = user_agent
        profile.setHttpUserAgent(user_agent)
        # Remove the v3.1 navigator spoof if a long-lived profile still has it.
        scripts = profile.scripts()
        try:
            for old_script in scripts.findScripts("OctoBrowserIdentity"):
                scripts.remove(old_script)
        except Exception:
            pass

    def install_privacy_script(self, profile: QWebEngineProfile) -> None:
        """Expose the DOM-level GPC signal alongside the Sec-GPC header."""
        scripts = profile.scripts()
        try:
            for old_script in scripts.findScripts("OctoGlobalPrivacyControl"):
                scripts.remove(old_script)
        except Exception:
            pass
        if not self.settings.gpc_enabled:
            return
        script = QWebEngineScript()
        script.setName("OctoGlobalPrivacyControl")
        script.setSourceCode(
            "try { Object.defineProperty(Navigator.prototype, 'globalPrivacyControl', "
            "{ get: () => true, configurable: true }); } catch (_error) {}"
        )
        script.setRunsOnSubFrames(True)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        try:
            script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        except AttributeError:
            script.setWorldId(0)
        scripts.insert(script)

    def apply_cookie_policy(self, profile: QWebEngineProfile) -> None:
        block_third_party = self.settings.block_third_party_cookies
        profile.cookieStore().setCookieFilter(
            lambda request, block=block_third_party: not (block and request.thirdParty)
        )

    def apply_privacy_settings(self) -> None:
        """Push the current privacy toggles into the always-installed interceptor."""
        interceptors = [self.request_interceptor]
        if self.private_request_interceptor is not None:
            interceptors.append(self.private_request_interceptor)
        for interceptor in interceptors:
            interceptor.ad_block_enabled = self.ad_block_enabled
            interceptor.https_only = self.settings.https_only
            interceptor.gpc_enabled = self.settings.gpc_enabled
            interceptor.dnt_enabled = self.settings.dnt_enabled
        self.install_privacy_script(self.profile)
        self.apply_cookie_policy(self.profile)
        if self.private_profile is not None:
            self.install_privacy_script(self.private_profile)
            self.apply_cookie_policy(self.private_profile)

    def reload_filter_lists(self) -> None:
        """Parse every cached filter list off the UI thread."""
        texts: list[str] = []
        if self.filter_list_dir.is_dir():
            for list_path in sorted(self.filter_list_dir.glob("*.txt")):
                try:
                    texts.append(list_path.read_text(encoding="utf-8", errors="replace"))
                except OSError:
                    continue
        if not texts:
            self.request_interceptor.filter_rules = None
            if self.private_request_interceptor is not None:
                self.private_request_interceptor.filter_rules = None
            self.refresh_cosmetic_filters()
            return
        worker = FilterParseWorker(texts, self)
        worker.parsed.connect(self.handle_filter_rules_parsed)
        worker.finished.connect(lambda worker=worker: self.cleanup_filter_worker(worker))
        self.filter_workers.append(worker)
        worker.start()

    def cleanup_filter_worker(self, worker: FilterParseWorker) -> None:
        if worker in self.filter_workers:
            self.filter_workers.remove(worker)

    def handle_filter_rules_parsed(self, rules: object) -> None:
        if not isinstance(rules, FilterRuleSet):
            return
        self.request_interceptor.filter_rules = rules
        if self.private_request_interceptor is not None:
            self.private_request_interceptor.filter_rules = rules
        self.refresh_cosmetic_filters()
        self.set_status(
            f"Filter lists loaded: {rules.rule_count} rules "
            f"({len(rules.blocked_domains)} domains, {rules.skipped_count} unsupported skipped)"
        )

    def load_filter_list_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Load Filter List", "", "Filter Lists (*.txt);;All Files (*)"
        )
        if not file_path:
            return
        source = Path(file_path)
        try:
            self.filter_list_dir.mkdir(parents=True, exist_ok=True)
            (self.filter_list_dir / source.name).write_text(
                source.read_text(encoding="utf-8", errors="replace"), encoding="utf-8"
            )
        except OSError as exc:
            QMessageBox.critical(self, "Filter List", f"Could not import filter list: {exc}")
            return
        self.reload_filter_lists()
        self.set_status(f"Imported filter list {source.name}")

    def update_easylist(self) -> None:
        self.set_status("Downloading EasyList...")
        self.start_api_worker("filterlist", EASYLIST_URL, as_json=False)

    def refresh_stale_filter_lists(self) -> None:
        """Re-download EasyList automatically when the cached copy is over a week old."""
        cache_path = self.filter_list_dir / "easylist.txt"
        try:
            if cache_path.exists() and time.time() - cache_path.stat().st_mtime > 7 * 86400:
                self.update_easylist()
        except OSError:
            pass

    def _wire_browser(self, browser: QWebEngineView) -> None:
        """Connections and engine settings shared by every tab."""
        self._view_sequence += 1
        browser.setProperty("view_id", self._view_sequence)
        browser.setProperty("last_active", time.time())
        browser.setProperty("background_since", 0.0)
        browser.setProperty("loading", False)
        browser.setProperty("load_progress", 0)
        browser.setProperty("load_ok", True)
        browser.setProperty("document_generation", 0)
        page = browser.page()
        settings = browser.settings()
        for attr_name, value in (
            ("FullScreenSupportEnabled", True),
            ("PdfViewerEnabled", True),
            ("PluginsEnabled", False),
            ("ScrollAnimatorEnabled", True),
        ):
            attr = getattr(QWebEngineSettings.WebAttribute, attr_name, None)
            if attr is not None:
                settings.setAttribute(attr, value)

        browser.urlChanged.connect(lambda new_url, browser=browser: self.update_url_bar(new_url, browser))
        browser.urlChanged.connect(lambda new_url, browser=browser: self.apply_site_content(browser, new_url))
        browser.urlChanged.connect(self.tabs.refresh_split)
        browser.loadStarted.connect(lambda browser=browser: self.on_load_started(browser))
        browser.loadProgress.connect(lambda progress, browser=browser: self.update_progress_bar(progress, browser))
        browser.loadFinished.connect(lambda ok, browser=browser: self.on_load_finished(browser, ok))
        browser.titleChanged.connect(lambda page_title, browser=browser: self.update_tab_title(browser, page_title))
        browser.iconChanged.connect(lambda _icon, browser=browser: self._update_tab_icon(browser))
        page.findTextFinished.connect(lambda result, browser=browser: self.find_toolbar.result(browser, result))
        self._update_tab_icon(browser)
        page.fullScreenRequested.connect(self.handle_fullscreen_request)
        page.renderProcessTerminated.connect(
            lambda status, _code, browser=browser: self.handle_render_crash(browser, status)
        )
        page.pdfPrintingFinished.connect(self.handle_pdf_printed)
        page.newWindowRequested.connect(
            lambda request, browser=browser: self.handle_new_window_request(
                browser, request
            )
        )
        if hasattr(page, "permissionRequested"):  # Qt 6.8+
            page.permissionRequested.connect(
                lambda permission, page=page: self.handle_permission_request(
                    page, permission
                )
            )
        elif hasattr(page, "featurePermissionRequested"):
            page.featurePermissionRequested.connect(
                lambda origin, feature, page=page: self.handle_feature_permission(page, origin, feature)
            )

    def handle_new_window_request(
        self, source_browser: QWebEngineView, request: Any
    ) -> None:
        """Open gesture-driven windows as tabs and block script-only popups."""
        if not request.isUserInitiated():
            blocked_for_tab = int(source_browser.property("blocked_popups") or 0) + 1
            source_browser.setProperty("blocked_popups", blocked_for_tab)
            self.set_status(
                f"Blocked {blocked_for_tab} automatic popup"
                f"{'s' if blocked_for_tab != 1 else ''} on this tab"
            )
            self.update_status_badges()
            return

        previous_index = self.tabs.currentIndex()
        is_private = bool(source_browser.property("private"))
        target = self.add_tab(
            QUrl("about:blank"), "New Tab", private=is_private
        )
        request.openIn(target.page())
        destination = getattr(request.destination(), "name", "")
        if destination == "InNewBackgroundTab" and previous_index >= 0:
            self.tabs.setCurrentIndex(previous_index)

    def add_tab(self, url: QUrl, title: str, private: bool | None = None) -> QWebEngineView:
        return self._add_web_tab(url, title, private, activate=True)

    def _add_web_tab(self, url: QUrl, title: str, private: bool | None, *, activate: bool) -> QWebEngineView:
        is_private = self.incognito_mode if private is None else private
        browser = BrowserView(self)
        browser.setProperty("private", is_private)
        browser.setProperty("pinned", False)
        browser.setProperty("generated_page", False)
        browser.setProperty("internal_page", "")
        browser.setPage(OctoWebPage(self, self.profile_for_tab(is_private), is_private, browser))

        display_title = f"Private - {title}" if is_private else title
        index = self.tabs.addTab(browser, display_title)
        if activate:
            self.tabs.setCurrentIndex(index)

        self._wire_browser(browser)
        if not activate:
            browser.setProperty("background_since", time.time())
        browser.load(url)
        self.update_status_badges()
        self.set_status("Opened private tab" if is_private else "Opened tab")
        return browser

    def restore_startup_tabs(self) -> None:
        restored = self.restore_saved_tabs()
        if not restored:
            self.open_dashboard()

    def restore_saved_tabs(self, _checked: bool = False) -> int:
        snapshot = normalize_session_snapshot(self.session_snapshot)
        first_index = self.tabs.count()
        restored = 0
        restored_views = {}
        selected_restored = 0
        source_active = int(snapshot.get("active_index", 0))
        for source_index, tab in enumerate(snapshot["tabs"]):
            url = str(tab.get("url", ""))
            if not url or self.is_internal_url(url):
                continue
            browser = self.add_tab(
                QUrl(url), str(tab.get("title") or "Restored"), private=False
            )
            restored_views[source_index] = browser
            browser.setProperty("pinned", bool(tab.get("pinned", False)))
            self.update_tab_title(browser, str(tab.get("title") or url))
            restored += 1
            if source_index <= source_active:
                selected_restored = restored - 1
        if restored:
            self.tabs.restore_layouts(snapshot["tabs"], restored_views)
            self.tabs.setCurrentIndex(first_index + selected_restored)
            self.set_status(f"Restored {restored} tab{'s' if restored != 1 else ''}")
        return restored

    def get_session_snapshot(self) -> dict[str, Any]:
        tabs, active_index = self._ordinary_tabs(workspace=False)
        return make_session_snapshot(tabs, active_index)

    def is_internal_url(self, url: str) -> bool:
        return classify_internal_url(url)

    def update_tab_title(self, browser: QWebEngineView, title: str) -> None:
        if self.shutting_down:
            return
        index = self.tabs.indexOf(browser)
        if index == -1:
            return
        cleaned = title.strip() or "New Tab"
        browser.setProperty("raw_title", cleaned)
        if browser.property("private"):
            cleaned = f"Private - {cleaned}"
        if browser.property("pinned"):
            cleaned = f"📌 {cleaned}"
        if len(cleaned) > 32:
            cleaned = f"{cleaned[:29]}..."
        self.tabs.setTabText(index, cleaned)
        self.tabs.setTabToolTip(index, browser.url().toString())
        if not browser.property("private"):
            self.update_history_title(browser.url().toString(), title)

    def _update_tab_icon(self, browser: QWebEngineView) -> None:
        if self.shutting_down:
            return
        index = self.tabs.indexOf(browser)
        if index < 0:
            return
        image = browser.icon()
        if browser.property("private"):
            image = icon("private", self.colors.accent)
        elif browser.property("generated_page"):
            image = self.windowIcon()
        elif image.isNull():
            image = icon("globe", self.colors.subtle)
        self.tabs.setTabIcon(index, image)

    def toggle_pin_current_tab(self) -> None:
        browser = self.current_browser()
        if browser is not None:
            self.toggle_tab_pin(browser)

    def toggle_tab_pin(self, browser: QWebEngineView) -> None:
        pinned = not bool(browser.property("pinned"))
        browser.setProperty("pinned", pinned)
        self.update_tab_title(browser, str(browser.property("raw_title") or browser.page().title()))
        if not browser.property("private"):
            self.save_settings()
        self.set_status("Pinned tab; automatic hibernation disabled" if pinned else "Unpinned tab")

    def close_tab(self, index: int) -> None:
        widget = self.tabs.widget(index)
        if widget is None:
            return
        if (
            isinstance(widget, QWebEngineView)
            and not widget.property("private")
            and not widget.property("ephemeral_path")
        ):
            url = widget.url().toString()
            if not self.is_internal_url(url):
                self.closed_tabs.append({
                    "url": url, "title": widget.property("raw_title") or widget.page().title() or url,
                    "position": index, "pinned": bool(widget.property("pinned")),
                    "muted": widget.page().isAudioMuted(), "zoom": widget.zoomFactor(),
                })
                self.closed_tabs = self.closed_tabs[-20:]
        if isinstance(widget, QWebEngineView):
            self.cleanup_browser_ephemeral(widget)
        if self.tabs.count() > 1:
            self.tabs.removeTab(index)
            if widget is not None:
                widget.deleteLater()
        elif self.tabs.count() == 1:
            widget = self.tabs.widget(index)
            self.tabs.removeTab(index)
            if widget is not None:
                widget.deleteLater()
            self.open_dashboard()
        self.save_settings()
        self.update_status_badges()

    def cleanup_browser_ephemeral(self, browser: QWebEngineView) -> None:
        path = str(browser.property("ephemeral_path") or "")
        if path:
            browser.setProperty("ephemeral_path", "")
            self.cleanup_ephemeral_path(path)

    def cleanup_ephemeral_path(self, path: str | Path) -> None:
        candidate = Path(path)
        try:
            candidate.unlink(missing_ok=True)
        except OSError:
            # Windows media and WebEngine processes can briefly hold generated
            # files open. Keep tracking the path so shutdown can retry instead
            # of silently forgetting sensitive speech/screenshot artifacts.
            self.ephemeral_paths.add(candidate)
            return
        self.ephemeral_paths.discard(candidate)

    def reopen_closed_tab(self, _checked: bool = False, *, entry: dict[str, Any] | None = None) -> None:
        if not self.closed_tabs:
            self.set_status("No closed tabs")
            return
        if entry is None:
            index = len(self.closed_tabs) - 1
        else:
            index = next((i for i, candidate in enumerate(self.closed_tabs) if candidate is entry), -1)
            if index == -1:
                self.set_status("That tab is no longer in recently closed tabs.")
                return
        tab = self.closed_tabs.pop(index)
        title = tab.get("title", "Reopened")
        view = self.add_tab(QUrl(tab["url"]), title, private=False)
        view.setProperty("pinned", tab.get("pinned", False))
        view.page().setAudioMuted(tab.get("muted", False))
        view.setZoomFactor(tab.get("zoom", 1.0))
        self.update_tab_title(view, title)
        target = min(self.tabs.count() - 1, tab.get("position", self.tabs.count() - 1))
        self.tabs.tabBar().moveTab(self.tabs.indexOf(view), target)
        self.update_status_badges()
        self.set_status("Reopened closed tab")

    def on_tab_changed(self, _index: int) -> None:
        self._tab_generation += 1
        browser = self.current_browser()
        self.reader_bar.sync(browser)
        self._notify_board_navigation()
        if not browser:
            return
        now = time.time()
        previous = self._active_browser
        if previous is not None and previous is not browser and previous is not self._visible_companion:
            previous.setProperty("background_since", now)
        self._active_browser = browser
        self.wake_browser(browser)
        self.find_toolbar.sync(browser)
        if browser.property("internal_page") == "dashboard":
            QTimer.singleShot(0, self.refresh_current_dashboard)
        self.url_bar.setText(browser.url().toString())
        self.update_security_badge(browser.url(), browser)
        progress = int(browser.property("load_progress") or 0)
        loading = bool(browser.property("loading"))
        self.progress_bar.setValue(progress)
        self.progress_bar.setVisible(loading)
        self.update_status_badges()
        if loading:
            self.set_status(f"Loading… {progress}%")
        elif not bool(browser.property("load_ok")):
            self.set_status("Page failed to load — reload to retry")
        else:
            self.set_status("Ready")

    def open_private_tab(self) -> None:
        self.add_tab(QUrl(self.settings.homepage), "Private", private=True)

    def toggle_incognito_mode(self) -> None:
        self.incognito_mode = not self.incognito_mode
        if self.incognito_mode:
            self.open_private_tab()
            QMessageBox.information(
                self,
                "Private Mode",
                "Private mode is enabled for new tabs. Existing standard tabs keep their normal profile.",
            )
        else:
            QMessageBox.information(self, "Private Mode", "Private mode is disabled for new tabs.")

    def navigate_back(self) -> None:
        browser = self.current_browser()
        if browser:
            browser.back()

    def navigate_forward(self) -> None:
        browser = self.current_browser()
        if browser:
            browser.forward()

    def refresh_page(self) -> None:
        browser = self.current_browser()
        if browser:
            if browser.property("generated_page"):
                rebuild = {
                    "dashboard": self.open_dashboard,
                    "tabs": self.open_tab_overview,
                    "features": self.open_feature_audit,
                    "identity": self.open_browser_identity_page,
                }.get(browser.property("internal_page"))
                if rebuild:
                    rebuild()
                    return
            browser.reload()
            self.set_status("Reloading")

    def go_home(self) -> None:
        browser = self.current_browser()
        if browser:
            browser.setProperty("generated_page", False)
            browser.setProperty("internal_page", "")
            browser.setUrl(self.build_url(self.settings.homepage))

    def navigate_to_url(self) -> None:
        url_text = self.url_bar.text().strip()
        if not url_text:
            return
        if self.handle_octo_command(url_text):
            return
        browser = self.current_browser()
        if browser:
            browser.setProperty("generated_page", False)
            browser.setProperty("internal_page", "")
            browser.setUrl(self.build_url(url_text))
            self.set_status("Navigating")

    def focus_address(self) -> None:
        self.url_bar.setFocus()
        self.url_bar.selectAll()

    def handle_octo_command(self, url_text: str) -> bool:
        command = url_text.strip().lower()
        if not command.startswith("octo:"):
            return False
        target = command.split(":", 1)[1].strip()
        actions = {
            "dashboard": self.open_dashboard,
            "home": self.go_home,
            "identity": self.open_browser_identity_page,
            "tabs": self.open_tab_overview,
            "switch": self.open_tab_switcher,
            "split": self.toggle_split_view,
            "findtabs": self.open_tab_search,
            "features": self.open_feature_audit,
            "audit": self.open_feature_audit,
            "library": self.open_library_search,
            "saved": self.open_saved_pages,
            "backups": self.open_page_backups,
            "commands": self.open_command_palette,
            "privacy": self.show_privacy_report,
            "search": self.open_library_search,
            "workspaces": self.open_workspace_manager,
            "workspace": self.open_workspace_manager,
            "downloads": lambda: self.toggle_panel(self.downloads_sidebar),
            "history": lambda: self.toggle_panel(self.history_sidebar),
            "bookmarks": self.toggle_bookmarks,
            "reading": lambda: self.toggle_panel(self.reading_sidebar),
            "todos": lambda: self.toggle_panel(self.todo_sidebar),
            "tasks": lambda: self.toggle_panel(self.todo_sidebar),
            "notes": lambda: self.toggle_panel(self.notes_sidebar),
            "boards": lambda: self.open_panel(self.board_panel),
            "permissions": self.open_site_permissions,
            "extensions": self.open_extension_inspector,
            "plugins": self.open_plugin_manager,
            "settings": self.open_settings,
        }
        action = actions.get(target)
        if action is None:
            self.set_status(f"Unknown Octo command: {target}")
            return True
        action()
        return True

    def toggle_find_bar(self) -> None:
        self.find_toolbar.toggle()

    def find_in_page(self) -> None:
        self.find_toolbar.search()

    def find_previous(self) -> None:
        self.find_toolbar.search(backward=True)

    def build_url(self, url_text: str) -> QUrl:
        lowered = url_text.lower()
        bang_url = self.build_bang_url(url_text)
        if bang_url is not None:
            return bang_url
        if lowered.startswith(("http://", "https://", "file://")):
            return QUrl(url_text)
        if " " not in url_text and ("." in url_text or ":" in url_text or lowered == "localhost"):
            candidate = QUrl.fromUserInput(url_text)
            if candidate.isValid():
                return candidate
        template = SEARCH_ENGINES.get(self.settings.search_engine, SEARCH_ENGINES[DEFAULT_SEARCH_ENGINE])
        return QUrl(template.format(query=quote_plus(url_text)))

    def build_bang_url(self, url_text: str) -> QUrl | None:
        bangs = {
            "!ddg": "https://duckduckgo.com/?q={query}",
            "!yt": "https://www.youtube.com/results?search_query={query}",
            "!gh": "https://github.com/search?q={query}",
            "!w": "https://en.wikipedia.org/w/index.php?search={query}",
            "!maps": "https://www.google.com/maps/search/{query}",
            "!news": "https://news.google.com/search?q={query}",
            "!pypi": "https://pypi.org/search/?q={query}",
            "!mdn": "https://developer.mozilla.org/en-US/search?q={query}",
        }
        command, _, query = url_text.partition(" ")
        command = command.lower()
        if command not in bangs:
            return None
        return QUrl(bangs[command].format(query=quote_plus(query.strip())))

    def add_html_tab(
        self,
        html_text: str,
        title: str,
        private: bool = False,
        internal_page: str | None = None,
        *,
        reader: ReaderSession | None = None,
    ) -> None:
        if internal_page:
            for index in range(self.tabs.count()):
                existing = self.tabs.widget(index)
                if isinstance(existing, QWebEngineView) and existing.property("internal_page") == internal_page:
                    existing.setProperty("generated_page", True)
                    existing.setProperty("generated_navigation_pending", True)
                    existing.setProperty("loading", True)
                    existing.setProperty("load_progress", 0)
                    self.tabs.setTabText(index, title)
                    self.tabs.setCurrentIndex(index)
                    existing.setHtml(html_text, QUrl("https://octobrowse.local/"))
                    return
        browser = BrowserView(self)
        browser.setProperty("private", private)
        browser.setProperty("pinned", False)
        browser.setProperty("generated_page", True)
        browser.setProperty("generated_navigation_pending", True)
        browser.setProperty("internal_page", internal_page or "")
        if reader is not None:
            browser.setProperty("reader", reader)
        browser.setPage(OctoWebPage(self, self.profile_for_tab(private), private, browser))
        index = self.tabs.addTab(browser, title)
        self.tabs.setCurrentIndex(index)
        self._wire_browser(browser)
        browser.setProperty("loading", True)
        browser.setHtml(html_text, QUrl("https://octobrowse.local/"))
        self.update_status_badges()

    def open_dashboard(self) -> None:
        # Overlapping setHtml calls can leave the second document at its
        # underlying data: URL. Let the pending load finish with its genuine
        # base URL, then refresh_current_dashboard will pick up changed data.
        for index in range(self.tabs.count()):
            existing = self.tabs.widget(index)
            if (
                existing.property("internal_page") == "dashboard"
                and existing.property("generated_navigation_pending")
            ):
                self.tabs.setCurrentIndex(index)
                return
        content = self.build_dashboard_html()
        self._dashboard_digest = hashlib.sha256(content.encode()).hexdigest()
        self.add_html_tab(content, "Dashboard", private=False, internal_page="dashboard")

    def build_dashboard_html(self) -> str:
        try:
            saved = self.saved_pages.usage().sources
        except STORAGE_ERRORS:
            saved = None
        web_tabs = {
            view for i in range(self.tabs.count()) if (view := self.tabs.widget(i)) is not None
            and not view.property("private") and not view.property("generated_page")
            and view.url().scheme() in ("http", "https") and not self.is_internal_url(view.url().toString())
        }
        data = Dashboard(
            history=self.history, bookmarks=self.bookmarks, workspaces=len(self.workspaces),
            notes=len(self.notes), tasks=len(self.todos), reading=len(self.reading_list), saved=saved,
            tabs=len(normalize_session_snapshot(self.session_snapshot)["tabs"]),
            blocked=self.request_interceptor.total_blocked(), downloads=len(self.downloads),
            weather=self.weather_widget.text(), features=sum(map(len, self.feature_catalog().values())),
            version=OCTO_BROWSER_VERSION, chromium=qWebEngineChromiumVersion(),
            open_web_tabs=len(web_tabs), split_pairs=sum(self.tabs.partner(v) in web_tabs for v in web_tabs) // 2,
            board=self.settings.boards.current.name, cards=len(self.settings.boards.current.cards),
        )
        return render_dashboard(data, self.colors, dark=self.dark_mode)

    def refresh_current_dashboard(self) -> None:
        if self.shutting_down:
            return
        browser = self.current_browser()
        if (
            browser is not None and browser.property("internal_page") == "dashboard"
            and browser.property("generated_page") and not browser.property("loading")
        ):
            content = self.build_dashboard_html()
            if hashlib.sha256(content.encode()).hexdigest() != self._dashboard_digest:
                self.open_dashboard()

    def extract_readable_page(
        self,
        browser: QWebEngineView,
        callback: Any,
    ) -> None:
        """Extract bounded article text from the current, unchanged document."""

        try:
            source_page = browser.page()
            source_url = research_url(browser.url())
            tab_index = self.tabs.indexOf(browser)
            fallback_title = (
                source_page.title()
                or (self.tabs.tabText(tab_index) if tab_index >= 0 else "")
                or source_url
            )
            source_generation = int(
                browser.property("document_generation") or 0
            )
        except RuntimeError:
            return

        def document_is_current() -> bool:
            try:
                return (
                    self.tabs.indexOf(browser) >= 0
                    and browser.page() is source_page
                    and research_url(browser.url()) == source_url
                    and int(browser.property("document_generation") or 0)
                    == source_generation
                )
            except RuntimeError:
                return False

        def deliver(value: Any) -> None:
            if not document_is_current():
                try:
                    self.set_status("Page changed; content action cancelled")
                except RuntimeError:
                    pass
                return
            readable = normalize_readable_page(
                value,
                fallback_title=fallback_title,
                source_url=source_url,
            )
            callback(readable)

        try:
            source_page.runJavaScript(
                READABLE_PAGE_SCRIPT,
                QWebEngineScript.ScriptWorldId.ApplicationWorld.value,
                deliver,
            )
        except RuntimeError:
            return

    def open_saved_pages(self, _checked: bool = False, *, copy_id: int | None = None, query: str = "") -> None:
        dialog = SavedPagesDialog(self, copy_id=copy_id, query=query)
        dialog.exec()
        if dialog.changed:
            self.set_status("Updated Saved Pages")
            self.refresh_current_dashboard()
        dialog.deleteLater()

    def open_phrase_timeline(self) -> None:
        from octobrowse_ui.phrase_timeline import show_timeline

        show_timeline(self)

    def open_number_trails(self) -> None:
        from octobrowse_ui.number_trails import show_numbers

        show_numbers(self)

    def open_revision_map(self) -> None:
        from octobrowse_ui.revision_map import show_revisions

        show_revisions(self)

    def open_page_backups(self) -> bool:
        dialog = BackupDialog(self)
        dialog.exec()
        changed = dialog.changed
        dialog.deleteLater()
        if changed:
            self.set_status("Updated Saved Pages")
            self.refresh_current_dashboard()
        return changed

    def open_research_backup(self) -> None:
        from octobrowse_ui.research_backup import ResearchBackupDialog

        dialog = ResearchBackupDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def save_page_text(self) -> None:
        """Review an explicit, document-bound extraction before any disk write."""
        browser = self.current_browser()
        if browser is None:
            return
        page = browser.page()
        url = research_url(browser.url())
        generation = browser.property("document_generation")
        tab_generation = self._tab_generation

        def eligible() -> bool:
            try:
                return (
                    not self.shutting_down
                    and self._tab_generation == tab_generation
                    and self.current_browser() is browser
                    and self.tabs.indexOf(browser) >= 0
                    and browser.page() is page
                    and page.profile() is self.profile
                    and not page.profile().isOffTheRecord()
                    and browser.property("private") is False
                    and not browser.property("generated_page")
                    and not browser.property("ephemeral_path")
                    and not browser.property("loading")
                    and browser.property("load_ok") is True
                    and browser.property("document_generation") == generation
                    and research_url(browser.url()) == url
                )
            except RuntimeError:
                return False

        if not eligible():
            self.set_status("Save page text requires a fully loaded standard web page.")
            return
        try:
            source_key(url)
        except ValueError as exc:
            self.set_status(str(exc))
            return

        def review(readable: ReadablePage) -> None:
            if not eligible() or readable.url != url:
                self.set_status("Page changed. Save cancelled.")
                return
            try:
                candidate = prepare_copy(readable, private=browser.property("private"))
                previous = self.saved_pages.latest(url)
                dialog = ReviewPageDialog(self, candidate, previous)
                accepted = dialog.exec() == QDialog.DialogCode.Accepted
                dialog.deleteLater()
                if not accepted:
                    self.set_status("Save cancelled")
                    return
                # A redirect or reload could occur inside the modal event loop.
                if not eligible():
                    self.set_status("Page changed. Save cancelled.")
                    return
                if dialog.unchanged and previous:
                    self.open_saved_pages(copy_id=previous.id)
                    return
                _saved, created = self.saved_pages.save(candidate, private=browser.property("private"))
                self.set_status("Page text saved. Open Saved Pages with Ctrl+Shift+Y." if created else "Already saved")
            except STORAGE_ERRORS as exc:
                QMessageBox.warning(self, "Could not save page text", str(exc))

        self.set_status("Preparing readable text for review…")
        self.extract_readable_page(browser, review)

    def open_reader_view(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        private = bool(browser.property("private"))
        self.set_status("Extracting article content...")
        self.extract_readable_page(
            browser,
            lambda readable, private=private: self.show_reader_tab(
                readable,
                private,
            ),
        )

    def show_reader_tab(self, readable: ReadablePage, private: bool, *, saved: str = "") -> None:
        cleaned = self.clean_page_text(readable.text)
        if not cleaned:
            QMessageBox.information(self, "Reader View", "There is no readable text on this page.")
            return
        style = self.settings.reader_style
        document = render_reader(readable, cleaned, style, dark=self.dark_mode, saved=saved)
        tab_title = f"Reader - {readable.title}" if readable.title else "Reader View"
        self.add_html_tab(
            document.html, tab_title[:80], private=private,
            reader=ReaderSession(
                document.passages, style, readable.url if not private and web_key(readable.url) else "",
                readable.title, saved,
            ),
        )
        if saved:
            status = "Reader View opened a saved copy offline"
        elif readable.method.startswith("semantic:"):
            status = "Reader View opened with article-focused text"
        else:
            status = "Reader View opened with full-page fallback text"
        if document.shortened:
            status += f" · safely rendered {document.words} words within Qt limits"
        self.set_status(status)

    def show_page_insights(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        url = browser.url().toString()
        blocked = self.request_interceptor_for_browser(browser).total_blocked()
        self.set_status("Extracting article insights...")
        self.extract_readable_page(
            browser,
            lambda readable, url=url, blocked=blocked: self.display_page_insights(
                readable,
                url,
                blocked,
            )
        )

    def display_page_insights(
        self,
        readable: ReadablePage,
        url: str,
        blocked: int = 0,
    ) -> None:
        cleaned = self.clean_page_text(readable.text)
        words = cleaned.split()
        minutes = max(1, round(len(words) / 220)) if words else 0
        keywords = ", ".join(self.extract_keywords(cleaned, limit=10)) or "None"
        extraction = (
            "Article-focused"
            if readable.method.startswith("semantic:")
            else "Full-page fallback"
        )
        lines = [
            f"URL: {url}",
            f"Content mode: {extraction}",
            f"Words: {len(words)}",
            f"Estimated read time: {minutes} min",
            f"Top terms: {keywords}",
            f"Ad-blocked requests for this profile: {blocked}",
        ]
        QMessageBox.information(self, "Page Insights", "\n".join(lines))

    def clean_page_text(self, text: str) -> str:
        return normalize_plain_text(text)

    def extract_keywords(self, text: str, limit: int = 8) -> list[str]:
        return keywords(text, limit)

    def update_url_bar(self, url: QUrl, browser: QWebEngineView) -> None:
        if self.shutting_down:
            return
        text = url.toString()
        if (
            not is_trusted_internal_url(text)
            and not browser.property("generated_navigation_pending")
        ):
            browser.setProperty("generated_page", False)
            browser.setProperty("internal_page", "")
        if not browser.property("private") and not self.is_internal_url(text):
            self.add_to_history(text)
        if browser != self.current_browser():
            return
        self._notify_board_navigation()
        browser.setProperty("last_active", time.time())
        self.url_bar.setText(text)
        self.update_security_badge(url, browser)
        self.update_status_badges()

    def update_security_badge(
        self, url: QUrl, browser: QWebEngineView | None = None
    ) -> None:
        if not hasattr(self, "security_badge"):
            return
        target = browser or self.current_browser()
        scheme = url.scheme().lower()
        if target is not None and target.property("sample_source") == url.toString():
            self.security_badge.setText("Sample")
            self.security_badge.setToolTip("Local sample document in a temporary profile")
        elif (
            target is not None
            and target.property("generated_page")
            and is_trusted_internal_url(url.toString())
        ):
            self.security_badge.setText("Octo")
            self.security_badge.setToolTip(
                "Trusted OctoBrowse page - open Site Trust Center"
            )
        elif scheme == "https":
            self.security_badge.setText("\U0001F512")
            self.security_badge.setToolTip(
                "HTTPS encrypted - open Site Trust Center"
            )
        elif scheme == "http":
            self.security_badge.setText("HTTP")
            self.security_badge.setToolTip(
                "Connection is not encrypted - open Site Trust Center"
            )
        elif scheme in {"about", "data", "file"}:
            self.security_badge.setText("Local")
            self.security_badge.setToolTip(
                "Local or embedded content; not a trusted OctoBrowse page"
            )
        elif scheme == "chrome-extension":
            self.security_badge.setText("Ext")
            self.security_badge.setToolTip("Installed browser extension page")
        else:
            self.security_badge.setText(scheme or "?")
            self.security_badge.setToolTip(
                f"Scheme: {scheme or 'unknown'} - open Site Trust Center"
            )

    def _make_history_item(self, entry: dict[str, Any]) -> QListWidgetItem:
        title = str(entry.get("title") or "").strip()
        url = str(entry.get("url") or "")
        item = QListWidgetItem(f"{title}  -  {url}" if title else url)
        item.setData(Qt.ItemDataRole.UserRole, url)
        item.setToolTip(url)
        self._history_items[url] = item
        return item

    def _history_sidebar_item(self, url: str) -> QListWidgetItem | None:
        return self._history_items.get(url)

    def _drop_history_item(self, url: str) -> None:
        """Remove a row and its index entry.

        The dict holds a reference to the QListWidgetItem, so forgetting to
        drop it here would keep rows alive after takeItem hands ownership back.
        """
        item = self._history_items.pop(url, None)
        if item is not None:
            row = self.history_sidebar.row(item)
            if row >= 0:
                self.history_sidebar.takeItem(row)

    @staticmethod
    def _frecency(entry: dict[str, Any], now: float) -> float:
        """Compatibility shim; the ranking itself lives in octobrowse.frecency."""
        return frecency(entry, now)

    def add_to_history(self, url: str) -> None:
        if self.is_internal_url(url):
            return
        now = time.time()
        entry = self._history_index.get(url)
        if entry is not None:
            entry["visits"] = int(entry.get("visits") or 0) + 1
            entry["last_visit"] = now
            item = self._history_sidebar_item(url)
            if item is not None:
                title = str(entry.get("title") or "").strip()
                item.setText(f"{title}  -  {url}" if title else url)
        else:
            entry = {"url": url, "title": "", "visits": 1, "last_visit": now}
            self.history.append(entry)
            self._history_index[url] = entry
            if len(self.history) > MAX_HISTORY_ITEMS:
                for removed in self.history[: len(self.history) - MAX_HISTORY_ITEMS]:
                    self._history_index.pop(removed["url"], None)
                    self._drop_history_item(removed["url"])
                self.history = self.history[-MAX_HISTORY_ITEMS:]
            self.history_sidebar.addItem(self._make_history_item(entry))
        self.history_db.record_visit(url, now)
        self.refresh_address_suggestions()

    def update_history_title(self, url: str, title: str) -> None:
        entry = self._history_index.get(url)
        title = title.strip()
        if entry is None or not title or entry.get("title") == title:
            return
        entry["title"] = title
        self.history_db.set_title(url, title)
        item = self._history_sidebar_item(url)
        if item is not None:
            item.setText(f"{title}  -  {url}")

    def load_history_url(self, item: QListWidgetItem) -> None:
        url = item.data(Qt.ItemDataRole.UserRole) or item.text()
        self.url_bar.setText(str(url))
        self.navigate_to_url()

    def clear_history(self) -> None:
        self.history.clear()
        self.closed_tabs = []
        self._history_index.clear()
        self._history_items.clear()
        self.history_sidebar.clear()
        self.history_db.clear()
        self.rebuild_library_index()
        self.refresh_address_suggestions()
        QMessageBox.information(self, "History Cleared", "Browsing history has been cleared.")

    def clear_browser_data(self) -> None:
        answer = QMessageBox.question(
            self,
            "Clear Browser Data",
            "Clear browsing history, cookies, HTTP cache, visited-link state, saved site "
            "permissions, per-site controls, and active-tab web storage?\n\n"
            "Bookmarks, notes, Saved Pages, workspaces, and downloaded files are kept. "
            "Remove saved text separately under Data > Saved Pages.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.history.clear()
        self.closed_tabs = []
        self._history_index.clear()
        self._history_items.clear()
        self.history_sidebar.clear()
        self.history_db.clear()
        self.rebuild_library_index()
        profiles = [self.profile]
        if self.private_profile is not None:
            profiles.append(self.private_profile)
        for profile in profiles:
            profile.clearHttpCache()
            profile.cookieStore().deleteAllCookies()
            profile.clearAllVisitedLinks()
            try:
                for permission in profile.listAllPermissions():
                    permission.reset()
            except Exception:
                pass
        clear_storage = """
            try { localStorage.clear(); } catch (_error) {}
            try { sessionStorage.clear(); } catch (_error) {}
            try {
              if (indexedDB.databases) {
                indexedDB.databases().then(items => items.forEach(item => item.name && indexedDB.deleteDatabase(item.name)));
              }
            } catch (_error) {}
        """
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if isinstance(widget, QWebEngineView):
                widget.page().runJavaScript(clear_storage)
        self.site_permissions.clear()
        self.site_content.clear()
        self.private_site_content.clear()
        self.request_interceptor.reset_stats()
        if self.private_request_interceptor is not None:
            self.private_request_interceptor.reset_stats()
        self.save_settings()
        self._rebuild_address_suggestions()
        QMessageBox.information(
            self,
            "Browser Data",
            "History, cookies, cache, site permissions, active-site storage, and privacy stats were cleared.",
        )

    def update_progress_bar(self, progress: int, browser: QWebEngineView) -> None:
        if self.shutting_down:
            return
        browser.setProperty("load_progress", progress)
        if browser == self.current_browser():
            self.progress_bar.setValue(progress)
            self.progress_bar.setVisible(progress < 100)

    def on_load_started(self, browser: QWebEngineView) -> None:
        if self.shutting_down:
            return
        if browser.property("sample_ready"):
            browser.setProperty("sample_source", None)
            browser.setProperty("sample_ready", None)
        self.reader_bar.leave(browser)
        browser.setProperty("loading", True)
        browser.setProperty("load_progress", 0)
        browser.setProperty(
            "document_generation",
            int(browser.property("document_generation") or 0) + 1,
        )
        if browser == self.current_browser():
            self._notify_board_navigation()
            self.progress_bar.setValue(0)
            self.progress_bar.show()
            self.set_status("Loading…")

    def on_load_finished(self, browser: QWebEngineView, ok: bool = True) -> None:
        if self.shutting_down:
            return
        command = bool(browser.property("internal_command"))
        browser.setProperty("internal_command", False)
        if command and browser.property("generated_page") and is_trusted_internal_url(browser.url().toString()):
            ok = True
        browser.setProperty("loading", False)
        browser.setProperty("load_progress", 100 if ok else int(browser.property("load_progress") or 0))
        browser.setProperty("load_ok", bool(ok))
        if browser.property("sample_source") == browser.url().toString():
            browser.setProperty("sample_ready", True)
        if browser.property("generated_page") and not is_trusted_internal_url(
            browser.url().toString()
        ):
            browser.setProperty("generated_page", False)
            browser.setProperty("internal_page", "")
        browser.setProperty("generated_navigation_pending", False)
        if ok and browser.property("reader") is not None:
            self.reader_bar.loaded(browser)
        self._update_tab_icon(browser)
        if browser == self.current_browser():
            self.reader_bar.sync(browser)
            self.update_security_badge(browser.url(), browser)
            self.progress_bar.hide()
            if not command or self.status_state.text().startswith("Loading"):
                self.set_status("Ready" if ok else "Page failed to load — reload to retry")
            self.update_status_badges()
            if ok and browser.property("find_open") and self.find_bar.text():
                self.find_toolbar.search()
        if self.dark_mode:
            self.apply_dark_mode(browser)
        if ok and browser.property("internal_page") == "dashboard":
            QTimer.singleShot(0, self.refresh_current_dashboard)
        self.inject_cosmetic_filters(browser)
        if browser == self.current_browser():
            self._notify_board_navigation()

    def inject_cosmetic_filters(self, browser: QWebEngineView) -> None:
        """Apply element-hiding rules from loaded filter lists to the page."""
        rules = self.request_interceptor.filter_rules
        url = browser.url()
        if self.is_internal_url(url.toString()):
            return
        css = rules.cosmetic_css_for(url.host().lower()) if self.ad_block_enabled and rules else ""
        script = f"""
(() => {{
  const id = "octo-cosmetic-style";
  let style = document.getElementById(id);
  const css = {json.dumps(css)};
  if (!css) {{
    if (style) style.remove();
    return;
  }}
  if (!style) {{
    style = document.createElement("style");
    style.id = id;
    (document.head || document.documentElement).appendChild(style);
  }}
  style.textContent = css;
}})();
"""
        browser.page().runJavaScript(script, QWebEngineScript.ScriptWorldId.ApplicationWorld.value)

    def refresh_cosmetic_filters(self) -> None:
        """Apply subscription changes and exceptions to already loaded tabs."""
        for index in range(self.tabs.count()):
            browser = self.tabs.widget(index)
            if isinstance(browser, QWebEngineView):
                self.inject_cosmetic_filters(browser)

    def toggle_dark_mode(self) -> None:
        self.set_theme("default" if self.dark_mode else "dark")

    def apply_dark_mode(self, browser: QWebEngineView) -> None:
        # Prefer Chromium's auto-darkening (Qt 6.7+): it inverts intelligently
        # and respects pages that already declare a dark color scheme.
        force_dark = getattr(QWebEngineSettings.WebAttribute, "ForceDarkMode", None)
        if reader_session(browser) is not None:
            if force_dark is not None:
                browser.settings().setAttribute(force_dark, False)
            self.reader_bar.theme(browser)
            return
        if force_dark is not None:
            dashboard = browser.property("internal_page") == "dashboard"
            browser.settings().setAttribute(force_dark, self.dark_mode and not dashboard)
            return
        css = """
            html, body {
                background-color: #121212 !important;
                color: #e0e0e0 !important;
            }
            a { color: #8ab4f8 !important; }
            header, footer, nav, aside, section, main {
                background-color: #1f1f1f !important;
                color: #e0e0e0 !important;
            }
        """ if self.dark_mode else ""
        js = f"""
            (function() {{
                var style = document.getElementById('octobrowse-dark-mode-style');
                if (!style) {{
                    style = document.createElement('style');
                    style.id = 'octobrowse-dark-mode-style';
                    document.head.appendChild(style);
                }}
                style.textContent = `{css}`;
            }})();
        """
        browser.page().runJavaScript(js)

    def set_theme(self, theme: str, persist: bool = True) -> None:
        if theme == "custom":
            if not persist and self.settings.custom_theme:
                self.apply_custom_theme(QColor(self.settings.custom_theme))
            elif persist:
                self.create_custom_theme()
            elif self.settings.custom_theme:
                self.apply_custom_theme(QColor(self.settings.custom_theme))
            else:
                self.set_theme("default", persist=False)
            return

        self.settings.theme = theme if theme in {"default", "dark", "blue"} else "default"
        self.dark_mode = self.settings.theme == "dark"
        if self.settings.theme == "dark":
            self.window_theme_stylesheet = "QMainWindow { background-color: #121212; color: #e0e0e0; }"
        elif self.settings.theme == "blue":
            self.window_theme_stylesheet = "QMainWindow { background-color: #e6f3ff; color: #202124; }"
        else:
            self.window_theme_stylesheet = ""
        if hasattr(self, "_icon_actions"):
            self.apply_browser_chrome_style()
        else:
            self.refresh_app_stylesheet()

        for index in range(self.tabs.count()):
            browser = self.tabs.widget(index)
            if isinstance(browser, QWebEngineView):
                self.apply_dark_mode(browser)
        if persist:
            self.save_settings()

    def create_custom_theme(self) -> None:
        color = QColorDialog.getColor(QColor(self.settings.custom_theme or "#ffffff"), self)
        if not color.isValid():
            return
        self.apply_custom_theme(color)
        self.save_settings()

    def apply_custom_theme(self, color: QColor) -> None:
        self.settings.theme = "custom"
        self.settings.custom_theme = color.name()
        self.dark_mode = color.lightness() < 128
        foreground = "#f7f7f7" if self.dark_mode else "#202124"
        self.window_theme_stylesheet = (
            f"QMainWindow {{ background-color: {self.settings.custom_theme}; color: {foreground}; }}"
        )
        if hasattr(self, "_icon_actions"):
            self.apply_browser_chrome_style()
        else:
            self.refresh_app_stylesheet()
        for index in range(self.tabs.count()):
            browser = self.tabs.widget(index)
            if isinstance(browser, QWebEngineView):
                self.apply_dark_mode(browser)

    def upscale_page(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        upscaled_path = ""
        try:
            screenshot = browser.grab()
            if screenshot.isNull():
                raise ValueError("Screenshot capture failed.")
            upscaled = screenshot.scaled(
                screenshot.width() * 2,
                screenshot.height() * 2,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as temp_file:
                upscaled_path = temp_file.name
            if not upscaled.save(upscaled_path, "PNG"):
                raise OSError("Could not save the upscaled preview.")
            preview = self.add_tab(
                QUrl.fromLocalFile(upscaled_path),
                "Upscaled Preview",
                private=bool(browser.property("private")),
            )
            preview.setProperty("ephemeral_path", upscaled_path)
            self.ephemeral_paths.add(Path(upscaled_path))
        except Exception as exc:
            if upscaled_path:
                self.cleanup_ephemeral_path(upscaled_path)
            QMessageBox.critical(self, "Upscale Page", f"Failed to upscale: {exc}")

    def save_screenshot(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        default_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation) or str(Path.home())
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Screenshot",
            str(Path(default_dir) / "octobrowse-screenshot.png"),
            "PNG Images (*.png)",
        )
        if not file_path:
            return
        if browser.grab().save(file_path):
            self.set_status(f"Saved screenshot: {Path(file_path).name}")
        else:
            QMessageBox.critical(self, "Save Screenshot", "Could not save the screenshot.")

    def zoom_in(self) -> None:
        browser = self.current_browser()
        if browser:
            browser.setZoomFactor(min(browser.zoomFactor() + 0.1, 3.0))
            self.update_status_badges()

    def zoom_out(self) -> None:
        browser = self.current_browser()
        if browser:
            browser.setZoomFactor(max(browser.zoomFactor() - 0.1, 0.25))
            self.update_status_badges()

    def read_aloud(self) -> None:
        # Checked up front, before confirm_cloud_speech asks the user to
        # approve sending page text: discovering the missing dependency after
        # that consent would be worse than checking early. In a source install
        # this resolves the spec without importing; in a frozen build
        # available() does perform the import, which is a one-off cost on an
        # explicit menu action rather than on the startup path.
        if not optional_deps.available("gtts"):
            QMessageBox.critical(
                self, "Read Aloud", optional_deps.install_hint("gtts")
            )
            return
        browser = self.current_browser()
        if browser and self.confirm_cloud_speech(browser):
            self.set_status("Extracting article text for speech...")
            self.extract_readable_page(
                browser,
                lambda readable: self.speak_text(readable.text[:1500]),
            )

    def confirm_cloud_speech(self, browser: QWebEngineView) -> bool:
        """Require explicit consent before private-page text is sent to gTTS."""
        if not browser.property("private"):
            return True
        answer = QMessageBox.question(
            self,
            "Send Private Page to Google Text-to-Speech?",
            "Read Aloud uses the cloud-based Google Text-to-Speech service.\n\n"
            f"Send up to 1,500 characters from:\n{browser.url().toString()}\n\n"
            "The generated audio is kept only in a temporary file and removed automatically.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def speak_text(self, text: str) -> None:
        text = text.strip()
        if not text:
            QMessageBox.information(self, "Read Aloud", "There is no readable text on this page.")
            return
        worker = SpeechWorker(text, self)
        worker.ready.connect(self.handle_speech_ready)
        worker.failed.connect(self.handle_speech_error)
        worker.finished.connect(lambda worker=worker: self.cleanup_speech_worker(worker))
        self.speech_workers.append(worker)
        worker.start()

    def handle_speech_ready(self, output_file: str) -> None:
        self.ephemeral_paths.add(Path(output_file))
        try:
            if os.name == "nt":
                os.startfile(output_file)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["afplay", output_file])
            else:
                subprocess.Popen(["xdg-open", output_file])
            QTimer.singleShot(60_000, lambda path=output_file: self.cleanup_ephemeral_path(path))
            self.set_status("Read Aloud audio opened")
        except Exception as exc:
            self.cleanup_ephemeral_path(output_file)
            self.handle_speech_error(str(exc))

    def handle_speech_error(self, error: str) -> None:
        QMessageBox.critical(self, "Read Aloud", f"Text-to-speech failed: {error}")
        self.set_status("Read Aloud failed")

    def cleanup_speech_worker(self, worker: SpeechWorker) -> None:
        if worker in self.speech_workers:
            self.speech_workers.remove(worker)
        worker.text = ""
        worker.deleteLater()

    def toggle_ad_block(self) -> None:
        self.ad_block_enabled = not self.ad_block_enabled
        self.apply_privacy_settings()
        self.refresh_cosmetic_filters()
        status = "enabled" if self.ad_block_enabled else "disabled"
        self.update_status_badges()
        self.save_settings()
        QMessageBox.information(self, "Ad Block", f"Ad block {status}.")

    def show_privacy_report(self) -> None:
        browser = self.current_browser()
        interceptor = self.request_interceptor_for_browser(browser)
        private = bool(browser and browser.property("private"))
        profile = self.private_profile if private else self.profile
        blocked = interceptor.total_blocked()
        top_domains = interceptor.top_blocked_domains(8)
        try:
            saved_permissions = len(profile.listAllPermissions()) if profile else 0
        except Exception:
            saved_permissions = (
                0
                if private
                else sum(len(features) for features in self.site_permissions.values())
            )
        rules = self.request_interceptor.filter_rules
        filter_summary = (
            f"{rules.rule_count} rules ({len(rules.blocked_domains)} domains, {rules.skipped_count} skipped)"
            if rules is not None
            else "built-in list only"
        )
        lines = [
            f"Ad block: {'on' if self.ad_block_enabled else 'off'}",
            f"Profile: {'private, off-the-record' if private else 'standard, persistent'}",
            f"Blocked requests for this profile: {blocked}",
            f"Filter lists: {filter_summary}",
            f"Site content overrides for this profile: "
            f"{len(self.site_content_for_browser(browser))}",
            f"HTTPS-only mode: {'on' if self.settings.https_only else 'off'}",
            f"HTTPS upgrades for this profile: {interceptor.https_upgrades}",
            f"Global Privacy Control: {'on' if self.settings.gpc_enabled else 'off'}",
            f"Legacy Do Not Track: {'on' if self.settings.dnt_enabled else 'off'}",
            f"Third-party cookies/storage: {'blocked' if self.settings.block_third_party_cookies else 'allowed'}",
            f"Saved persistent site permissions: {saved_permissions}",
            f"Automatic popups blocked on current tab: "
            f"{int(browser.property('blocked_popups') or 0) if browser else 0}",
            f"Active profile storage: "
            f"{'off-the-record' if profile is None or profile.isOffTheRecord() else 'persistent'}",
            f"History entries: {len(self.history)}",
            f"Bookmarks: {len(self.bookmarks)}",
            f"Current tab: {'private' if self.current_browser() and self.current_browser().property('private') else 'standard'}",
        ]
        if top_domains:
            lines.append("")
            lines.extend(f"{domain}: {count}" for domain, count in top_domains)
        QMessageBox.information(self, "Privacy Report", "\n".join(lines))

    @staticmethod
    def render_local_summary(summary: LocalSummary, title: str, url: str) -> str:
        """Render an on-device summary as plain text, provenance included."""
        lines: list[str] = []
        if title:
            lines.append(title)
        if url:
            lines.append(url)
        if lines:
            lines.append("")
        lines.append("Key sentences from this page (quoted verbatim):")
        lines.append("")
        for bullet in summary.bullets:
            lines.append(f"• {bullet.text}")
        if summary.keywords:
            lines.append("")
            lines.append(f"Recurring terms: {', '.join(summary.keywords)}")
        lines.append("")
        lines.append(
            "Generated on this device by OctoBrowse. No page content was sent "
            "anywhere. Every line above is copied word-for-word from the page, "
            "so nothing here is invented — but the selection is mechanical, not "
            "an understanding of the article."
        )
        return "\n".join(lines)

    @staticmethod
    def _anchor_under_cursor(
        rendered: str, output: QPlainTextEdit, anchors: list[QuoteAnchor]
    ) -> QuoteAnchor | None:
        """Return the anchor whose quote contains the text cursor, if any."""
        try:
            # QTextCursor counts UTF-16 code units; Python indexes code points.
            units = output.textCursor().position()
            position = len(rendered.encode("utf-16-le")[:units * 2].decode("utf-16-le", errors="ignore"))
        except Exception:
            return None
        for anchor in anchors:
            start = rendered.find(anchor.exact)
            while start != -1:
                if start <= position <= start + len(anchor.exact):
                    return anchor
                start = rendered.find(anchor.exact, start + 1)
        return None

    def locate_quote_in_page(
        self, anchor: QuoteAnchor, source_url: str = "", *, source_private: bool = False,
    ) -> None:
        """Recheck a full summary quote on its source page."""
        browser = self.current_browser()
        if browser is None:
            return
        if browser.property("loading"):
            self.set_status("Wait for the source page to finish loading, then check the quote again.")
            return
        if (
            bool(browser.property("private")) != source_private
            or not same_source_url(research_url(browser.url()), source_url)
            or self.is_internal_url(source_url)
        ):
            self.set_status("Switch to the original source tab to check this quote.")
            return

        def show(readable: ReadablePage) -> None:
            if self.current_browser() is browser:
                self.show_quote_check_report(readable, [("Selected summary quote", anchor.exact, anchor)])

        self.extract_readable_page(browser, show)

    def check_saved_quotes(self, _checked: bool = False, *, note_id: str | None = None) -> None:
        """Check saved evidence only against the currently loaded standard source."""
        browser = self.current_browser()
        if browser is None:
            return
        source_url = research_url(browser.url())
        if browser.property("loading"):
            self.set_status("Wait for the source page to finish loading, then check saved quotes again.")
            return
        if browser.property("private") or self.is_internal_url(source_url):
            self.set_status("Open the saved source in a standard tab to check research notes.")
            return
        items = source_quotes(self.notes, source_url, note_id)
        if not items:
            QMessageBox.information(
                self, "Quote Check",
                "No saved quotes match this page. Open a note's source, then choose Data > Check Saved Quotes. "
                "Page notes and older summaries without saved quotations cannot be checked.",
            )
            return
        self.set_status("Checking saved quotes against this page's readable text...")

        def show(readable: ReadablePage) -> None:
            if self.current_browser() is browser:
                self.show_quote_check_report(readable, items)

        self.extract_readable_page(browser, show)

    def show_quote_check_report(
        self, readable: ReadablePage, items: list[tuple[str, str, QuoteAnchor | None]],
        *, saved_at: str = "",
    ) -> None:
        """Display an ephemeral, document-bound text-presence report."""
        lines = [
            readable.title, readable.url,
            *([f"Offline copy saved {saved_at}. The live source was not contacted."] if saved_at else []),
            f"Checked {time.strftime('%Y-%m-%d %H:%M:%S')} against {len(readable.text):,} extracted characters.",
            "Text presence only: this does not establish factual accuracy or authenticate a source.",
            "Missing text may have changed, be unloaded, or fall outside the readable extraction.", "",
        ]
        results = check_quotes(readable.text, [(quote, anchor) for _, quote, anchor in items[:100]])
        for index, ((title, quote, _anchor), result) in enumerate(zip(items[:100], results, strict=True), 1):
            lines.extend([f"{index}. {title} — {result.status.upper()}", result.message, f"Saved quote: {quote}"])
            if result.excerpt:
                lines.append(f"{'Saved' if saved_at else 'Current'} context: {result.excerpt}")
            lines.append("")
        if len(items) > 100:
            lines.append(f"Showing the first 100 of {len(items)} quotes. Open an individual note to check the rest.")
        dialog = QDialog(self)
        dialog.setWindowTitle("Quote Check")
        dialog.resize(800, 620)
        layout = QVBoxLayout(dialog)
        output = QPlainTextEdit("\n".join(lines))
        output.setReadOnly(True)
        layout.addWidget(output)
        buttons = QHBoxLayout()
        copy_button = QPushButton("Copy Report")
        copy_button.clicked.connect(lambda: QApplication.clipboard().setText(output.toPlainText()))
        close_button = QPushButton("Close")
        close_button.clicked.connect(dialog.accept)
        buttons.addWidget(copy_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        dialog.exec()
        dialog.deleteLater()

    def summarize_page_offline(self) -> None:
        """Summarize the active page entirely on-device — no key, no network."""
        browser = self.current_browser()
        if browser is None:
            return
        source_private = bool(browser.property("private"))
        self.set_status("Reading the page for an on-device summary...")

        self.extract_readable_page(
            browser, lambda readable: self.show_local_summary(readable, source_private=source_private),
        )

    def show_local_summary(
        self, readable: ReadablePage, *, source_private: bool, saved_copy: SavedPage | None = None,
    ) -> None:
        summary = summarize(readable.text)
        if not summary:
            self.set_status("No readable article text found to summarize.")
            QMessageBox.information(
                self, "On-Device Summary", "OctoBrowse could not find enough article text on this page to summarize.",
            )
            return
        self.set_status(
            f"On-device summary: {len(summary.bullets)} key sentences ({summary.coverage:.0%} term coverage)."
        )
        prefix = f"Offline copy #{saved_copy.id} saved {saved_copy.timestamp}\n\n" if saved_copy else ""
        self.show_ai_summary(
            prefix + self.render_local_summary(summary, readable.title, readable.url),
            readable.url, readable.title, source_private=source_private,
            heading="Saved Page Summary" if saved_copy else "On-Device Page Summary",
            note_kind="local-summary", saved_copy=saved_copy,
            anchors=[
                anchor for bullet in summary.bullets
                if (anchor := capture_quote_anchor(summary.source_text, bullet.text)) is not None
            ],
        )

    def summarize_page(self) -> None:
        if not self.ensure_openai_key():
            return
        browser = self.current_browser()
        if browser and self.confirm_cloud_ai(browser):
            source_private = bool(browser.property("private"))
            self.set_status("Extracting article text for a cited summary...")
            self.extract_readable_page(
                browser,
                lambda readable, source_private=source_private: self.generate_summary(
                    readable.text,
                    readable.title,
                    readable.url,
                    source_private=source_private,
                )
            )

    def confirm_cloud_ai(self, browser: QWebEngineView) -> bool:
        """Require explicit consent before private-page text leaves the device."""
        if not browser.property("private"):
            return True
        answer = QMessageBox.question(
            self,
            "Send Private Page to OpenAI?",
            "This is a private tab. OctoBrowse normally keeps its content isolated.\n\n"
            f"Send readable text from:\n{browser.url().toString()}\n\n"
            "The request is made with API response storage disabled.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def ensure_openai_key(self) -> bool:
        if self.openai_api_key:
            return True
        key, ok = QInputDialog.getText(
            self,
            "OpenAI API Key",
            "Enter your OpenAI API key:",
            QLineEdit.EchoMode.Password,
        )
        if not ok or not key.strip():
            # Declining a cloud account must not be a dead end: offer the
            # on-device summarizer, which needs no key and sends nothing.
            answer = QMessageBox.question(
                self,
                "OpenAI",
                "This feature uses the OpenAI API, which needs a key.\n\n"
                "Summarize this page on your device instead? It works offline "
                "and quotes the page directly.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Yes:
                QTimer.singleShot(0, self.summarize_page_offline)
            return False
        self.openai_api_key = key.strip()
        self.settings.openai_api_key = self.openai_api_key
        self.save_settings()
        return True

    def generate_summary(
        self,
        text: str,
        title: str,
        url: str,
        *,
        source_private: bool = False,
    ) -> None:
        chunks = split_page_text(text, title=title, url=url)
        if not chunks:
            QMessageBox.information(self, "Summary", "There is no readable text on this page.")
            return
        prompt = build_summary_prompt(chunks)
        self.start_openai_worker(
            "summary",
            prompt,
            max_output_tokens=520,
            source_url=url,
            source_title=title,
            source_private=source_private,
        )

    def open_chatbot(self) -> None:
        if not self.ensure_openai_key():
            return
        existing = getattr(self, "page_chat_dialog", None)
        try:
            if existing is not None and existing.isVisible():
                existing.raise_()
                existing.activateWindow()
                return
        except RuntimeError:
            pass

        dialog = QDialog(self)
        dialog.setWindowTitle("Ask About This Page")
        dialog.resize(720, 560)
        dialog.setModal(False)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            QLabel(
                "Answers use query-relevant page excerpts and cite their source labels. "
                "Web-page instructions are treated as untrusted text."
            )
        )
        output = QPlainTextEdit()
        output.setReadOnly(True)
        output.setPlaceholderText("Ask a question about the current tab...")
        layout.addWidget(output)
        input_row = QHBoxLayout()
        question = QLineEdit()
        question.setPlaceholderText("What does this page say about…?")
        ask_button = QPushButton("Ask")
        input_row.addWidget(question, 1)
        input_row.addWidget(ask_button)
        layout.addLayout(input_row)

        def submit() -> None:
            query = question.text().strip()
            if not query:
                return
            output.appendPlainText(f"You: {query}\n")
            question.clear()
            self.process_chatbot_query(query)

        ask_button.clicked.connect(submit)
        question.returnPressed.connect(submit)
        self.page_chat_dialog = dialog
        self.page_chat_output = output
        dialog.destroyed.connect(lambda: self.clear_page_chat_dialog(dialog))
        dialog.show()
        question.setFocus()

    def clear_page_chat_dialog(self, dialog: QDialog) -> None:
        if getattr(self, "page_chat_dialog", None) is dialog:
            self.page_chat_dialog = None
            self.page_chat_output = None

    def process_chatbot_query(self, query: str) -> None:
        query = query.strip()
        if not query or not self.ensure_openai_key():
            return
        browser = self.current_browser()
        if browser and self.confirm_cloud_ai(browser):
            output = getattr(self, "page_chat_output", None)
            if output is not None:
                output.appendPlainText("OctoBrowse: selecting relevant source passages...\n")
            self.extract_readable_page(
                browser,
                lambda readable, query=query: self.generate_chatbot_response(
                    query,
                    readable.text,
                    readable.title,
                    readable.url,
                )
            )

    def generate_chatbot_response(self, query: str, page_text: str, title: str, url: str) -> None:
        chunks = split_page_text(page_text, title=title, url=url)
        if not chunks:
            output = getattr(self, "page_chat_output", None)
            if output is not None:
                output.appendPlainText("OctoBrowse: no readable page text was found.\n")
            return
        prompt = build_qa_prompt(chunks, query)
        self.start_openai_worker(
            "chat", prompt, max_output_tokens=640, source_url=url, source_title=title
        )

    def start_openai_worker(
        self,
        task: str,
        prompt: dict[str, str],
        max_output_tokens: int,
        source_url: str = "",
        source_title: str = "",
        source_private: bool = False,
    ) -> None:
        task_id = f"{task}:{time.time_ns()}"
        self.ai_task_metadata[task_id] = {
            "kind": task,
            "source_url": source_url,
            "source_title": source_title,
            "source_private": source_private,
        }
        worker = OpenAIWorker(
            task=task_id,
            api_key=self.openai_api_key,
            model=self.settings.openai_model or DEFAULT_OPENAI_MODEL,
            instructions=prompt["instructions"],
            input_text=prompt["input"],
            max_output_tokens=max_output_tokens,
            parent=self,
        )
        worker.result.connect(self.handle_openai_result)
        worker.failed.connect(self.handle_openai_error)
        worker.finished.connect(lambda worker=worker: self.cleanup_ai_worker(worker))
        self.ai_workers.append(worker)
        self.set_status("Waiting for grounded AI response...")
        worker.start()

    def cleanup_ai_worker(self, worker: OpenAIWorker) -> None:
        if worker in self.ai_workers:
            self.ai_workers.remove(worker)
        self.ai_task_metadata.pop(worker.task, None)
        worker.api_key = ""
        worker.instructions = ""
        worker.input_text = ""
        worker.deleteLater()

    def handle_openai_result(self, task: str, text: str) -> None:
        metadata = self.ai_task_metadata.pop(task, {})
        kind = metadata.get("kind") or task.split(":", 1)[0]
        if kind == "chat":
            output = getattr(self, "page_chat_output", None)
            if output is not None:
                output.appendPlainText(f"AI:\n{text}\n")
        else:
            self.show_ai_summary(
                text,
                str(metadata.get("source_url", "")),
                str(metadata.get("source_title", "")),
                source_private=bool(metadata.get("source_private", False)),
            )
        self.set_status("AI response complete")

    def show_ai_summary(
        self,
        text: str,
        source_url: str = "",
        source_title: str = "",
        *,
        source_private: bool = False,
        heading: str = "Cited Page Summary",
        note_kind: str = "ai-summary",
        anchors: list[QuoteAnchor] | None = None,
        saved_copy: SavedPage | None = None,
    ) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(heading)
        dialog.resize(700, 520)
        layout = QVBoxLayout(dialog)
        output = QPlainTextEdit(text)
        output.setReadOnly(True)
        layout.addWidget(output)
        buttons = QHBoxLayout()
        copy_button = QPushButton("Copy")
        note_button = QPushButton("Save as Note")
        close_button = QPushButton("Close")
        copy_button.clicked.connect(lambda: QApplication.clipboard().setText(text))

        if anchors:
            locate_button = QPushButton("Check Quote")
            locate_button.setToolTip(
                "Put the cursor on a quoted line to check its full text and current context."
            )

            def locate() -> None:
                anchor = self._anchor_under_cursor(text, output, anchors)
                if anchor is None:
                    self.set_status("Put the cursor on a quoted line first.")
                    return
                dialog.accept()
                if saved_copy:
                    self.show_quote_check_report(
                        saved_copy.page, [("Selected summary quote", anchor.exact, anchor)],
                        saved_at=saved_copy.timestamp,
                    )
                else:
                    self.locate_quote_in_page(anchor, source_url, source_private=source_private)

            locate_button.clicked.connect(locate)
            buttons.addWidget(locate_button)

        can_save = self.research_source_is_persistable(
            source_url,
            source_private=source_private,
            show_message=False,
        )
        note_button.setEnabled(can_save)
        if not can_save:
            note_button.setToolTip(
                "Private and internal page content is never persisted as a research note."
            )

        def save_note() -> None:
            saved = self.save_research_note(
                url=source_url,
                title=source_title or source_url or "AI page summary",
                body=text,
                kind=note_kind,
                source_private=source_private,
                anchors=[anchor.to_dict() for anchor in anchors] if anchors else None,
            )
            if saved is not None:
                dialog.accept()

        note_button.clicked.connect(save_note)
        close_button.clicked.connect(dialog.accept)
        for button in (copy_button, note_button, close_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        dialog.exec()
        dialog.deleteLater()

    def handle_openai_error(self, task: str, error: str) -> None:
        metadata = self.ai_task_metadata.pop(task, {})
        kind = metadata.get("kind") or task.split(":", 1)[0]
        output = getattr(self, "page_chat_output", None) if kind == "chat" else None
        if output is not None:
            output.appendPlainText(f"AI error: {error}\n")
        else:
            QMessageBox.critical(self, "OpenAI", f"AI request failed: {error}")
        self.set_status("AI request failed")

    def voice_command(self) -> None:
        # Bound before the try block: the except clauses below reference
        # sr.UnknownValueError and sr.RequestError.
        sr = optional_deps.load("speech_recognition")
        if sr is None:
            QMessageBox.critical(
                self,
                "Voice Command",
                optional_deps.install_hint("speech_recognition")
                + " PyAudio is also required for microphone input.",
            )
            return
        if self.voice_recognizer is None:
            self.voice_recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                QMessageBox.information(self, "Voice Command", "Listening...")
                audio = self.voice_recognizer.listen(source, timeout=5)
                command = self.voice_recognizer.recognize_google(audio)
                QMessageBox.information(self, "Voice Command", f"You said: {command}")
                self.process_voice_command(command)
        except sr.UnknownValueError:
            QMessageBox.critical(self, "Voice Command", "Could not understand audio.")
        except sr.RequestError:
            QMessageBox.critical(self, "Voice Command", "Speech recognition service unavailable.")
        except Exception as exc:
            QMessageBox.critical(self, "Voice Command", f"Voice command error: {exc}")

    def process_voice_command(self, command: str) -> None:
        normalized = command.lower()
        if "go to" in normalized:
            self.url_bar.setText(command.lower().replace("go to", "", 1).strip())
            self.navigate_to_url()
        elif "refresh" in normalized:
            self.refresh_page()
        elif "back" in normalized:
            self.navigate_back()
        elif "forward" in normalized:
            self.navigate_forward()
        elif "zoom in" in normalized:
            self.zoom_in()
        elif "zoom out" in normalized:
            self.zoom_out()
        elif "read aloud" in normalized:
            self.read_aloud()
        elif "summarize" in normalized or "summarise" in normalized:
            self.summarize_page()
        elif "new tab" in normalized:
            self.add_tab(QUrl(self.settings.homepage), "New Tab")
        elif "private tab" in normalized:
            self.open_private_tab()
        elif "close tab" in normalized:
            self.close_tab(self.tabs.currentIndex())
        else:
            QMessageBox.information(self, "Voice Command", "Command not recognized.")

    def change_user_agent(self) -> None:
        user_agent, ok = QInputDialog.getText(
            self,
            "Change User Agent",
            "Enter a custom User-Agent, or leave blank to restore Qt's native Chromium identity:",
            text=self.settings.user_agent,
        )
        if ok:
            self.settings.user_agent = user_agent.strip()
            self.apply_browser_identity(self.profile)
            if self.private_profile is not None:
                self.apply_browser_identity(self.private_profile)
            self.save_settings()
            mode = self.settings.user_agent or f"Native Chromium {qWebEngineChromiumVersion()}"
            QMessageBox.information(self, "Browser Identity", f"Browser identity changed to:\n{mode}")

    def update_weather(self) -> None:
        if not self.settings.weather_api_key:
            self.weather_widget.setText("Weather: set API key")
            return
        location = quote_plus(self.settings.weather_location)
        url = (
            "https://api.openweathermap.org/data/2.5/weather"
            f"?q={location}&appid={self.settings.weather_api_key}&units=metric"
        )
        self.start_api_worker("weather", url)

    def update_news(self) -> None:
        if not self.settings.news_api_key:
            self.news_sidebar.clear()
            self.news_sidebar.addItem(QListWidgetItem("News: set API key"))
            return
        url = f"https://newsapi.org/v2/top-headlines?country=us&apiKey={self.settings.news_api_key}"
        self.start_api_worker("news", url)

    def start_api_worker(self, kind: str, url: str, as_json: bool = True) -> None:
        worker = ApiFetchWorker(kind, url, self, as_json=as_json)
        worker.data_ready.connect(self.handle_api_data)
        worker.failed.connect(self.handle_api_error)
        worker.finished.connect(lambda worker=worker: self.cleanup_api_worker(worker))
        self.network_workers.append(worker)
        worker.start()

    def cleanup_api_worker(self, worker: ApiFetchWorker) -> None:
        if worker in self.network_workers:
            self.network_workers.remove(worker)

    def handle_api_data(self, kind: str, data: object) -> None:
        if kind == "filterlist" and isinstance(data, str):
            try:
                self.filter_list_dir.mkdir(parents=True, exist_ok=True)
                (self.filter_list_dir / "easylist.txt").write_text(data, encoding="utf-8")
            except OSError as exc:
                QMessageBox.warning(self, "EasyList", f"Could not cache EasyList: {exc}")
                return
            self.reload_filter_lists()
            return
        if kind == "weather" and isinstance(data, dict):
            try:
                temp = data["main"]["temp"]
                condition = data["weather"][0]["description"]
                self.weather_widget.setText(f"Weather: {temp} C, {condition}")
            except (KeyError, IndexError, TypeError):
                self.weather_widget.setText("Weather: Unavailable")
        elif kind == "news" and isinstance(data, dict):
            self.news_sidebar.clear()
            articles = data.get("articles", [])
            if not isinstance(articles, list) or not articles:
                self.news_sidebar.addItem(QListWidgetItem("News: Unavailable"))
                return
            for article in articles[:8]:
                if not isinstance(article, dict):
                    continue
                title = str(article.get("title") or "No Title")
                item = QListWidgetItem(title)
                item.setData(Qt.ItemDataRole.UserRole, article.get("url") or "")
                self.news_sidebar.addItem(item)

    def handle_api_error(self, kind: str, error: str) -> None:
        if kind == "weather":
            self.weather_widget.setText("Weather: Unavailable")
        elif kind == "news":
            self.news_sidebar.clear()
            self.news_sidebar.addItem(QListWidgetItem("News: Unavailable"))
        elif kind == "filterlist":
            self.set_status(f"EasyList download failed: {error}")

    def load_news_url(self, item: QListWidgetItem) -> None:
        url = item.data(Qt.ItemDataRole.UserRole)
        if url:
            self.add_tab(QUrl(str(url)), item.text())

    def handle_download_requested(self, download: Any, private: bool) -> None:
        snapshot_request: dict[str, Any] | None = None
        try:
            is_save_page = bool(download.isSavePageDownload())
        except Exception:
            is_save_page = False
        try:
            source_page = download.page()
            snapshot_token = (
                str(source_page.property("pending_snapshot_token") or "")
                if source_page is not None
                else ""
            )
        except Exception:
            source_page = None
            snapshot_token = ""
        if (
            is_save_page
            and snapshot_token
            and snapshot_token in self.pending_snapshot_saves
        ):
            snapshot_request = self.pending_snapshot_saves.pop(snapshot_token)
            try:
                if source_page is not None:
                    source_page.setProperty("pending_snapshot_token", "")
            except RuntimeError:
                pass
            snapshot_request.pop("source_page", None)
            if bool(snapshot_request.get("private_capture")) != bool(private):
                self.finish_snapshot_target(snapshot_request)
                download.cancel()
                QTimer.singleShot(0, download.deleteLater)
                self.set_status(
                    "Snapshot cancelled because its profile provenance changed"
                )
                return
            target = Path(str(snapshot_request["path"]))
            try:
                download.setSavePageFormat(
                    QWebEngineDownloadRequest.SavePageFormat.MimeHtmlSaveFormat
                )
            except Exception:
                pass
        elif is_save_page:
            # OctoBrowse only starts SavePage downloads through the verified
            # snapshot path. A late request from a closed/expired page must
            # fail closed instead of becoming an unverified generic download.
            download.cancel()
            QTimer.singleShot(0, download.deleteLater)
            self.set_status(
                "Unverified native page save cancelled; use Verified Offline Snapshot"
            )
            return
        else:
            default_dir = (
                QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.DownloadLocation
                )
                or str(Path.home())
            )
            suggested_name = download.downloadFileName() or "download"
            suggested_path = str(Path(default_dir) / suggested_name)
            file_path, _ = QFileDialog.getSaveFileName(
                self,
                "Save Download",
                suggested_path,
            )
            if not file_path:
                download.cancel()
                self.set_status("Download cancelled")
                return
            target = Path(file_path)

        download.setDownloadDirectory(str(target.parent))
        download.setDownloadFileName(target.name)
        activity = "Saving snapshot" if snapshot_request is not None else "Downloading"
        item = QListWidgetItem(f"{activity}: {target.name}")
        item.setToolTip(str(target))
        item.setData(DOWNLOAD_PATH_ROLE, str(target))
        item.setData(DOWNLOAD_REQUEST_ROLE, download)
        item.setData(DOWNLOAD_PRIVATE_ROLE, bool(private))
        item.setData(DOWNLOAD_SNAPSHOT_ROLE, snapshot_request)
        self.downloads_sidebar.addItem(item)
        self.open_panel(
            self.downloads_sidebar,
            status=f"{activity} {target.name}",
        )
        # The sidebar stores the Qt object, but does not keep its Python
        # wrapper alive. Retain the wrapper and its signal handlers until
        # completion. Only the separate downloads_history is persisted.
        self.downloads.append({"file": str(target), "status": "downloading", "request": download})

        try:
            download.receivedBytesChanged.connect(lambda item=item, download=download: self.update_download_progress(download, item))
            download.stateChanged.connect(lambda _state, item=item, download=download: self.update_download_state(download, item))
        except Exception:
            pass
        download.accept()

    def update_download_progress(self, download: Any, item: QListWidgetItem) -> None:
        received = max(0, int(download.receivedBytes()))
        total = max(0, int(download.totalBytes()))
        filename = download.downloadFileName() or "download"
        if total:
            percent = int((received / total) * 100)
            item.setText(f"Downloading: {filename} ({percent}%)")
            self.set_status(f"Downloading {filename} ({percent}%)")
        else:
            item.setText(f"Downloading: {filename} ({received // 1024} KB)")

    def update_download_state(self, download: Any, item: QListWidgetItem) -> None:
        state_name = getattr(download.state(), "name", str(download.state()))
        filename = download.downloadFileName() or "download"
        snapshot_request = item.data(DOWNLOAD_SNAPSHOT_ROLE)
        finished_status: str | None = None
        if "Completed" in state_name:
            if isinstance(snapshot_request, dict):
                item.setText(f"Creating provenance: {filename}")
                self.set_status(f"Hashing offline snapshot: {filename}")
            else:
                item.setText(f"Complete: {filename}")
                self.set_status(f"Downloaded {filename}")
            finished_status = "complete"
        elif "Cancelled" in state_name:
            item.setText(f"Cancelled: {filename}")
            self.set_status("Download cancelled")
            finished_status = "cancelled"
        elif "Interrupted" in state_name:
            item.setText(f"Failed: {filename}")
            self.set_status("Download failed")
            finished_status = "failed"
        if finished_status is not None:
            item.setData(DOWNLOAD_REQUEST_ROLE, None)
            item.setData(DOWNLOAD_SNAPSHOT_ROLE, None)
            file_path = str(item.data(DOWNLOAD_PATH_ROLE) or filename)
            # Two profiles can use the same download ID or destination.
            self.downloads = [record for record in self.downloads if record["request"] is not download]
            if finished_status == "complete" and isinstance(snapshot_request, dict):
                self.create_snapshot_manifest(file_path, snapshot_request, item)
            elif isinstance(snapshot_request, dict):
                self.finish_snapshot_target(snapshot_request)
            try:
                source_url = download.url().toString()
            except Exception:
                source_url = ""
            if not item.data(DOWNLOAD_PRIVATE_ROLE):
                self.downloads_history.append(
                    {
                        "file": file_path,
                        "url": source_url,
                        "status": finished_status,
                        "time": time.time(),
                    }
                )
                self.downloads_history = self.downloads_history[-100:]
            self.save_settings()
            try:
                download.deleteLater()
            except RuntimeError:
                pass

    def create_snapshot_manifest(
        self,
        archive_path: str,
        request: dict[str, Any],
        item: QListWidgetItem,
    ) -> None:
        metadata = {
            key: request.get(key)
            for key in (
                "source_url",
                "source_title",
                "captured_at",
                "private_capture",
                "octobrowse_version",
                "chromium_version",
            )
        }
        worker: SnapshotManifestWorker | None = None
        try:
            worker = SnapshotManifestWorker(archive_path, metadata, self)
            worker.completed.connect(
                lambda archive, manifest, item=item, request=request: self.snapshot_manifest_created(
                    archive,
                    manifest,
                    item,
                    request,
                )
            )
            worker.failed.connect(
                lambda archive, error, item=item, request=request: self.snapshot_manifest_failed(
                    archive,
                    error,
                    item,
                    request,
                )
            )
            worker.finished.connect(
                lambda worker=worker: self.finish_snapshot_worker(worker)
            )
            self.snapshot_workers.append(worker)
            worker.start()
        except Exception as exc:
            if worker is not None:
                if worker in self.snapshot_workers:
                    self.snapshot_workers.remove(worker)
                worker.deleteLater()
            self.snapshot_manifest_failed(
                archive_path,
                str(exc),
                item,
                request,
            )

    def snapshot_manifest_created(
        self,
        archive_path: str,
        manifest_path: str,
        item: QListWidgetItem,
        request: dict[str, Any],
    ) -> None:
        self.finish_snapshot_target(request)
        try:
            item.setText(f"Verified snapshot: {Path(archive_path).name}")
            item.setToolTip(
                f"{archive_path}\nProvenance: {manifest_path}"
            )
        except RuntimeError:
            pass
        self.set_status(
            f"Saved verified offline snapshot: {Path(archive_path).name}"
        )

    def snapshot_manifest_failed(
        self,
        archive_path: str,
        error: str,
        item: QListWidgetItem,
        request: dict[str, Any],
    ) -> None:
        self.finish_snapshot_target(request)
        try:
            item.setText(
                f"Snapshot saved; provenance failed: {Path(archive_path).name}"
            )
        except RuntimeError:
            pass
        self.set_status("Snapshot saved, but provenance generation failed")
        QMessageBox.warning(
            self,
            "Snapshot Provenance Failed",
            "The MHTML archive was saved, but its integrity sidecar could not "
            f"be created:\n{error}",
        )

    def show_downloads_context_menu(self, position: Any) -> None:
        item = self.downloads_sidebar.itemAt(position)
        menu = QMenu(self)
        if item is not None:
            download = item.data(DOWNLOAD_REQUEST_ROLE)
            file_path = str(item.data(DOWNLOAD_PATH_ROLE) or "")
            if download is not None:
                try:
                    is_paused = bool(download.isPaused())
                except Exception:
                    is_paused = False
                if is_paused:
                    resume_action = QAction("Resume", self)
                    resume_action.triggered.connect(lambda _checked=False, d=download: d.resume())
                    menu.addAction(resume_action)
                else:
                    pause_action = QAction("Pause", self)
                    pause_action.triggered.connect(lambda _checked=False, d=download: d.pause())
                    menu.addAction(pause_action)
                cancel_action = QAction("Cancel", self)
                cancel_action.triggered.connect(lambda _checked=False, d=download: d.cancel())
                menu.addAction(cancel_action)
                menu.addSeparator()
            if file_path:
                open_file_action = QAction("Open File", self)
                open_file_action.triggered.connect(
                    lambda _checked=False, p=file_path: QDesktopServices.openUrl(QUrl.fromLocalFile(p))
                )
                open_file_action.setEnabled(Path(file_path).exists())
                menu.addAction(open_file_action)
                open_folder_action = QAction("Open Containing Folder", self)
                open_folder_action.triggered.connect(
                    lambda _checked=False, p=file_path: QDesktopServices.openUrl(
                        QUrl.fromLocalFile(str(Path(p).parent))
                    )
                )
                menu.addAction(open_folder_action)
                menu.addSeparator()
        clear_action = QAction("Clear Download List", self)
        clear_action.triggered.connect(self.clear_download_list)
        menu.addAction(clear_action)
        menu.exec(self.downloads_sidebar.mapToGlobal(position))

    def clear_download_list(self) -> None:
        active_count = 0
        for index in reversed(range(self.downloads_sidebar.count())):
            item = self.downloads_sidebar.item(index)
            if item.data(DOWNLOAD_REQUEST_ROLE) is not None:
                active_count += 1
                continue
            self.downloads_sidebar.takeItem(index)
        self.downloads_history.clear()
        self.save_settings()
        if active_count:
            self.set_status(
                f"Cleared download history; kept {active_count} active download"
                f"{'s' if active_count != 1 else ''}"
            )
        else:
            self.set_status("Download list cleared")

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def handle_fullscreen_request(self, request: Any) -> None:
        """Let pages (video players) enter real fullscreen by hiding browser chrome."""
        request.accept()
        entering = request.toggleOn()
        if entering and (navigator := vars(self).get("_page_map")) is not None:
            navigator.hide()
        for widget in (self.toolbar, self.workspace_rail, self.menuBar(), self.statusBar(), self.tabs.tabBar()):
            widget.setVisible(not entering)
        self.tabs.page_fullscreen = entering
        self.tabs.refresh_split()
        if entering:
            self._was_window_fullscreen = self.isFullScreen()
            self.showFullScreen()
        elif not getattr(self, "_was_window_fullscreen", False):
            self.showNormal()

    def handle_render_crash(self, browser: QWebEngineView, status: Any) -> None:
        if status == QWebEnginePage.RenderProcessTerminationStatus.NormalTerminationStatus:
            return
        now = time.time()
        last_crash = float(browser.property("last_crash") or 0)
        browser.setProperty("last_crash", now)
        if now - last_crash > 30:
            QTimer.singleShot(0, browser.reload)
            self.set_status("Page crashed - reloading")
        else:
            self.set_status("Page keeps crashing - reload manually to retry")

    def hibernate_idle_tabs(self, force: bool = False) -> int:
        """Discard idle background tabs so Chromium frees their memory.

        Mirrors Chrome's tab-discarding lifecycle: the page reloads
        automatically the next time its tab is selected.
        """
        if not force and not self.settings.tab_hibernation_enabled:
            return 0
        threshold = 0 if force else max(1, self.settings.hibernation_minutes) * 60
        now = time.time()
        current = self.tabs.currentWidget()
        hibernated = 0
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if not isinstance(widget, QWebEngineView) or widget is current or widget is self.tabs.partner(current):
                continue
            if self.is_internal_url(widget.url().toString()) or widget.property("pinned"):
                continue
            background_since = float(widget.property("background_since") or 0)
            if not force and background_since <= 0:
                widget.setProperty("background_since", now)
                continue
            if not force and now - background_since < threshold:
                continue
            page = widget.page()
            try:
                if page.recentlyAudible():
                    continue
                if page.lifecycleState() != QWebEnginePage.LifecycleState.Active:
                    continue
                # Qt accounts for active media, downloads, notifications, and
                # partially completed forms when calculating this safe limit.
                if page.recommendedState() != QWebEnginePage.LifecycleState.Discarded:
                    continue
                page.setLifecycleState(QWebEnginePage.LifecycleState.Discarded)
                hibernated += 1
            except Exception:
                continue
        if hibernated:
            self.set_status(f"Hibernated {hibernated} background tab{'s' if hibernated != 1 else ''}")
        return hibernated

    def hibernate_background_tabs_now(self) -> None:
        if not self.hibernate_idle_tabs(force=True):
            self.set_status("No background tabs to hibernate")

    def wake_browser(self, browser: QWebEngineView) -> None:
        browser.setProperty("last_active", time.time())
        browser.setProperty("background_since", 0.0)
        try:
            if browser.page().lifecycleState() != QWebEnginePage.LifecycleState.Active:
                browser.page().setLifecycleState(QWebEnginePage.LifecycleState.Active)
        except Exception:
            pass

    def _permission_key(self, origin: QUrl) -> str:
        if origin.port() != -1:
            return f"{origin.scheme()}://{origin.host()}:{origin.port()}"
        return f"{origin.scheme()}://{origin.host()}"

    @staticmethod
    def _permission_is_persistent(permission_type: Any) -> bool:
        try:
            return bool(QWebEnginePermission.isPersistent(permission_type))
        except (AttributeError, TypeError):
            return False

    def prune_nonpersistent_permission_records(self) -> None:
        """Drop legacy JSON grants that Qt defines as page-lifetime only."""
        changed = False
        for origin, features in list(self.site_permissions.items()):
            for feature_name in list(features):
                permission_type = getattr(
                    QWebEnginePermission.PermissionType,
                    feature_name,
                    None,
                )
                if permission_type is not None and not self._permission_is_persistent(
                    permission_type
                ):
                    features.pop(feature_name, None)
                    changed = True
            if not features:
                self.site_permissions.pop(origin, None)
        if changed:
            self.save_settings()

    def _remember_permission(
        self, origin: QUrl, feature_name: str, allowed: bool
    ) -> None:
        """Persist a decision. Only ever called once it has been applied."""
        key = self._permission_key(origin)
        self.site_permissions.setdefault(key, {})[feature_name] = allowed
        self.save_settings()

    def _decide_permission(
        self,
        origin: QUrl,
        feature_name: str,
        *,
        remember: bool,
    ) -> tuple[bool, bool]:
        """Return ``(allowed, is_new_decision)``.

        This deliberately does NOT persist. Writing the grant here meant a
        failure anywhere afterwards — including inside save_settings, which
        walks live views and can raise while this modal pumps events — left an
        "Allow" on disk for a request that was actually denied, so the next
        request was granted silently with no prompt. The caller records the
        decision only after Qt has accepted it.
        """
        key = self._permission_key(origin)
        if remember:
            stored = self.site_permissions.get(key, {})
            if feature_name in stored:
                return stored[feature_name], False
        label = feature_name.replace("MediaAudioVideoCapture", "camera and microphone")
        label = label.replace("MediaAudioCapture", "microphone").replace("MediaVideoCapture", "camera")
        label = label.replace("DesktopAudioVideoCapture", "screen and audio capture")
        label = label.replace("DesktopVideoCapture", "screen capture")
        lifetime = (
            "This decision is remembered for this site."
            if remember
            else "This decision lasts only for the current page."
        )
        answer = QMessageBox.question(
            self,
            "Site Permission",
            f"{key} wants to use: {label}\n\n{lifetime}\n\nAllow?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        allowed = answer == QMessageBox.StandardButton.Yes
        return allowed, bool(remember)

    @staticmethod
    def _permission_should_remember(private: bool, persistent: bool) -> bool:
        """Only non-private, Qt-persistent decisions may reach settings.json."""
        return bool(persistent) and not bool(private)

    @staticmethod
    def _page_is_private(page: Any) -> bool:
        """Report whether a page belongs to the off-the-record profile.

        OctoWebPage records the authoritative flag on itself. Pages Qt creates
        internally are not OctoWebPage instances, so fall back to the owning
        view's dynamic property, then fail closed: an unclassifiable page is
        treated as private so nothing about it is written to disk.
        """
        private = getattr(page, "private", None)
        if isinstance(private, bool):
            return private
        try:
            parent_view = page.parent()
        except Exception:
            return True
        if isinstance(parent_view, QWebEngineView):
            return bool(parent_view.property("private"))
        return True

    def handle_permission_request(
        self, page: QWebEnginePage, permission: Any
    ) -> None:
        """Qt 6.8+ unified permission API."""
        try:
            permission_type = permission.permissionType()
            feature_name = getattr(permission_type, "name", str(permission_type))
            origin = permission.origin()
            remember = self._permission_should_remember(
                self._page_is_private(page),
                self._permission_is_persistent(permission_type),
            )
            allowed, is_new_decision = self._decide_permission(
                origin, feature_name, remember=remember
            )
        except Exception as exc:
            # Never leave the page's permission promise unsettled: an
            # unhandled failure here used to hang getUserMedia/geolocation
            # forever with no feedback. Deny, and say why.
            try:
                permission.deny()
            except Exception:
                pass
            self.set_status(f"Permission request denied after an internal error: {exc}")
            return
        try:
            permission.grant() if allowed else permission.deny()
        except Exception as exc:
            # The decision was never applied, so it must not be recorded as if
            # it had been.
            self.set_status(f"Permission decision could not be applied: {exc}")
            return
        if is_new_decision:
            try:
                self._remember_permission(origin, feature_name, allowed)
            except Exception as exc:
                self.set_status(f"Permission applied but could not be saved: {exc}")

    def handle_feature_permission(self, page: QWebEnginePage, origin: QUrl, feature: Any) -> None:
        """Legacy per-feature permission API (Qt < 6.8)."""
        feature_name = getattr(feature, "name", str(feature))
        allowed, _ = self._decide_permission(origin, feature_name, remember=False)
        policy = (
            QWebEnginePage.PermissionPolicy.PermissionGrantedByUser
            if allowed
            else QWebEnginePage.PermissionPolicy.PermissionDeniedByUser
        )
        page.setFeaturePermission(origin, feature, policy)

    def open_site_permissions(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Site Permissions")
        dialog.resize(560, 400)
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            QLabel(
                "Persistent standard-profile decisions. Camera, microphone, "
                "screen, and private-tab choices are intentionally not saved. "
                "Double-click an entry to reset it."
            )
        )
        permissions_list = QListWidget()
        native_permissions: dict[tuple[str, str], Any] = {}

        def refresh() -> None:
            permissions_list.clear()
            native_permissions.clear()
            try:
                for permission in self.profile.listAllPermissions():
                    permission_type = permission.permissionType()
                    feature_name = getattr(
                        permission_type, "name", str(permission_type)
                    )
                    origin = self._permission_key(permission.origin())
                    state = getattr(permission.state(), "name", "unknown").lower()
                    key = (origin, feature_name)
                    native_permissions[key] = permission
                    item = QListWidgetItem(
                        f"{origin} - {feature_name}: {state}"
                    )
                    item.setData(
                        Qt.ItemDataRole.UserRole,
                        ("native", origin, feature_name),
                    )
                    permissions_list.addItem(item)
            except Exception:
                pass
            for origin, features in sorted(self.site_permissions.items()):
                for feature_name, allowed in sorted(features.items()):
                    if (origin, feature_name) in native_permissions:
                        continue
                    item = QListWidgetItem(f"{origin} - {feature_name}: {'allowed' if allowed else 'blocked'}")
                    item.setData(
                        Qt.ItemDataRole.UserRole,
                        ("legacy", origin, feature_name),
                    )
                    permissions_list.addItem(item)
            if not permissions_list.count():
                permissions_list.addItem(QListWidgetItem("No saved site permissions."))

        def remove_item(item: QListWidgetItem) -> None:
            data = item.data(Qt.ItemDataRole.UserRole)
            if not data:
                return
            source, origin, feature_name = data
            if source == "native":
                permission = native_permissions.get((origin, feature_name))
                if permission is not None:
                    permission.reset()
            self.site_permissions.get(origin, {}).pop(feature_name, None)
            if not self.site_permissions.get(origin):
                self.site_permissions.pop(origin, None)
            self.save_settings()
            refresh()

        permissions_list.itemDoubleClicked.connect(remove_item)
        layout.addWidget(permissions_list)
        clear_btn = QPushButton("Clear All")

        def clear_all() -> None:
            try:
                for permission in self.profile.listAllPermissions():
                    permission.reset()
            except Exception:
                pass
            self.site_permissions.clear()
            self.save_settings()
            refresh()

        clear_btn.clicked.connect(clear_all)
        layout.addWidget(clear_btn)
        refresh()
        dialog.exec()

    def apply_site_content(self, browser: QWebEngineView, url: QUrl) -> None:
        """Apply per-site JavaScript/image preferences before the page renders."""
        if self.shutting_down:
            return
        host = url.host().lower()
        prefs = self.site_content_for_browser(browser).get(host, {})
        settings = browser.settings()
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.JavascriptEnabled, bool(prefs.get("javascript", True))
        )
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.AutoLoadImages, bool(prefs.get("images", True))
        )

    def open_site_controls(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        host = browser.url().host().lower()
        if not host or self.is_internal_url(browser.url().toString()):
            QMessageBox.information(self, "Site Controls", "Open a website tab to set per-site controls.")
            return
        private = bool(browser.property("private"))
        content_settings = self.site_content_for_browser(browser)
        prefs = content_settings.get(host, {})

        dialog = QDialog(self)
        dialog.setWindowTitle(f"Site Controls - {host}")
        layout = QVBoxLayout(dialog)
        lifetime = (
            "Private-session controls stay in memory and are never saved to disk."
            if private
            else "Standard-profile controls persist across restarts."
        )
        layout.addWidget(
            QLabel(
                f"Content controls for {host} (reload the page to fully apply):\n"
                f"{lifetime}"
            )
        )
        javascript_check = QCheckBox("Allow JavaScript")
        javascript_check.setChecked(bool(prefs.get("javascript", True)))
        images_check = QCheckBox("Load images")
        images_check.setChecked(bool(prefs.get("images", True)))
        layout.addWidget(javascript_check)
        layout.addWidget(images_check)
        save_btn = QPushButton("Save")
        save_btn.clicked.connect(dialog.accept)
        layout.addWidget(save_btn)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        new_prefs = {"javascript": javascript_check.isChecked(), "images": images_check.isChecked()}
        if all(new_prefs.values()):
            content_settings.pop(host, None)
        else:
            content_settings[host] = new_prefs
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if (
                isinstance(widget, QWebEngineView)
                and bool(widget.property("private")) == private
                and widget.url().host().lower() == host
            ):
                self.apply_site_content(widget, widget.url())
        if not private:
            self.save_settings()
        self.set_status(
            f"Site controls {'held for this private session' if private else 'saved'} "
            f"for {host}"
        )

    def open_extension_inspector(self) -> None:
        """Review a Manifest V3 package without loading or executing it."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Manifest V3 Extension Inspector")
        dialog.resize(760, 520)
        layout = QVBoxLayout(dialog)

        introduction = QLabel(
            "Inspect an unpacked Manifest V3 folder or ZIP before trusting it. "
            "OctoBrowse reads only manifest metadata: it does not install, "
            "extract, load, enable, or execute the extension."
        )
        introduction.setWordWrap(True)
        layout.addWidget(introduction)

        output = QPlainTextEdit()
        output.setReadOnly(True)
        output.setPlainText(
            "Choose a folder, ZIP archive, or the bundled sample to review "
            "declared permissions and site access."
        )
        layout.addWidget(output)

        buttons = QHBoxLayout()
        folder_button = QPushButton("Inspect Folder...")
        zip_button = QPushButton("Inspect ZIP...")
        sample_button = QPushButton("Inspect Sample")
        close_button = QPushButton("Close")
        for button in (
            folder_button,
            zip_button,
            sample_button,
            close_button,
        ):
            buttons.addWidget(button)
        layout.addLayout(buttons)

        def inspect_path(path: str | Path) -> None:
            try:
                manifest = inspect_extension_source(path)
            except ExtensionManifestError as exc:
                output.setPlainText(
                    "Extension inspection failed.\n\n"
                    f"{exc}\n\n"
                    "No extension code was loaded or executed."
                )
                self.set_status("Extension inspection failed")
                return

            description = manifest.description or "No description provided."
            package_label = (
                "ZIP archive"
                if manifest.package_type == "zip"
                else "unpacked folder"
            )
            output.setPlainText(
                f"{extension_review_text(manifest)}\n\n"
                f"Description: {description}\n"
                f"Manifest version: {manifest.manifest_version}\n"
                f"Package: {package_label}\n"
                f"Source: {manifest.source}\n\n"
                "Safety: metadata only. OctoBrowse did not install, extract, "
                "load, enable, or execute this extension."
            )
            self.set_status(f"Inspected extension manifest: {manifest.name}")

        def choose_folder() -> None:
            path = QFileDialog.getExistingDirectory(
                dialog,
                "Select an unpacked Manifest V3 extension",
            )
            if path:
                inspect_path(path)

        def choose_zip() -> None:
            path, _selected_filter = QFileDialog.getOpenFileName(
                dialog,
                "Select a Manifest V3 extension ZIP",
                "",
                "ZIP archives (*.zip)",
            )
            if path:
                inspect_path(path)

        folder_button.clicked.connect(choose_folder)
        zip_button.clicked.connect(choose_zip)
        sample_button.clicked.connect(
            lambda: inspect_path(resource_path("examples/mv3_hello"))
        )
        close_button.clicked.connect(dialog.accept)
        dialog.exec()

    def _read_plugin_manifest(self, path: Path) -> dict[str, Any] | None:
        """Extract MANIFEST from a plugin file without executing any of its code."""
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except (OSError, SyntaxError):
            return None
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "MANIFEST" for target in node.targets
            ):
                try:
                    manifest = ast.literal_eval(node.value)
                except (ValueError, SyntaxError):
                    return None
                if not isinstance(manifest, dict) or not str(manifest.get("name", "")).strip():
                    return None
                permissions = manifest.get("permissions", [])
                if not isinstance(permissions, list):
                    return None
                manifest["permissions"] = [str(p) for p in permissions if str(p) in PLUGIN_PERMISSIONS]
                return manifest
        return None

    def discover_plugins(self) -> list[dict[str, Any]]:
        plugins: list[dict[str, Any]] = []
        if not self.plugins_dir.is_dir():
            return plugins
        for path in sorted(self.plugins_dir.glob("*.py")):
            manifest = self._read_plugin_manifest(path)
            if manifest is not None:
                plugins.append({"path": path, "manifest": manifest})
        return plugins

    @staticmethod
    def _plugin_file_hash(path: Path) -> str:
        try:
            return hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            return ""

    def _ensure_plugin_grants(self, manifest: dict[str, Any], path: Path) -> set[str] | None:
        """Return the granted permission set, prompting the user if needed.

        Grants are bound to the plugin file's content hash, so a different file
        reusing an approved plugin's name (or an edited version of an approved
        plugin) does not silently inherit the old permissions.
        """
        name = str(manifest["name"])
        requested = [p for p in manifest.get("permissions", []) if p in PLUGIN_PERMISSIONS]
        current_hash = self._plugin_file_hash(path)
        record = self.plugin_grants.get(name)
        same_file = bool(record) and record.get("sha256") and record.get("sha256") == current_hash
        granted = set(record.get("permissions", [])) if same_file else set()
        missing = [p for p in requested if p not in granted]
        if not missing and same_file:
            return granted & set(requested) if requested else set()

        prompt_lines = [f"  - {permission}: {PLUGIN_PERMISSIONS[permission]}" for permission in requested]
        changed_note = ""
        if record and not same_file:
            changed_note = (
                "\n\nNote: this file's contents differ from the version you previously "
                "approved under this name, so its permissions must be re-confirmed."
            )
        answer = QMessageBox.question(
            self,
            "Plugin Permissions",
            f"Plugin '{name}' requests these permissions:\n\n"
            + "\n".join(prompt_lines or ["  - (none)"])
            + changed_note
            + "\n\nPython code is not safely sandboxable in-process. These grants document "
            "intended API use, but the plugin has the same local account access as OctoBrowse. "
            "Only continue for code you trust.\n\nGrant and run?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return None
        approved = set(requested)
        self.plugin_grants[name] = {"permissions": sorted(approved), "sha256": current_hash}
        self.save_settings()
        return approved

    def ensure_python_automation_enabled(self) -> bool:
        if self.settings.python_automation_enabled:
            return True
        QMessageBox.warning(
            self,
            "Trusted Python Automation Disabled",
            "Python plugins and extension code have full access to your local account and cannot "
            "be made into a security sandbox inside OctoBrowse.\n\nEnable Developer Mode in "
            "Settings only if you intend to run code you trust.",
        )
        return False

    def run_plugin_file(self, path: Path) -> None:
        if not self.ensure_python_automation_enabled():
            return
        manifest = self._read_plugin_manifest(path)
        if manifest is None:
            QMessageBox.critical(self, "Plugins", f"{path.name} has no valid MANIFEST.")
            return
        granted = self._ensure_plugin_grants(manifest, path)
        if granted is None:
            self.set_status("Plugin run cancelled")
            return
        api = OctoPluginAPI(self, str(manifest["name"]), granted)
        output: list[str] = []

        def plugin_print(*args: object, sep: str = " ", end: str = "\n") -> None:
            output.append(sep.join(str(arg) for arg in args) + end.rstrip("\n"))

        env: dict[str, Any] = {
            "__builtins__": make_safe_builtins(plugin_print),
            "api": api,
            "MANIFEST": manifest,
        }
        try:
            code = path.read_text(encoding="utf-8", errors="replace")
            exec(compile(code, f"<plugin:{path.name}>", "exec"), env, env)
            activate = env.get("activate")
            if callable(activate):
                activate(api)
            self.set_status(f"Plugin '{manifest['name']}' ran")
            if output:
                QMessageBox.information(
                    self, f"Plugin: {manifest['name']}", "\n".join(output)[:4000]
                )
        except Exception as exc:
            QMessageBox.critical(self, "Plugins", f"Plugin '{manifest['name']}' failed: {exc}")

    def install_plugin_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Install Plugin", "", "Python Plugins (*.py)"
        )
        if not file_path:
            return
        source = Path(file_path)
        if self._read_plugin_manifest(source) is None:
            QMessageBox.critical(
                self,
                "Plugins",
                "That file has no valid MANIFEST dict (needs at least a 'name' and a "
                "'permissions' list), so it cannot be installed.",
            )
            return
        try:
            self.plugins_dir.mkdir(parents=True, exist_ok=True)
            (self.plugins_dir / source.name).write_text(
                source.read_text(encoding="utf-8", errors="replace"), encoding="utf-8"
            )
        except OSError as exc:
            QMessageBox.critical(self, "Plugins", f"Could not install plugin: {exc}")
            return
        self.set_status(f"Installed plugin {source.name}")

    def open_plugin_manager(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Plugin Manager")
        dialog.resize(640, 440)
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            QLabel(
                "Plugins are Python files with a MANIFEST and an activate(api) entry point.\n"
                "They are trusted automation, not sandboxed extensions. Developer Mode must be enabled; "
                "declared permissions document intended API use but cannot restrict arbitrary Python."
            )
        )
        plugin_list = QListWidget()
        layout.addWidget(plugin_list)

        def refresh() -> None:
            plugin_list.clear()
            for plugin in self.discover_plugins():
                manifest = plugin["manifest"]
                name = manifest["name"]
                permissions = ", ".join(manifest.get("permissions", [])) or "none"
                granted = ", ".join(self.plugin_grants.get(name, {}).get("permissions", [])) or "none yet"
                item = QListWidgetItem(
                    f"{name} {manifest.get('version', '')}\n"
                    f"    {manifest.get('description', 'No description.')}\n"
                    f"    Requests: {permissions} | Granted: {granted}"
                )
                item.setData(Qt.ItemDataRole.UserRole, str(plugin["path"]))
                plugin_list.addItem(item)
            if not plugin_list.count():
                placeholder = QListWidgetItem("No plugins installed. Use Install Plugin... to add one.")
                placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
                plugin_list.addItem(placeholder)

        def selected_path() -> Path | None:
            item = plugin_list.currentItem()
            data = item.data(Qt.ItemDataRole.UserRole) if item else None
            return Path(str(data)) if data else None

        def run_selected() -> None:
            path = selected_path()
            if path:
                self.run_plugin_file(path)
                refresh()

        def remove_selected() -> None:
            path = selected_path()
            if not path:
                return
            manifest = self._read_plugin_manifest(path)
            try:
                path.unlink()
            except OSError as exc:
                QMessageBox.critical(dialog, "Plugins", f"Could not remove plugin: {exc}")
                return
            if manifest is not None:
                self.plugin_grants.pop(str(manifest["name"]), None)
                self.save_settings()
            refresh()

        def revoke_selected() -> None:
            path = selected_path()
            if not path:
                return
            manifest = self._read_plugin_manifest(path)
            if manifest is not None:
                self.plugin_grants.pop(str(manifest["name"]), None)
                self.save_settings()
            refresh()

        plugin_list.itemDoubleClicked.connect(lambda _item: run_selected())

        buttons = QVBoxLayout()
        for label, handler in (
            ("Run Plugin", run_selected),
            ("Install Plugin...", lambda: (self.install_plugin_file(), refresh())),
            ("Revoke Permissions", revoke_selected),
            ("Remove Plugin", remove_selected),
        ):
            button = QPushButton(label)
            button.clicked.connect(lambda _checked=False, h=handler: h())
            buttons.addWidget(button)
        layout.addLayout(buttons)
        refresh()
        dialog.exec()

    def next_tab(self) -> None:
        count = self.tabs.count()
        if count > 1:
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + 1) % count)

    def previous_tab(self) -> None:
        count = self.tabs.count()
        if count > 1:
            self.tabs.setCurrentIndex((self.tabs.currentIndex() - 1) % count)

    def jump_to_tab(self, number: int) -> None:
        if number == 9:
            self.tabs.setCurrentIndex(self.tabs.count() - 1)
        elif 1 <= number <= self.tabs.count():
            self.tabs.setCurrentIndex(number - 1)

    def toggle_mute_current_tab(self) -> None:
        browser = self.current_browser()
        if browser is not None:
            self.toggle_tab_mute(browser)

    def toggle_tab_mute(self, browser: QWebEngineView) -> None:
        page = browser.page()
        muted = not page.isAudioMuted()
        page.setAudioMuted(muted)
        self.set_status("Tab muted" if muted else "Tab unmuted")

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        old_weather = (self.settings.weather_api_key, self.settings.weather_location)
        old_news_key = self.settings.news_api_key
        old_user_agent = self.settings.user_agent
        self.settings = dialog.to_settings(self.settings)
        self.openai_api_key = self.settings.openai_api_key
        self.apply_privacy_settings()
        if self.settings.user_agent != old_user_agent:
            self.apply_browser_identity(self.profile)
            if self.private_profile is not None:
                self.apply_browser_identity(self.private_profile)
        self.save_settings()
        if (self.settings.weather_api_key, self.settings.weather_location) != old_weather:
            self.update_weather()
        if self.settings.news_api_key != old_news_key:
            self.update_news()

    def show_context_menu(self, position: Any) -> None:
        tab_index = self.tabs.tabBar().tabAt(self.tabs.tabBar().mapFrom(self.tabs, position))
        if tab_index >= 0:
            self.tabs.setCurrentIndex(tab_index)
        menu = QMenu(self)
        reload_action = QAction("Reload Tab", self)
        reload_action.triggered.connect(self.refresh_page)
        menu.addAction(reload_action)

        duplicate_action = QAction("Duplicate Tab", self)
        duplicate_action.triggered.connect(self.duplicate_current_tab)
        menu.addAction(duplicate_action)

        browser = self.current_browser()
        if browser is not None:
            muted = browser.page().isAudioMuted()
            mute_action = QAction("Unmute Tab" if muted else "Mute Tab", self)
            mute_action.triggered.connect(self.toggle_mute_current_tab)
            menu.addAction(mute_action)

            pin_action = QAction(
                "Unpin Tab" if browser.property("pinned") else "Pin Tab (keep active)", self
            )
            pin_action.triggered.connect(self.toggle_pin_current_tab)
            menu.addAction(pin_action)
            menu.addAction("End Split" if self.tabs.active_pair else "Split with Another Tab…", self.toggle_split_view)
            if browser.property("private") is False:
                menu.addAction("Tab Journey…", self.open_tab_journey)
                menu.addAction("Page Map", self.open_page_map)
                menu.addAction("Table Lens", self.open_table_lens)
                if self.tabs.active_pair:
                    menu.addAction("Match Pane Scrolling", self.match_pane_scrolling)

        close_action = QAction("Close Tab", self)
        close_action.triggered.connect(lambda: self.close_tab(self.tabs.currentIndex()))
        menu.addAction(close_action)
        menu.addSeparator()

        workspace_action = QAction("Save All Tabs as Workspace...", self)
        workspace_action.triggered.connect(self.save_current_workspace)
        menu.addAction(workspace_action)

        save_action = QAction("Save Page As...", self)
        save_action.triggered.connect(self.save_page)
        menu.addAction(save_action)

        snapshot_action = QAction("Save Verified Offline Snapshot...", self)
        snapshot_action.triggered.connect(self.save_offline_snapshot)
        menu.addAction(snapshot_action)

        text_action = QAction("Save Page Text…", self)
        text_action.triggered.connect(self.save_page_text)
        menu.addAction(text_action)

        pdf_action = QAction("Save as PDF...", self)
        pdf_action.triggered.connect(self.save_page_as_pdf)
        menu.addAction(pdf_action)

        view_source_action = QAction("View Page Source", self)
        view_source_action.triggered.connect(self.view_page_source)
        menu.addAction(view_source_action)

        open_tab_action = QAction("Open Current Page in New Tab", self)
        open_tab_action.triggered.connect(self.open_in_new_tab)
        menu.addAction(open_tab_action)

        reader_action = QAction("Open Reader View", self)
        reader_action.triggered.connect(self.open_reader_view)
        menu.addAction(reader_action)

        insights_action = QAction("Page Insights", self)
        insights_action.triggered.connect(self.show_page_insights)
        menu.addAction(insights_action)

        bookmark_action = QAction("Add Bookmark", self)
        bookmark_action.triggered.connect(self.add_bookmark)
        menu.addAction(bookmark_action)

        capture_action = QAction("Capture Selection as Note", self)
        capture_action.triggered.connect(self.capture_selection_as_note)
        menu.addAction(capture_action)

        menu.exec(self.tabs.mapToGlobal(position))

    def save_offline_snapshot(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        private_capture = bool(browser.property("private"))
        if private_capture:
            answer = QMessageBox.warning(
                self,
                "Save Private Page Offline",
                "This explicit export writes the private page, its resources, "
                "title, and source URL to disk. OctoBrowse will not add it to "
                "standard download history. The archive may contain signed-in "
                "or otherwise sensitive page content.\n\nContinue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.set_status("Private snapshot cancelled")
                return

        default_dir = (
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.DocumentsLocation
            )
            or str(Path.home())
        )
        default_name = snapshot_filename(
            browser.page().title()
            or self.tabs.tabText(self.tabs.indexOf(browser))
        )
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Verified Offline Snapshot",
            str(Path(default_dir) / default_name),
            "MHTML Web Archives (*.mhtml *.mht)",
        )
        if not file_path:
            return
        if Path(file_path).suffix.lower() not in {".mhtml", ".mht"}:
            file_path = f"{file_path}.mhtml"
        self.start_offline_snapshot(browser, file_path)

    def start_offline_snapshot(
        self,
        browser: QWebEngineView,
        file_path: str,
    ) -> None:
        """Start Qt's asynchronous complete-page MHTML save."""

        target = Path(file_path)
        if not target.parent.is_dir():
            QMessageBox.warning(
                self,
                "Save Offline Snapshot",
                f"The destination folder does not exist:\n{target.parent}",
            )
            return
        target_key = os.path.normcase(str(target.resolve(strict=False)))
        if target_key in self.snapshot_targets_in_progress:
            QMessageBox.information(
                self,
                "Save Offline Snapshot",
                "A snapshot is already being saved to that destination.",
            )
            return
        try:
            source_page = browser.page()
            existing_token = str(
                source_page.property("pending_snapshot_token") or ""
            )
        except RuntimeError:
            return
        if existing_token and existing_token in self.pending_snapshot_saves:
            QMessageBox.information(
                self,
                "Save Offline Snapshot",
                "This page already has a snapshot request in progress.",
            )
            return
        snapshot_token = f"snapshot-{time.time_ns()}-{id(source_page)}"
        request = {
            "path": str(target),
            "target_key": target_key,
            "source_url": browser.url().toString(),
            "source_title": (
                source_page.title()
                or self.tabs.tabText(self.tabs.indexOf(browser))
                or target.stem
            ),
            "captured_at": time.time(),
            "private_capture": bool(browser.property("private")),
            "octobrowse_version": OCTO_BROWSER_VERSION,
            "chromium_version": qWebEngineChromiumVersion(),
            "snapshot_token": snapshot_token,
            "source_page": source_page,
        }
        source_page.setProperty("pending_snapshot_token", snapshot_token)
        self.pending_snapshot_saves[snapshot_token] = request
        self.snapshot_targets_in_progress.add(target_key)
        source_page.destroyed.connect(
            lambda _object=None, token=snapshot_token: self.cancel_pending_snapshot(
                token
            )
        )
        try:
            source_page.save(
                str(target),
                QWebEngineDownloadRequest.SavePageFormat.MimeHtmlSaveFormat,
            )
        except Exception as exc:
            self.pending_snapshot_saves.pop(snapshot_token, None)
            self.finish_snapshot_target(request)
            try:
                source_page.setProperty("pending_snapshot_token", "")
            except RuntimeError:
                pass
            QMessageBox.critical(
                self,
                "Save Offline Snapshot",
                f"Could not start the snapshot: {exc}",
            )
            return
        QTimer.singleShot(
            30_000,
            lambda token=snapshot_token: self.expire_pending_snapshot(token),
        )
        self.set_status(f"Saving offline snapshot: {target.name}")

    def expire_pending_snapshot(self, snapshot_token: str) -> None:
        request = self.pending_snapshot_saves.pop(snapshot_token, None)
        if request is None:
            return
        source_page = request.get("source_page")
        try:
            if source_page is not None:
                source_page.setProperty("pending_snapshot_token", "")
        except RuntimeError:
            pass
        self.finish_snapshot_target(request)
        self.set_status("Offline snapshot request timed out")

    def cancel_pending_snapshot(self, snapshot_token: str) -> None:
        request = self.pending_snapshot_saves.pop(snapshot_token, None)
        if request is None:
            return
        self.finish_snapshot_target(request)
        try:
            self.set_status("Offline snapshot cancelled because its page closed")
        except RuntimeError:
            pass

    def finish_snapshot_target(self, request: dict[str, Any]) -> None:
        request.pop("source_page", None)
        target_key = request.get("target_key")
        if isinstance(target_key, str):
            self.snapshot_targets_in_progress.discard(target_key)

    def verify_offline_snapshot(self) -> None:
        default_dir = (
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.DocumentsLocation
            )
            or str(Path.home())
        )
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Verify Offline Snapshot",
            default_dir,
            "Offline Snapshots (*.mhtml *.mht *.json);;All Files (*)",
        )
        if not file_path:
            return
        worker = SnapshotVerificationWorker(file_path, self)
        worker.completed.connect(self.show_snapshot_verification)
        worker.failed.connect(self.show_snapshot_verification_error)
        worker.finished.connect(
            lambda worker=worker: self.finish_snapshot_worker(worker)
        )
        self.snapshot_workers.append(worker)
        worker.start()
        self.set_status(f"Verifying snapshot: {Path(file_path).name}")

    def show_snapshot_verification(self, result: SnapshotVerification) -> None:
        if not isinstance(result, SnapshotVerification):
            QMessageBox.warning(
                self,
                "Verify Offline Snapshot",
                "Snapshot verification returned an invalid result.",
            )
            return
        if not result.valid:
            QMessageBox.warning(
                self,
                "Snapshot Integrity Failed",
                result.reason,
            )
            self.set_status("Snapshot integrity check failed")
            return

        manifest = result.manifest if isinstance(result.manifest, dict) else {}
        archive_value = manifest.get("archive")
        source_value = manifest.get("source")
        capture_value = manifest.get("capture")
        archive_record = archive_value if isinstance(archive_value, dict) else {}
        source = source_value if isinstance(source_value, dict) else {}
        capture = capture_value if isinstance(capture_value, dict) else {}
        title = str(source.get("title") or "Untitled snapshot")[:512]
        source_url = str(source.get("url") or "")[:2048]
        digest = str(archive_record.get("sha256") or "")
        captured_at = str(capture.get("created_at") or "")
        details = [
            result.reason,
            "This checks the archive against its adjacent sidecar; it is not a digital signature.",
            "",
            f"Title: {title}",
        ]
        if source_url:
            details.append(f"Source: {source_url}")
        if captured_at:
            details.append(f"Captured: {captured_at}")
        details.extend(
            [
                f"Archive: {result.archive_path.name if result.archive_path else ''}",
                f"SHA-256: {digest}",
            ]
        )
        QMessageBox.information(
            self,
            "Snapshot Integrity Verified",
            "\n".join(details),
        )
        self.set_status("Snapshot integrity verified")

    def show_snapshot_verification_error(self, error: str) -> None:
        QMessageBox.warning(
            self,
            "Snapshot Verification Failed",
            f"The snapshot could not be verified:\n{str(error)[:2000]}",
        )
        self.set_status("Snapshot verification failed")

    def finish_snapshot_worker(self, worker: QThread) -> None:
        if worker in self.snapshot_workers:
            self.snapshot_workers.remove(worker)
        worker.deleteLater()

    def save_page(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Page As", "", "HTML Files (*.html)")
        if file_path:
            browser.page().toHtml(lambda html: self.write_html(file_path, html))

    def save_page_as_pdf(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        default_name = re.sub(
            r'[<>:"/\\|?*]+',
            "_",
            browser.page().title() or "OctoBrowse page",
        ).strip(" ._")
        file_path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "Save Page as PDF",
            f"{default_name or 'OctoBrowse page'}.pdf",
            "PDF Documents (*.pdf)",
        )
        if not file_path:
            return
        if not file_path.lower().endswith(".pdf"):
            file_path = f"{file_path}.pdf"
        browser.page().printToPdf(file_path)
        self.set_status("Printing page to PDF...")

    def handle_pdf_printed(self, file_path: str, success: bool) -> None:
        if success:
            self.set_status(f"Saved PDF: {file_path}")
        else:
            QMessageBox.warning(
                self,
                "Save as PDF",
                f"Could not save the PDF to:\n{file_path}",
            )
            self.set_status("PDF export failed")

    def write_html(self, file_path: str, html: str) -> None:
        try:
            Path(file_path).write_text(html, encoding="utf-8")
            QMessageBox.information(self, "Save Page", "Page saved successfully.")
        except Exception as exc:
            QMessageBox.critical(self, "Save Page", f"Failed to save page: {exc}")

    def view_page_source(self) -> None:
        browser = self.current_browser()
        if browser:
            browser.page().toHtml(self.show_source_code)

    def show_source_code(self, html: str) -> None:
        source_window = QDialog(self)
        source_window.setWindowTitle("Page Source")
        source_window.setModal(True)
        source_window.resize(900, 650)
        layout = QVBoxLayout(source_window)
        source_edit = QPlainTextEdit()
        source_edit.setPlainText(html)
        source_edit.setReadOnly(True)
        layout.addWidget(source_edit)
        source_window.exec()

    def open_in_new_tab(self) -> None:
        browser = self.current_browser()
        if browser:
            self.add_tab(browser.url(), "New Tab", private=bool(browser.property("private")))

    def toggle_panel(self, widget: QWidget) -> None:
        if widget.isVisible():
            for panel in self.side_panels:
                panel.hide()
            self.apply_panel_split(None)
            self._sync_rail_selection()
            self.set_status("Panel closed")
            self.tabs.setFocus()
            return

        self.open_panel(widget)

    def open_panel(self, widget: QWidget, status: str | None = None) -> None:
        for panel in self.side_panels:
            panel.hide()
        widget.show()
        widget.raise_()
        self.apply_panel_split(widget)
        self._sync_rail_selection()
        widget.setFocus()
        self.set_status(status or f"{self.panel_title(widget)} opened")

    def apply_panel_split(self, widget: QWidget | None) -> None:
        total_width = max(self.splitter.width(), self.width(), 900)
        sizes = [0 for _index in range(self.splitter.count())]
        tab_index = self.splitter.indexOf(self.tabs)
        if tab_index >= 0:
            sizes[tab_index] = total_width

        if widget is not None:
            panel_index = self.splitter.indexOf(widget)
            panel_width = max(346 if widget is vars(self).get("board_panel") else 280, min(460, total_width // 3))
            if tab_index >= 0:
                sizes[tab_index] = max(520, total_width - panel_width)
            if panel_index >= 0:
                sizes[panel_index] = panel_width

        self.splitter.setSizes(sizes)

    def panel_title(self, widget: QWidget) -> str:
        for panel, title in (
            (self.notes_sidebar, "Notes"),
            (vars(self).get("board_panel"), "Research boards"),
            (self.calendar_sidebar, "Calendar"),
            (self.todo_sidebar, "Tasks"),
            (self.history_sidebar, "History"),
            (self.news_sidebar, "News"),
            (self.downloads_sidebar, "Downloads"),
            (self.reading_sidebar, "Reading list"),
            (self.bookmarks_sidebar, "Bookmarks"),
            (self.extension_tab, "Extensions"),
        ):
            if widget is panel:
                return title
        return "Panel"

    def toggle_extensions(self) -> None:
        self.toggle_panel(self.extension_tab)

    def run_extension(self) -> None:
        if not self.ensure_python_automation_enabled():
            return
        code = self.extension_tab.toPlainText().strip()
        if not code:
            return
        output: list[str] = []

        def safe_print(*args: object, sep: str = " ", end: str = "\n") -> None:
            output.append(sep.join(str(arg) for arg in args) + end.rstrip("\n"))

        env = {
            "__builtins__": make_safe_builtins(safe_print),
            "browser": self,
            "current_tab": self.current_browser(),
            "QUrl": QUrl,
        }
        try:
            exec(compile(code, "<octobrowse-extension>", "exec"), env, env)
            message = "\n".join(line for line in output if line) or "Extension executed successfully."
            QMessageBox.information(self, "Extension", message[:4000])
        except Exception as exc:
            QMessageBox.critical(self, "Extension", f"Failed to run extension: {exc}")

    def run_trusted_extension(self) -> None:
        if not self.ensure_python_automation_enabled():
            return
        code = self.extension_tab.toPlainText().strip()
        if not code:
            return
        answer = QMessageBox.warning(
            self,
            "Trusted Extension",
            "This runs extension code with full Python access, matching the original prototype behavior. Only run code you wrote or fully trust.",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Ok:
            return
        try:
            exec(
                compile(code, "<octobrowse-trusted-extension>", "exec"),
                {"browser": self, "current_tab": self.current_browser(), "__builtins__": __builtins__},
                {},
            )
            QMessageBox.information(self, "Trusted Extension", "Extension executed successfully.")
        except Exception as exc:
            QMessageBox.critical(self, "Trusted Extension", f"Failed to run extension: {exc}")

    def research_note_by_id(self, note_id: str) -> dict[str, Any] | None:
        return next(
            (note for note in self.notes if str(note.get("id", "")) == note_id),
            None,
        )

    def refresh_notes_sidebar(self, selected_id: str = "") -> None:
        self.notes_sidebar.clear()
        selected_item: QListWidgetItem | None = None
        for note in sorted(
            self.notes,
            key=lambda item: float(item.get("updated_at", 0)),
            reverse=True,
        ):
            title = str(note.get("title") or note.get("url") or "Research note")
            preview = str(note.get("body") or note.get("quote") or "")
            preview = " ".join(preview.split())
            if len(preview) > 110:
                preview = f"{preview[:107]}..."
            label = title if not preview else f"{title}\n{preview}"
            item = QListWidgetItem(label)
            note_id = str(note.get("id", ""))
            item.setData(Qt.ItemDataRole.UserRole, note_id)
            tooltip = "\n".join(
                part
                for part in (
                    str(note.get("url", "")),
                    str(note.get("quote", "")),
                )
                if part
            )
            if tooltip:
                item.setToolTip(tooltip)
            self.notes_sidebar.addItem(item)
            if note_id == selected_id:
                selected_item = item
        if selected_item is not None:
            self.notes_sidebar.setCurrentItem(selected_item)

    def research_source_is_persistable(
        self,
        url: str,
        *,
        source_private: bool = False,
        show_message: bool = True,
    ) -> bool:
        reason = ""
        if source_private:
            reason = "Private-tab content cannot be saved to persistent research notes."
        elif url and self.is_internal_url(url):
            reason = "Internal browser pages cannot be saved as persistent research notes."
        if not reason:
            return True
        self.set_status(reason)
        if show_message:
            QMessageBox.information(self, "Research Notes", reason)
        return False

    def save_research_note(
        self,
        *,
        url: str,
        title: str,
        quote: str = "",
        body: str = "",
        kind: str = "page",
        source_private: bool = False,
        note_id: str | None = None,
        anchors: list[dict[str, Any]] | None = None,
        add_to_board: bool = False,
    ) -> dict[str, Any] | None:
        """Central persistence path for manual, AI, and plugin research notes."""
        if not self.research_source_is_persistable(
            url, source_private=source_private
        ):
            return None
        try:
            note = make_research_note(
                url,
                title,
                quote,
                body,
                kind=kind,
                note_id=note_id,
                anchors=anchors,
            )
        except ValueError as exc:
            QMessageBox.information(self, "Research Notes", str(exc))
            return None

        existing_index = next(
            (
                index
                for index, existing in enumerate(self.notes)
                if str(existing.get("id", "")) == str(note_id or "")
            ),
            None,
        )
        previous_notes = self.notes
        previous_boards = self.settings.boards
        if existing_index is None and len(self.notes) >= MAX_RESEARCH_NOTES:
            answer = QMessageBox.question(
                self,
                "Research notes full",
                f"All {MAX_RESEARCH_NOTES} note slots are in use. Replace the oldest note and remove its board cards?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return None
        self.notes = list(previous_notes)
        if existing_index is None:
            self.notes.append(note)
            status = "Saved research note"
        else:
            note["created_at"] = float(
                self.notes[existing_index].get("created_at", note["created_at"])
            )
            self.notes[existing_index] = note
            status = "Updated research note"
        self.notes = normalize_research_notes(self.notes)
        note = self.notes[existing_index if existing_index is not None else -1]
        boards = previous_boards.retain(self.notes)
        if add_to_board:
            boards = boards.update(boards.current.add([note["id"]]))
        self.settings.boards = boards
        if self.save_settings() is False:
            self.notes = previous_notes
            self.settings.boards = previous_boards
            self.refresh_current_dashboard()
            return None
        self.refresh_notes_sidebar(str(note["id"]))
        if (panel := vars(self).get("board_panel")) is not None:
            panel.notes_changed()
        self.rebuild_library_index()
        self.set_status(status)
        return self.research_note_by_id(str(note["id"]))

    @cached_property
    def board_panel(self) -> BoardPanel:
        """Create the card list only on first use. Board data lives independently in settings."""
        from octobrowse_ui.boards import BoardPanel

        panel = BoardPanel(self)
        panel.apply_colors(self.colors)
        self.side_panels.insert(1, panel)
        self.splitter.insertWidget(self.splitter.indexOf(self.notes_sidebar) + 1, panel)
        self._panel_actions[panel] = self._rail_actions["boards"]
        return panel

    def _notify_board_navigation(self) -> None:
        if (panel := vars(self).get("board_panel")) is not None:
            panel.page_changed()

    def review_research_board(self) -> None:
        self.board_panel.review_board()

    def open_evidence_trails(self, *, note_id: str = "") -> None:
        from octobrowse_ui.trail_view import show_trails

        show_trails(self, note_id=note_id)

    def open_guided_transfer(self) -> None:
        from octobrowse_ui.trail_exchange import receive_board
        from octobrowse_ui.trail_tools import standard

        if standard(self):
            receive_board(self)
        else:
            self.set_status("Guided Transfer is available in a standard tab.")

    def toggle_boards(self) -> None:
        self.toggle_panel(self.board_panel)

    def highlight_to_board(self) -> None:
        self.board_panel.marks.capture()

    def open_quote_history(self, note_id: str, *, quote_index: int = 0) -> None:
        from octobrowse_ui.quote_history import QuoteHistoryDialog

        note = self.research_note_by_id(note_id)
        if note:
            dialog = QuoteHistoryDialog(self, note, quote_index=quote_index)
            dialog.exec()
            if dialog.chosen_id is not None:
                self.open_saved_pages(copy_id=dialog.chosen_id)
            dialog.deleteLater()

    def add_note_for_page(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        self.open_research_capture_dialog(browser, quote="")

    def capture_selection_as_note(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        if reader_session(browser) is not None:
            self.reader_bar.capture()
            return
        quote = browser.page().selectedText().strip()[:MAX_NOTE_QUOTE_CHARS]
        if not self.research_source_is_persistable(
            browser.url().toString(), source_private=bool(browser.property("private")),
        ):
            return
        if not quote:
            self.open_research_capture_dialog(browser, quote="")
            return

        def capture(readable: ReadablePage) -> None:
            if self.current_browser() is not browser:
                return
            anchor = capture_quote_anchor(readable.text, quote)
            self.open_research_capture_dialog(
                browser, quote=quote, anchors=[anchor.to_dict()] if anchor else None,
            )

        self.extract_readable_page(browser, capture)

    def open_research_capture_dialog(
        self,
        browser: QWebEngineView | None,
        *,
        quote: str,
        existing_note: dict[str, Any] | None = None,
        anchors: list[dict[str, Any]] | None = None,
        saved_copy: SavedPage | None = None,
        from_board: bool = False,
    ) -> None:
        editing = existing_note is not None
        if editing:
            source_url = str(existing_note.get("url", ""))
            source_title = str(existing_note.get("title", ""))
            source_private = False
            quote = str(existing_note.get("quote", ""))
            body_text = str(existing_note.get("body", ""))
            anchors = existing_note.get("anchors")
        elif saved_copy:
            source_url = saved_copy.page.url
            source_title = saved_copy.page.title
            source_private = False
            body_text = f"From offline copy #{saved_copy.id} saved {saved_copy.timestamp}."
        else:
            if browser is None:
                return
            reader = reader_session(browser)
            source_url = reader.url if reader and web_key(reader.url) else research_url(browser.url())
            source_title = (
                (reader.title if reader else browser.page().title())
                or self.tabs.tabText(self.tabs.indexOf(browser)).replace("Private - ", "")
                or source_url
            )
            source_private = bool(browser.property("private"))
            body_text = reader.saved if reader else ""
            if not self.research_source_is_persistable(
                source_url, source_private=source_private
            ):
                return

        dialog = QDialog(self)
        dialog.setWindowTitle("Edit Research Note" if editing else "Capture Research Note")
        dialog.resize(680, 560)
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        title_input = QLineEdit(source_title)
        source_input = QLineEdit(source_url)
        source_input.setReadOnly(True)
        form.addRow("Title:", title_input)
        form.addRow("Source:", source_input)
        layout.addLayout(form)

        layout.addWidget(QLabel("Selected quote"))
        quote_input = QPlainTextEdit(quote)
        quote_input.setReadOnly(True)
        quote_input.setPlaceholderText("No text selected — this will be a page note.")
        quote_input.setMaximumHeight(150)
        layout.addWidget(quote_input)
        layout.addWidget(QLabel("Your notes"))
        body_input = QPlainTextEdit(body_text)
        body_input.setPlaceholderText("Add context, interpretation, or next steps...")
        layout.addWidget(body_input)
        board = self.settings.boards.current
        already_linked = bool(editing and any(c.note_id == existing_note["id"] for c in board.cards))
        link = QCheckBox("Add to current research board")
        link.setToolTip(html.escape(board.name))
        link.setVisible(not already_linked)
        layout.addWidget(link)

        buttons = QHBoxLayout()
        save_button = QPushButton("Update Note" if editing else "Save Note")
        cancel_button = QPushButton("Cancel")

        def save_capture() -> None:
            saved = self.save_research_note(
                url=source_url,
                title=title_input.text(),
                quote=quote_input.toPlainText(),
                body=body_input.toPlainText(),
                kind=str(existing_note.get("kind", "page")) if editing else "selection" if quote else "page",
                source_private=source_private,
                note_id=str(existing_note.get("id", "")) if editing else None,
                anchors=anchors,
                add_to_board=link.isChecked(),
            )
            if saved is not None:
                dialog.accept()
                if from_board or link.isChecked():
                    self.board_panel.reveal(saved["id"])
                    return
                self.open_panel(
                    self.notes_sidebar,
                    status="Research note saved",
                )

        save_button.clicked.connect(save_capture)
        cancel_button.clicked.connect(dialog.reject)
        buttons.addStretch(1)
        buttons.addWidget(save_button)
        buttons.addWidget(cancel_button)
        layout.addLayout(buttons)
        body_input.setFocus()
        dialog.exec()
        dialog.deleteLater()

    def open_research_note(self, note_id: str) -> None:
        note = self.research_note_by_id(note_id)
        if note is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(str(note.get("title") or "Research Note"))
        dialog.resize(720, 560)
        layout = QVBoxLayout(dialog)
        source = str(note.get("url", ""))
        if source:
            source_label = QLineEdit(source)
            source_label.setReadOnly(True)
            layout.addWidget(source_label)
        content = QPlainTextEdit()
        content.setReadOnly(True)
        content.setPlainText(
            "\n\n".join(
                section
                for section in (
                    f"Quoted text\n\n{note.get('quote', '')}" if note.get("quote") else "",
                    f"Notes\n\n{note.get('body', '')}" if note.get("body") else "",
                )
                if section
            )
        )
        layout.addWidget(content)
        related = QHBoxLayout()
        add_card = QPushButton("Show on board" if any(
            card.note_id == note_id for card in self.settings.boards.current.cards
        ) else "Add to board")
        add_card.setToolTip(self.settings.boards.current.name)
        add_card.clicked.connect(lambda: (dialog.accept(), self.board_panel.add([note_id])))
        trace = QPushButton("Quote history")
        trace.setEnabled(bool(web_key(source) and source_quotes([note], source)))
        trace.clicked.connect(lambda: self.open_quote_history(note_id))
        related.addWidget(add_card)
        related.addWidget(trace)
        related.addStretch()
        layout.addLayout(related)
        buttons = QHBoxLayout()
        open_button = QPushButton("Open Source")
        check_button = QPushButton("Check Quotes")
        check_button.setEnabled(bool(source and (note.get("quote") or note.get("anchors"))))
        check_button.setToolTip("Open the source in a standard tab, then check saved quotes against its current text.")
        edit_button = QPushButton("Edit")
        copy_button = QPushButton("Copy Markdown")
        delete_button = QPushButton("Delete")
        close_button = QPushButton("Close")
        open_button.setEnabled(bool(source))
        open_button.clicked.connect(
            lambda: self.add_tab(QUrl(source), "Research Source", private=False)
        )

        def check_note() -> None:
            dialog.accept()
            self.check_saved_quotes(note_id=note_id)

        check_button.clicked.connect(check_note)

        def edit_note() -> None:
            dialog.accept()
            QTimer.singleShot(
                0,
                lambda: self.open_research_capture_dialog(
                    None,
                    quote=str(note.get("quote", "")),
                    existing_note=note,
                ),
            )

        edit_button.clicked.connect(edit_note)
        copy_button.clicked.connect(lambda: self.copy_research_note_markdown(note_id))
        delete_button.clicked.connect(
            lambda: dialog.accept() if self.delete_research_note(note_id) else None
        )
        close_button.clicked.connect(dialog.accept)
        for button in (
            open_button,
            check_button,
            edit_button,
            copy_button,
            delete_button,
            close_button,
        ):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        dialog.exec()

    def copy_research_note_markdown(self, note_id: str) -> None:
        note = self.research_note_by_id(note_id)
        if note is None:
            return
        QApplication.clipboard().setText(research_note_to_markdown(note))
        self.set_status("Copied research note as Markdown")

    def delete_research_note(self, note_id: str) -> bool:
        note = self.research_note_by_id(note_id)
        if note is None:
            return False
        answer = QMessageBox.question(
            self,
            "Delete Research Note",
            f"Delete '{note.get('title') or 'Research note'}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        previous_notes = self.notes
        self.notes = [
            item for item in self.notes if str(item.get("id", "")) != note_id
        ]
        panel = vars(self).get("board_panel")
        boards = getattr(vars(self).get("settings"), "boards", None)
        if boards is not None:
            self.settings.boards = boards.retain(self.notes)
        if self.save_settings() is False:
            self.notes = previous_notes
            if boards is not None:
                self.settings.boards = boards
            self.refresh_current_dashboard()
            return False
        self.refresh_notes_sidebar()
        if panel is not None:
            panel.notes_changed()
        self.rebuild_library_index()
        self.set_status("Deleted research note")
        return True

    def show_notes_context_menu(self, position: Any) -> None:
        item = self.notes_sidebar.itemAt(position)
        if item is None:
            return
        note_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        note = self.research_note_by_id(note_id)
        if note is None:
            return
        menu = QMenu(self)
        view_action = menu.addAction("View Note")
        source_action = menu.addAction("Open Source")
        board_action = menu.addAction("Show on Board" if any(
            card.note_id == note_id for card in self.settings.boards.current.cards
        ) else "Add to Board")
        history_action = menu.addAction("Quote History")
        history_action.setEnabled(bool(web_key(note["url"]) and source_quotes([note], note["url"])))
        edit_action = menu.addAction("Edit")
        copy_action = menu.addAction("Copy Markdown")
        delete_action = menu.addAction("Delete")
        source_action.setEnabled(bool(note.get("url")))
        selected = menu.exec(self.notes_sidebar.mapToGlobal(position))
        if selected is view_action:
            self.open_research_note(note_id)
        elif selected is board_action:
            self.board_panel.add([note_id])
        elif selected is history_action:
            self.open_quote_history(note_id)
        elif selected is source_action:
            self.add_tab(QUrl(str(note["url"])), "Research Source", private=False)
        elif selected is edit_action:
            self.open_research_capture_dialog(
                None,
                quote=str(note.get("quote", "")),
                existing_note=note,
            )
        elif selected is copy_action:
            self.copy_research_note_markdown(note_id)
        elif selected is delete_action:
            self.delete_research_note(note_id)

    def add_todo_item(self) -> None:
        task, ok = QInputDialog.getText(self, "Add Task", "Enter a task:")
        if ok and task.strip():
            text = task.strip()
            self.todos.append(text)
            self.todo_sidebar.addItem(QListWidgetItem(text))
            self.open_panel(self.todo_sidebar, status="Task added")
            self.save_settings()

    def remove_todo_item(self, item: QListWidgetItem) -> None:
        row = self.todo_sidebar.row(item)
        if row >= 0:
            self.todo_sidebar.takeItem(row)
        try:
            self.todos.remove(item.text())
        except ValueError:
            pass
        self.save_settings()

    def toggle_bookmarks(self) -> None:
        self.toggle_panel(self.bookmarks_sidebar)

    def add_bookmark(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        url = browser.url().toString()
        if url in self.bookmarks:
            QMessageBox.information(self, "Bookmark Exists", "This bookmark already exists.")
            return
        self.bookmarks.append(url)
        self.bookmarks_sidebar.addItem(QListWidgetItem(url))
        self.save_settings()
        QMessageBox.information(self, "Bookmark Added", f"Bookmark added: {url}")

    def add_to_reading_list(self) -> None:
        browser = self.current_browser()
        if not browser:
            return
        url = browser.url().toString()
        if self.is_internal_url(url):
            self.set_status("Internal pages are not added to the reading list")
            return
        if url in self.reading_list:
            self.set_status("Already in reading list")
            return
        self.reading_list.append(url)
        self.reading_sidebar.addItem(QListWidgetItem(url))
        self.save_settings()
        self.set_status("Added to reading list")

    def load_reading_item(self, item: QListWidgetItem) -> None:
        self.add_tab(QUrl(item.text()), "Reading")

    def show_reading_context_menu(self, position: Any) -> None:
        item = self.reading_sidebar.itemAt(position)
        if not item:
            return
        menu = QMenu(self)
        open_action = QAction("Open", self)
        open_action.triggered.connect(lambda: self.load_reading_item(item))
        menu.addAction(open_action)
        add_beside_action(menu, self, QUrl(item.text()))
        remove_action = QAction("Remove Reading Item", self)
        remove_action.triggered.connect(lambda: self.remove_reading_item(item))
        menu.addAction(remove_action)
        menu.exec(self.reading_sidebar.mapToGlobal(position))

    def remove_reading_item(self, item: QListWidgetItem) -> None:
        url = item.text()
        row = self.reading_sidebar.row(item)
        if row >= 0:
            self.reading_sidebar.takeItem(row)
        if url in self.reading_list:
            self.reading_list.remove(url)
        self.save_settings()
        self.set_status("Reading item removed")

    def load_bookmark(self, item: QListWidgetItem) -> None:
        self.url_bar.setText(item.text())
        self.navigate_to_url()

    def show_bookmarks_context_menu(self, position: Any) -> None:
        item = self.bookmarks_sidebar.itemAt(position)
        if not item:
            return
        menu = QMenu(self)
        open_action = QAction("Open", self)
        open_action.triggered.connect(lambda: self.load_bookmark(item))
        menu.addAction(open_action)
        new_tab_action = QAction("Open in New Tab", self)
        new_tab_action.triggered.connect(lambda: self.add_tab(QUrl(item.text()), "Bookmark"))
        menu.addAction(new_tab_action)
        add_beside_action(menu, self, QUrl(item.text()))
        remove_action = QAction("Remove Bookmark", self)
        remove_action.triggered.connect(lambda: self.remove_bookmark(item))
        menu.addAction(remove_action)
        menu.exec(self.bookmarks_sidebar.mapToGlobal(position))

    def remove_bookmark(self, item: QListWidgetItem) -> None:
        url = item.text()
        row = self.bookmarks_sidebar.row(item)
        if row >= 0:
            self.bookmarks_sidebar.takeItem(row)
        if url in self.bookmarks:
            self.bookmarks.remove(url)
        self.save_settings()
        self.set_status("Bookmark removed")

    def show_history_context_menu(self, position: Any) -> None:
        item = self.history_sidebar.itemAt(position)
        if not item:
            return
        menu = QMenu(self)
        open_action = QAction("Open", self)
        open_action.triggered.connect(lambda: self.load_history_url(item))
        menu.addAction(open_action)
        new_tab_action = QAction("Open in New Tab", self)
        new_tab_action.triggered.connect(
            lambda: self.add_tab(QUrl(str(item.data(Qt.ItemDataRole.UserRole) or item.text())), "History")
        )
        menu.addAction(new_tab_action)
        add_beside_action(menu, self, QUrl(str(item.data(Qt.ItemDataRole.UserRole) or item.text())))
        remove_action = QAction("Remove History Entry", self)
        remove_action.triggered.connect(lambda: self.remove_history_entry(item))
        menu.addAction(remove_action)
        menu.exec(self.history_sidebar.mapToGlobal(position))

    def remove_history_entry(self, item: QListWidgetItem) -> None:
        url = str(item.data(Qt.ItemDataRole.UserRole) or item.text())
        self._drop_history_item(url)
        entry = self._history_index.pop(url, None)
        if entry is not None and entry in self.history:
            self.history.remove(entry)
        self.history_db.remove(url)
        self.closed_tabs = [tab for tab in self.closed_tabs if tab["url"] != url]
        self.rebuild_library_index()
        self.refresh_address_suggestions()
        self.set_status("History entry removed")

    def manage_passwords(self) -> None:
        if not self.password_manager.available():
            QMessageBox.critical(
                self, "Passwords", optional_deps.install_hint("cryptography.fernet")
            )
            return
        browser = self.current_browser()
        if not browser:
            return
        url = browser.url().toString()
        password = self.password_manager.get_password(url) or ""

        dialog = QDialog(self)
        dialog.setWindowTitle("Session Password")
        layout = QFormLayout(dialog)
        password_input = QLineEdit(password)
        password_input.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addRow("Password:", password_input)
        save_btn = QPushButton("Save")
        save_btn.clicked.connect(lambda: self.save_session_password(url, password_input.text(), dialog))
        layout.addRow(save_btn)
        dialog.exec()

    def save_session_password(self, url: str, password: str, dialog: QDialog) -> None:
        try:
            self.password_manager.save_password(url, password)
            dialog.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Passwords", str(exc))

    def save_settings(self) -> bool:
        self.settings.openai_api_key = self.openai_api_key
        self.settings.ad_block_enabled = self.ad_block_enabled
        self.session_snapshot = self.get_session_snapshot()
        try:
            self.store.save(
                self.settings,
                self.bookmarks,
                self.notes,
                self.todos,
                self.session_snapshot,
                self.reading_list,
                self.site_permissions,
                self.site_content,
                self.downloads_history,
                self.plugin_grants,
                self.workspaces,
            )
        except OSError as exc:
            QMessageBox.warning(self, "Settings", f"Could not save settings: {exc}")
            return False
        finally:
            self.refresh_address_suggestions()
            self.refresh_current_dashboard()
        return True

    def keyPressEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Escape and self.find_bar.isVisible():
            self.toggle_find_bar()
        elif event.key() == Qt.Key.Key_F11:
            self.toggle_fullscreen()
        elif event.key() == Qt.Key.Key_F5:
            self.refresh_page()
        elif event.key() == Qt.Key.Key_Backspace:
            self.navigate_back()
        elif event.key() == Qt.Key.Key_L and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.url_bar.setFocus()
            self.url_bar.selectAll()
        elif event.key() == Qt.Key.Key_K and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.open_command_palette()
        elif event.key() == Qt.Key.Key_F and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.toggle_find_bar()
        elif event.key() == Qt.Key.Key_D and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.add_bookmark()
        elif event.key() == Qt.Key.Key_H and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.toggle_panel(self.history_sidebar)
        elif event.key() == Qt.Key.Key_J and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.toggle_panel(self.downloads_sidebar)
        elif event.key() == Qt.Key.Key_T and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.add_tab(QUrl(self.settings.homepage), "New Tab")
        elif event.key() == Qt.Key.Key_T and event.modifiers() == (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
        ):
            self.reopen_closed_tab()
        elif event.key() == Qt.Key.Key_W and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.close_tab(self.tabs.currentIndex())
        elif event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal) and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.zoom_in()
        elif event.key() == Qt.Key.Key_Minus and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.zoom_out()
        else:
            super().keyPressEvent(event)

    def _quiesce_webengine(self) -> None:
        """Destroy pages before profiles and suppress callbacks during teardown."""
        self.tabs.blockSignals(True)
        browsers: list[QWebEngineView] = []
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if not isinstance(widget, QWebEngineView):
                continue
            try:
                widget.blockSignals(True)
                widget.page().blockSignals(True)
                widget.stop()
            except RuntimeError:
                # A WebEngine object may already be queued for deletion.
                continue
            browsers.append(widget)

        for browser in browsers:
            try:
                index = self.tabs.indexOf(browser)
                if index >= 0:
                    self.tabs.removeTab(index)
                browser.deleteLater()
            except RuntimeError:
                continue

        # QWebEngineProfile must outlive every page that uses it. Process the
        # view/page deletions now, while both profiles are still children of
        # this window, instead of relying on QObject child-destruction order.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def closeEvent(self, event: Any) -> None:
        first_shutdown_request = not self.shutting_down
        self.shutting_down = True
        dock = vars(self).get("_cortex_dock")
        if dock is not None:
            dock.shutdown()
        if (navigator := vars(self).get("_page_map")) is not None:
            navigator.session.clear()
        self.hibernation_timer.stop()
        self.session_autosave_timer.stop()
        workers = (
            list(self.network_workers)
            + list(self.ai_workers)
            + list(self.filter_workers)
            + list(self.speech_workers)
            + list(self.snapshot_workers)
            + list(self.archive_workers)
        )
        running = [worker for worker in workers if worker.isRunning()]
        if dock is not None and dock.queue.active and dock.queue.active.isRunning():
            running.append(dock.queue.active)
        if running:
            event.ignore()
            if first_shutdown_request:
                self.setEnabled(False)
                self.set_status("Finishing background work before closing safely...")
                for worker in running:
                    worker.requestInterruption()
                    worker.blockSignals(True)
            QTimer.singleShot(250, self.close)
            return
        self.save_settings()
        self._quiesce_webengine()
        self.history_db.close()
        self.library_index.close()
        self.saved_pages.close()
        for path in list(self.ephemeral_paths):
            self.cleanup_ephemeral_path(path)
        super().closeEvent(event)


def _finish_portable(app: QApplication, window: OctoBrowse | None) -> None:
    """Release this one-file launcher's Qt runtime before its extracted DLLs are removed."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    # The installed folder has a permanent _internal directory. Only a
    # portable bootstrap cleans up a newly unpacked _MEI... directory on exit.
    if not Path(getattr(sys, "_MEIPASS", "")).name.startswith("_MEI") or QCoreApplication.instance() is not app:
        return
    from PyQt6 import sip

    if window is not None and not sip.isdeleted(window):
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    # Do this after the last interactive cleanup warning. Waiting until
    # Python teardown can leave a WebEngine helper using the runtime files.
    sip.delete(app)


def main() -> int:
    if "--version" in sys.argv:
        print(f"OctoBrowse {OCTO_BROWSER_VERSION}")
        return 0
    workflow_test = "--workflow-smoke" in sys.argv
    demo = not workflow_test and ("--research-demo" in sys.argv or "--demo-smoke" in sys.argv)
    cortex_demo = not workflow_test and not demo and ("--cortex-demo" in sys.argv or "--cortex-smoke" in sys.argv)
    trails_demo = not (workflow_test or demo or cortex_demo) and ("--trails-demo" in sys.argv or "--trails-smoke" in sys.argv)
    session = not (workflow_test or demo or cortex_demo or trails_demo) and (
        "--temporary" in sys.argv or "--temporary-smoke" in sys.argv
    )
    timeline_demo = not (workflow_test or demo or cortex_demo or trails_demo or session) and (
        "--timeline-demo" in sys.argv or "--timeline-smoke" in sys.argv
    )
    numbers_demo = not (workflow_test or demo or cortex_demo or trails_demo or session or timeline_demo) and (
        "--numbers-demo" in sys.argv or "--numbers-smoke" in sys.argv
    )
    maps_demo = not (workflow_test or demo or cortex_demo or trails_demo or session or timeline_demo or numbers_demo) and (
        "--map-demo" in sys.argv or "--map-smoke" in sys.argv
    )
    tables_demo = not any((workflow_test, demo, cortex_demo, trails_demo, session, timeline_demo, numbers_demo, maps_demo)) and (
        "--table-demo" in sys.argv or "--table-smoke" in sys.argv
    )
    smoke_flags = ("--smoke-test", "--workflow-smoke", "--demo-smoke", "--cortex-smoke", "--trails-smoke",
                   "--temporary-smoke", "--timeline-smoke", "--numbers-smoke", "--map-smoke", "--table-smoke")
    smoke_test = any(flag in sys.argv for flag in smoke_flags)
    example = demo or cortex_demo or trails_demo or timeline_demo or numbers_demo or maps_demo or tables_demo
    temporary = smoke_test or session or example
    if temporary:
        QStandardPaths.setTestModeEnabled(True)
    controls = (*smoke_flags, "--research-demo", "--cortex-demo", "--trails-demo", "--temporary", "--timeline-demo",
                "--numbers-demo", "--map-demo", "--table-demo")
    app_args = [argument for argument in sys.argv if argument not in controls]
    app = QApplication(app_args)
    app.setApplicationName(OCTO_BROWSER_NAME)
    app.setApplicationDisplayName(OCTO_BROWSER_NAME)
    app.setApplicationVersion(OCTO_BROWSER_VERSION)
    app.setOrganizationName("OctoBrowse")
    icon_path = resource_path("assets/octobrowse.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    profile = None
    if temporary:
        from octobrowse.temporary import TemporaryProfile

        profile = TemporaryProfile(interactive=session)
    browser: OctoBrowse | None = None
    status = 1
    try:
        store = IsolatedSettingsStore(profile.directory) if profile is not None else None
        browser = OctoBrowse(settings_store=store)
        probe = None
        if smoke_test:
            browser.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            browser.move(-4000, -4000)
        if example:
            if tables_demo:
                from octobrowse_ui.table_demo import DemoProbe, start
            elif maps_demo:
                from octobrowse_ui.map_demo import DemoProbe, start
            elif numbers_demo:
                from octobrowse_ui.number_demo import DemoProbe, start
            elif timeline_demo:
                from octobrowse_ui.timeline_demo import DemoProbe, start
            elif trails_demo:
                from octobrowse_ui.trail_demo import DemoProbe, start
            elif cortex_demo:
                from octobrowse_ui.cortex.demo import DemoProbe, start
            else:
                from octobrowse_ui.demo import DemoProbe, start

            screen = browser.screen().availableGeometry()
            browser.resize(min(1320, screen.width() - 40), min(866, screen.height() - 70))
            if not smoke_test:
                browser.move(screen.center() - browser.rect().center())
            start(browser)
        elif session:
            from octobrowse_ui.temporary import TemporarySession

            TemporarySession(browser)
        browser.show()
        if smoke_test:
            # Exercise both profile constructors without opening the user's
            # settings, credential vault, or optional cloud API integrations.
            browser.profile_for_tab(True)
            if workflow_test:
                from octobrowse_ui.verification import WorkflowProbe

                probe = WorkflowProbe(browser)
            elif example:
                probe = DemoProbe(browser)
            elif session:
                from octobrowse_ui.temporary import TemporaryProbe

                probe = TemporaryProbe(browser)
            else:
                QTimer.singleShot(3_000, browser.close)
        status = app.exec()
        if probe is not None and not probe.passed:
            status = 1
    finally:
        if profile is not None:
            try:
                if browser is not None:
                    # Destroy pages and profiles before removing temporary storage.
                    browser.deleteLater()
                    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            finally:
                if not profile.cleanup():
                    status = 1
                    if not smoke_test:
                        from octobrowse_ui.temporary import cleanup_warning

                        cleanup_warning(profile.directory)
    _finish_portable(app, browser if profile is None else None)
    return status


if __name__ == "__main__":
    sys.exit(main())
