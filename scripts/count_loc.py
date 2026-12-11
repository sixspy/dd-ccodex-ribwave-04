"""Count business lines of Python, JavaScript, HTML, and CSS.

Vendor bundles, tests, caches, and this counter itself are left out.
The process exits with status 1 when the count is under 3000.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {
    ".venv",
    "node_modules",
    "__pycache__",
    ".git",
    ".pytest_cache",
    "vendor",
    "tests",
    "data",
}
SUFFIXES = {".py", ".js", ".html", ".css"}


def counted(path: Path) -> bool:
    if not path.is_file():
        return False
    if any(part in SKIP_PARTS for part in path.parts):
        return False
    if path.suffix.lower() not in SUFFIXES:
        return False
    if "vue.global" in path.name:
        return False
    if path.name == "count_loc.py":
        return False
    return True


def main() -> int:
    total = 0
    for path in ROOT.rglob("*"):
        if counted(path):
            total += len(path.read_text(encoding="utf-8", errors="ignore").splitlines())
    print(total)
    if total < 3000:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
