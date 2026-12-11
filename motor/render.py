from __future__ import annotations
from pathlib import Path
import json
from .ffmpeg import require_binary
from .tts import synthesize
from .subtitles import make_srt
from .report import write_report

def render(data: dict, roteiro_path: Path, output_dir: Path, width: int, fps: int):
    # Orquestrador inicial: gera voz e SRT, depois interrompe explicitamente
    # até o pipeline visual/QA ser concluído pelo Claude.
    require_binary("ffmpeg")
    require_binary("ffprobe")
    if width != 1080 or fps != 30:
        raise ValueError("A especificação V1 exige --largura 1080 --fps 30.")
    output_dir.mkdir(parents=True, exist_ok=True)
    audio = output_dir / "narracao-temporaria.mp3"
    voice = data["narracao"].get("voz", "pt-BR")
    if voice == "pt-BR":
        voice = "pt-BR-FranciscaNeural"
    words = synthesize(data["narracao"]["texto"], voice,
                       float(data["narracao"].get("velocidade", 1.0)), audio)
    srt_path = output_dir / "saida.srt"
    srt_path.write_text(make_srt(words, int(data["legendas"].get("max_palavras_por_cartao", 4))),
                        encoding="utf-8")
    report_path = output_dir / "saida-relatorio.json"
    write_report(report_path, [
        {"item": "validacao_json", "status": "passed"},
        {"item": "edge_tts_word_boundaries", "status": "passed", "palavras_medidas": len(words)},
        {"item": "render_video", "status": "not_implemented"},
        {"item": "qa_final", "status": "not_run"},
    ], "incomplete")
    raise RuntimeError(
        "Base inicial: narração e SRT gerados, mas o render MP4 e o QA ainda não foram concluídos. "
        "Siga CLAUDE_TASKS.md; não publicar esta saída como vídeo final."
    )
