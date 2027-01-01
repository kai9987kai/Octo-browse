"""Settings staging and Windows rename failures. Use only disposable stores."""
from __future__ import annotations

import errno
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, call, patch

import main


def denied(code: int) -> PermissionError:
    failure = PermissionError(errno.EACCES, "Busy settings file")
    failure.winerror = code
    return failure


class SettingsWriteTests(unittest.TestCase):
    def setUp(self) -> None:
        profile = tempfile.TemporaryDirectory()
        self.addCleanup(profile.cleanup)
        self.folder = Path(profile.name)
        self.path = self.folder / "settings.json"
        self.original = b'{"bookmarks": ["old"]}'
        self.path.write_bytes(self.original)
        self.store = main.SettingsStore.__new__(main.SettingsStore)
        self.store.path, self.store.directory = self.path, self.folder
        self.store.legacy_path = self.folder / "old.json"
        self.store.credentials = Mock()
        self.store.credentials.set.return_value = True

    def save(self) -> None:
        settings = main.BrowserSettings()
        settings.openai_api_key = "synthetic-test-credential"
        self.store.save(settings, ["Malmö"], [], [], [], [], {}, {}, [], {}, [])

    def unchanged(self) -> None:
        self.assertEqual(list(self.folder.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_existing_tmp_and_successful_serialization(self) -> None:
        other = self.path.with_suffix(".tmp")
        other.write_bytes(b"unrelated")
        with patch.object(main.time, "sleep") as wait:
            self.save()
        wait.assert_not_called()
        self.assertEqual(other.read_bytes(), b"unrelated")
        self.assertEqual(set(self.folder.iterdir()), {other, self.path})
        data = self.path.read_text("utf-8")
        self.assertEqual(json.loads(data)["bookmarks"], ["Malmö"])
        self.assertEqual(data, json.dumps(json.loads(data), indent=2, sort_keys=True))
        self.assertNotIn("synthetic-test-credential", data)

    def test_known_windows_denials_retry_only_the_complete_file(self) -> None:
        replace = Path.replace
        observed: list[tuple[Path, bytes]] = []

        def publish(source: Path, destination: Path) -> Path:
            self.assertEqual(destination, self.path)
            self.assertEqual(source.parent, self.folder)
            self.assertEqual(destination.read_bytes(), self.original)
            observed.append((source, source.read_bytes()))
            if len(observed) < 4:
                raise denied((5, 32, 33)[len(observed) - 1])
            return replace(source, destination)

        with patch.object(main.time, "sleep") as wait, patch.object(Path, "replace", publish):
            self.save()
        self.assertEqual(wait.call_args_list, [call(0.01), call(0.025), call(0.05)])
        self.assertEqual(len(observed), 4)
        self.assertEqual(len(set(observed)), 1)
        self.assertEqual(self.path.read_bytes(), observed[0][1])
        self.assertNotIn(b"synthetic-test-credential", observed[0][1])
        self.assertEqual(self.store.credentials.set.call_count, 3)
        self.assertEqual(list(self.folder.iterdir()), [self.path])

    def test_reader_released_after_first_real_rename(self) -> None:
        # A normal Python reader blocks replacement on Windows. On POSIX
        # the first rename can succeed while the original inode is open.
        replace = Path.replace
        attempts: list[int] = []
        with self.path.open("rb") as reader:
            def publish(source: Path, destination: Path) -> Path:
                try:
                    result = replace(source, destination)
                except PermissionError as error:
                    attempts.append(getattr(error, "winerror", -1))
                    self.assertEqual(self.path.read_bytes(), self.original)
                    raise
                else:
                    attempts.append(0)
                    return result
                finally:
                    reader.close()

            with patch.object(Path, "replace", publish):
                self.save()
        self.assertEqual(attempts[-1], 0)
        self.assertTrue(all(code in (5, 32, 33) for code in attempts[:-1]))
        self.assertLessEqual(len(attempts), 4)
        self.assertEqual(json.loads(self.path.read_bytes())["bookmarks"], ["Malmö"])
        self.assertEqual(list(self.folder.iterdir()), [self.path])

    def test_lasting_lock_reports_failure_and_cleans_up(self) -> None:
        failure = denied(5)
        with patch.object(main.time, "sleep") as wait, patch.object(Path, "replace", side_effect=failure) as publish:
            with self.assertRaises(PermissionError) as caught:
                self.save()
        self.assertIs(caught.exception, failure)
        self.assertEqual((publish.call_count, wait.call_count), (4, 3))
        self.unchanged()

    def test_other_denials_and_full_disk_do_not_retry(self) -> None:
        for error in (PermissionError("Denied"), denied(1314), OSError(errno.ENOSPC, "Full")):
            with self.subTest(error=error), patch.object(main.time, "sleep") as wait:
                with patch.object(Path, "replace", side_effect=error) as publish:
                    with self.assertRaises(OSError) as caught:
                        self.save()
                self.assertIs(caught.exception, error)
                publish.assert_called_once()
                wait.assert_not_called()
                self.unchanged()

    def test_partial_write_is_discarded(self) -> None:
        create = tempfile.NamedTemporaryFile

        def fail_write(*args, **kwargs):
            handle = create(*args, **kwargs)
            handle.write("short")
            handle.write = Mock(side_effect=OSError(errno.ENOSPC, "Full"))
            return handle

        with patch.object(tempfile, "NamedTemporaryFile", fail_write), patch.object(Path, "replace") as publish:
            with self.assertRaises(OSError) as caught:
                self.save()
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        publish.assert_not_called()
        self.unchanged()

    def test_serialization_error_does_not_stage_a_file(self) -> None:
        with patch.object(tempfile, "NamedTemporaryFile") as create:
            with self.assertRaises(TypeError):
                self.store.save(main.BrowserSettings(), [object()], [], [], [], [], {}, {}, [], {}, [])
        create.assert_not_called()
        self.unchanged()

    def test_two_overlapping_saves_do_not_share_a_stage(self) -> None:
        create = tempfile.NamedTemporaryFile
        names: list[Path] = []
        ready = threading.Barrier(2, timeout=10)

        def together(*args, **kwargs):
            handle = create(*args, **kwargs)
            names.append(Path(handle.name))
            ready.wait()
            return handle

        values = [json.dumps({"field": c * 32768}) for c in ("a", "b")]
        with patch.object(tempfile, "NamedTemporaryFile", together), ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(main._write_settings_json, self.path, value) for value in values]
            for job in jobs:
                job.result(timeout=15)
        self.assertEqual(len(set(names)), 2)
        self.assertIn(self.path.read_text("utf-8"), values)
        self.assertEqual(list(self.folder.iterdir()), [self.path])

    def test_new_profile_after_failed_first_write(self) -> None:
        self.path.unlink()
        with patch.object(Path, "replace", side_effect=denied(1314)):
            with self.assertRaises(PermissionError):
                self.save()
        self.assertFalse(list(self.folder.iterdir()))
        self.save()
        self.assertEqual(json.loads(self.path.read_bytes())["bookmarks"], ["Malmö"])


if __name__ == "__main__":
    unittest.main()
