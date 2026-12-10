"""Write the dashboard view models of one run to JSON (spec 08), for review without the server.

Usage: python -m demo.snapshot DATA_DIR [--research research] [--out runs/dashboard/<dir>.json]
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from demo.server import build_app
from demo.views import jsonable


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="demo.snapshot")
    p.add_argument("data_dir", type=Path)
    p.add_argument("--research", type=Path, default=Path("research"))
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)
    started = time.perf_counter()
    app = build_app(args.data_dir, args.research if args.research.is_dir() else None, Path("/dev/null"))
    out = args.out or Path("runs/dashboard") / f"{args.data_dir.resolve().name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(jsonable({"run": app.tables.run_info, "views": app.views}), ensure_ascii=False, indent=1)
        + "\n",
        encoding="utf-8",
    )
    print(f"snapshot -> {out} in {time.perf_counter() - started:.1f} s (views {app.built_s} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
