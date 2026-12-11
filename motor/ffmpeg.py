from __future__ import annotations
import shutil, subprocess
from pathlib import Path

def require_binary(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"{name} não encontrado no PATH. Instale-o antes de renderizar.")
    return path

def run(command: list[str], capture_output: bool = False) -> subprocess.CompletedProcess:
    proc = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode:
        tail = proc.stderr[-5000:]
        raise RuntimeError(f"Comando falhou ({proc.returncode}): {' '.join(command)}\n{tail}")
    return proc

def probe(path: Path) -> dict:
    ffprobe = require_binary("ffprobe")
    import json
    cmd = [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode:
        raise RuntimeError(f"FFprobe falhou: {proc.stderr[-2000:]}")
    return json.loads(proc.stdout)
