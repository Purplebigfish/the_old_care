#!/usr/bin/env python3
"""Write project-root `ssh_command` (two lines) from launch_openbayes_config.py for rebuild_openbayes.sh."""
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

import launch_openbayes_config as config


def main() -> None:
    line1 = "ssh -p{0} {1}@{2}".format(config.SERVER_PORT, config.SERVER_USER, config.SERVER_HOST)
    password = os.getenv("OPENBAYES_SERVER_PASSWORD")
    if password is None:
        password = str(config.SERVER_PASSWORD or "")
    line2 = password
    out_path = PROJECT_ROOT / "ssh_command"
    out_path.write_text(line1 + "\n" + line2 + "\n", encoding="utf-8")
    print("Wrote {0}".format(out_path))


if __name__ == "__main__":
    main()
