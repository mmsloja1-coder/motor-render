from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime, timezone

def write_report(path: Path, checks: list[dict], status: str):
    payload = {
        "status": status,
        "gerado_em_utc": datetime.now(timezone.utc).isoformat(),
        "verificacoes": checks,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
