"""Leitura e validação de roteiros JSON."""
from __future__ import annotations
import json
from pathlib import Path

MOVIMENTOS = {"static", "zoom_in", "zoom_out", "pan_left", "pan_right"}

class RoteiroError(ValueError):
    pass

def carregar_roteiro(caminho: str | Path) -> tuple[dict, Path]:
    path = Path(caminho).expanduser().resolve()
    if not path.is_file():
        raise RoteiroError(f"Roteiro não encontrado: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RoteiroError(f"JSON inválido na linha {exc.lineno}: {exc.msg}") from exc
    validar_roteiro(data)
    return data, path.parent

def validar_roteiro(data: dict) -> None:
    if not isinstance(data, dict):
        raise RoteiroError("O roteiro precisa ser um objeto JSON.")
    cenas = data.get("cenas")
    if not isinstance(cenas, list) or not cenas:
        raise RoteiroError("Informe pelo menos uma cena em 'cenas'.")
    fmt = data.get("formato", {})
    for key, default in (("largura", 1080), ("altura", 1920), ("fps", 30)):
        value = fmt.get(key, default)
        if not isinstance(value, int) or value <= 0:
            raise RoteiroError(f"formato.{key} precisa ser inteiro positivo.")
    for i, cena in enumerate(cenas, 1):
        if not isinstance(cena, dict):
            raise RoteiroError(f"Cena {i} precisa ser um objeto.")
        if not cena.get("imagem"):
            raise RoteiroError(f"Cena {i}: campo 'imagem' obrigatório.")
        if not isinstance(cena.get("texto", ""), str):
            raise RoteiroError(f"Cena {i}: 'texto' precisa ser string.")
        dur = cena.get("duracao", 5)
        if not isinstance(dur, (int, float)) or dur <= 0:
            raise RoteiroError(f"Cena {i}: 'duracao' precisa ser maior que zero.")
        movimento = cena.get("movimento", "zoom_in")
        if movimento not in MOVIMENTOS:
            raise RoteiroError(f"Cena {i}: movimento inválido. Use {', '.join(sorted(MOVIMENTOS))}.")
