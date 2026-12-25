"""Sandbox entrypoint: hand the bind receipt to the grader.

The live bot is strategy.py and runs on the entrant's own machine; this
offline entrypoint only copies PREDICTED.json into the output folder so
make.fun can verify the bind and read the signed window snapshot.
"""
import os
import shutil
from pathlib import Path


def main() -> int:
    src = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot")) / "PREDICTED.json"
    dst_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst_dir / "PREDICTED.json")
    print("bind receipt copied; live trading happens in strategy.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
