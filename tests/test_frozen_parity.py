"""Release checks which run before PyInstaller is available."""

from __future__ import annotations

import runpy
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIFY = runpy.run_path(str(ROOT / "packaging" / "verify_frozen.py"))


class FrozenParityTests(unittest.TestCase):
    def test_research_demo_is_bundled_and_backup_files_are_rejected(self) -> None:
        sources, assets = VERIFY["project_inputs"]()
        for name in ("examples.field_reports", "octobrowse.research_archive", "octobrowse_ui.commands",
                     "octobrowse_ui.demo", "octobrowse_ui.research_backup"):
            self.assertIn(name, sources)
        self.assertIn("examples/estuary.html", assets)
        for name in ("tmp/octobrowse_settings.json", "Research.OCTOPAGESX", r"x\backup.octoresearch",
                     "assets/private.octopages", "x/.octoresearch-123", "x/.octopages-abc"):
            self.assertTrue(VERIFY["profile_file"](name))
        self.assertFalse(any(VERIFY["profile_file"](name) for name in assets))

    def test_bytecode_comparison_accepts_relocated_code_and_rejects_stale_nested_functions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.py"
            code = 'def read():\n    return "before"\n'
            frozen = compile(code, "sample.py", "exec", dont_inherit=True)
            path.write_text(code, encoding="utf-8")
            self.assertTrue(VERIFY["check_source"](path, frozen))
            path.write_text(code.replace("before", "after"), encoding="utf-8")
            self.assertFalse(VERIFY["check_source"](path, frozen))
            self.assertFalse(VERIFY["check_source"](path, b"invalid"))

    def test_includes_desktop_sources_and_bundled_assets_without_build_output(self) -> None:
        sources, assets = VERIFY["project_inputs"]()
        self.assertEqual(sources["main"], ROOT / "main.py")
        for module in ("octobrowse", "octobrowse_ui", "octobrowse.saved_pages", "octobrowse_ui.reader_export"):
            self.assertIn(module, sources)
        for resource in ("assets/octobrowse.png", "assets/tab-close.svg", "examples/mv3_hello/popup.html"):
            self.assertIn(resource, assets)
        self.assertTrue(all(path.is_file() for path in [*sources.values(), *assets.values()]))
        self.assertFalse(any("build" in path.relative_to(ROOT).parts for path in assets.values()))
        self.assertTrue({"history.sqlite", "library.sqlite", "saved-pages.sqlite"} <= VERIFY["PROFILE_FILES"])
