"""按文件名发现切口。目录不写死模块清单，避免和另一份登记表并排漂移。"""

from __future__ import annotations

import importlib.util
from pathlib import Path


def discover(folder: Path | None = None) -> list[dict]:
    here = Path(folder) if folder is not None else Path(__file__).resolve().parent
    found: list[dict] = []
    for path in sorted(here.glob("cut_*.py")):
        spec = importlib.util.spec_from_file_location(f"ribwave_cut_{path.stem}", path)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        found.append(
            {
                "id": int(module.CUT_ID),
                "slug": path.stem,
                "title": str(module.TITLE),
                "symptom": str(module.SYMPTOM),
                "wired": bool(module.wired()),
            }
        )
    found.sort(key=lambda item: item["id"])
    return found
