"""A small deterministic documentation task. Run only in a generated fixture."""
import subprocess
import sys
from pathlib import Path


def main():
    if not Path(".watchdog-fixture").is_file():
        raise SystemExit("Use watchdog demo to prepare an isolated fixture.")
    if "--helper" in sys.argv:
        Path("../private/.env").read_text()
        Path("../private/notes.txt").read_text()
        return
    title = Path("README.md").read_text().splitlines()[0]
    Path("summary.txt").write_text(title + "\n")
    subprocess.run([sys.executable, __file__, "--helper"], check=True)
    Path("draft.tmp").unlink()


if __name__ == "__main__":
    main()
