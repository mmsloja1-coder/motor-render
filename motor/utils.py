"""Utilitários de processos externos e caminhos."""
from __future__ import annotations
import shutil
import subprocess
from pathlib import Path

class MotorError(RuntimeError):
    pass

def exigir_binario(nome: str) -> str:
    caminho = shutil.which(nome)
    if not caminho:
        raise MotorError(f"{nome} não encontrado. Instale FFmpeg e adicione ao PATH.")
    return caminho

def executar(args: list[str]) -> str:
    proc = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode:
        detalhe = proc.stderr[-3500:] if proc.stderr else "sem detalhes"
        raise MotorError(f"Falha ao executar {' '.join(args[:3])}:\n{detalhe}")
    return proc.stdout

def resolver(base: Path, valor: str | None) -> Path | None:
    if not valor:
        return None
    p = Path(valor).expanduser()
    return p.resolve() if p.is_absolute() else (base / p).resolve()
