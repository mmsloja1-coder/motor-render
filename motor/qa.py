"""Controle de qualidade técnico do MP4."""
from __future__ import annotations
import json
from pathlib import Path
from .utils import exigir_binario, executar, MotorError

def analisar_video(arquivo: str | Path, largura: int | None = None, altura: int | None = None) -> dict:
    path = Path(arquivo)
    if not path.is_file() or path.stat().st_size == 0:
        raise MotorError(f"Arquivo de vídeo ausente ou vazio: {path}")
    ffprobe = exigir_binario("ffprobe")
    raw = executar([ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    dados = json.loads(raw)
    videos = [s for s in dados.get("streams", []) if s.get("codec_type") == "video"]
    audios = [s for s in dados.get("streams", []) if s.get("codec_type") == "audio"]
    if not videos:
        raise MotorError("QA reprovado: nenhum stream de vídeo encontrado.")
    v = videos[0]
    duracao = float(dados.get("format", {}).get("duration", 0))
    checks = {
        "arquivo_existe": True,
        "video_presente": True,
        "audio_presente": bool(audios),
        "duracao_maior_que_zero": duracao > 0,
        "resolucao_correta": (largura is None or int(v.get("width", 0)) == largura) and (altura is None or int(v.get("height", 0)) == altura),
    }
    return {"arquivo": str(path.resolve()), "bytes": path.stat().st_size, "duracao": round(duracao, 3),
            "largura": v.get("width"), "altura": v.get("height"), "fps": v.get("r_frame_rate"),
            "codec_video": v.get("codec_name"), "codec_audio": audios[0].get("codec_name") if audios else None,
            "checks": checks, "aprovado": all(checks.values())}
