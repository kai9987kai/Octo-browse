"""Entry point for the optional Table Reports desktop companion."""

from __future__ import annotations

import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main(args: list[str]) -> int:
    # Never treat Windows launch arguments as file paths, URLs or instructions.
    if args == ["--reports-smoke"]:
        if not __debug__:
            return 3
        from examples.check_table_reports import check
        try:
            result = check(None)
        except Exception:
            return 1
        return 0 if (result["no_web_engine"] and result["close_during_work"]
                     and all(result[k]["keys"] == 5 and result[k]["source_dialog"]
                             for k in ("history", "rates"))) else 1
    if args:
        return 2
    from examples.table_reports import QApplication, Reports
    app = QApplication([sys.argv[0]])
    window = Reports()
    app.aboutToQuit.connect(window.shutdown)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
