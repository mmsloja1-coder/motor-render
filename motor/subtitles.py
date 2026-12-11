"""Geração de SRT e filtros de legenda."""
from __future__ import annotations
from pathlib import Path

def _tempo(segundos: float) -> str:
    ms = max(0, round(segundos * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def gerar_srt(blocos: list[tuple[float, float, str]], destino: Path) -> None:
    linhas = []
    for i, (inicio, fim, texto) in enumerate(blocos, 1):
        if texto.strip():
            linhas.extend([str(i), f"{_tempo(inicio)} --> {_tempo(fim)}", texto.strip(), ""])
    destino.write_text("\n".join(linhas), encoding="utf-8")

def escapar_subtitles(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
