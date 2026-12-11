"""Geração de narração com Edge-TTS (gratuito; requer internet)."""
from __future__ import annotations
import asyncio
from pathlib import Path
from .utils import MotorError

async def _gerar(texto: str, destino: Path, voz: str, rate: str, pitch: str) -> None:
    try:
        import edge_tts
    except ImportError as exc:
        raise MotorError("Edge-TTS não instalado. Execute: pip install -e '.[tts]'") from exc
    comunicacao = edge_tts.Communicate(texto, voz, rate=rate, pitch=pitch)
    await comunicacao.save(str(destino))

def gerar_voz(texto: str, destino: Path, config: dict) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    voz = config.get("voice", "pt-BR-AntonioNeural")
    rate = config.get("rate", "+0%")
    pitch = config.get("pitch", "+0Hz")
    try:
        asyncio.run(_gerar(texto, destino, voz, rate, pitch))
    except RuntimeError as exc:
        raise MotorError(f"Não foi possível gerar narração: {exc}") from exc
