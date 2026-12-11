"""Orquestração do pipeline — Fase 4 (render + movimento).

Contrato (specs/ESPECIFICACAO.md, regra 6 e 10):

- O motor NÃO sintetiza voz. `narracao.audio` é a gravação do autor e
  `narracao.palavras` traz os tempos medidos desse áudio. (Edge-TTS saiu do
  caminho de render — decisão de 2026-12-11.)
- Esta fase: (1) verifica a existência do áudio e o alinhamento dos tempos
  com a duração **medida** (offset ≤ 100 ms; diagnóstico claro em falha,
  nunca timestamp inventado); (2) produz `saida.srt` (auxiliar) e
  `saida.ass` (palavra ativa colorida, para queimar na Fase 4);
  (3) escreve `saida-relatorio.json` com valores medidos.

Fase 4: pipeline visual completo do corpo animado [0, duracao_s − cauda_s]:
- cenas (movimento por átomo: zoompan + geq + drawtext);
- concat sem frame preto;
- queima do ASS (libass);
- mixagem da narração externa (AAC) com duração exata do corpo.
- relatório enriquecido com `medir` (probe) + `movimentos` por cena.

Honestidade: o relatório registra `animacao_semantica: false` por cena.
São Fases 5–6: cauda de loop, SFX, créditos, QA final (movimento por
segundo, pico de áudio, checagem de crédito antes do loop, etc.).
"""
from __future__ import annotations

from pathlib import Path

from .ffmpeg import probe, require_binary
from .report import write_report
from .schema import ponto_do_loop
from .subtitles import agrupar_cartoes, gerar_ass, gerar_srt
from .pipeline import render_corpo

# Regra 6 (retenção): offset entre tempos e áudio medido ≤ 100 ms.
TOL_ALINH_S = 0.1


def duracao_audio(caminho: Path) -> float:
    """Duração do áudio medida por ffprobe (nunca estimada)."""
    data = probe(caminho)
    streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if not streams:
        raise ValueError(f"narracao.audio: sem stream de áudio em {caminho.name}")
    dur = data.get("format", {}).get("duration") or streams[0].get("duration")
    if not dur:
        raise ValueError(f"narracao.audio: ffprobe não reportou duração ({caminho.name})")
    return float(dur)


def verificar_alinhamento(palavras: list[dict], dur_medida: float, corpo: float) -> dict:
    """Falha com diagnóstico claro se os tempos não casam com o áudio real.

    Dois limites (tolerância de 100 ms):
    - toda palavra termina dentro do áudio medido;
    - o áudio termina dentro do corpo animado (antes da cauda congelada).
    """
    falhas: list[str] = []
    ultima_fim = 0.0
    for j, w in enumerate(palavras):
        e = float(w["fim_s"])
        ultima_fim = max(ultima_fim, e)
        if e > dur_medida + TOL_ALINH_S:
            falhas.append(
                f"narracao.palavras[{j}] ('{w['palavra']}') termina em {e:.3f}s, "
                f"mas o áudio medido tem {dur_medida:.3f}s "
                f"(tolerância {TOL_ALINH_S * 1000:.0f} ms)")
    if dur_medida > corpo + TOL_ALINH_S:
        falhas.append(
            f"o áudio medido ({dur_medida:.3f}s) excede o corpo animado "
            f"({corpo:.3f}s) — a narração tem de terminar antes da cauda congelada")
    return {
        "ok": not falhas,
        "falhas": falhas,
        "duracao_medida_s": round(dur_medida, 3),
        "ultima_palavra_fim_s": round(ultima_fim, 3),
    }


def render(data: dict, roteiro_path: Path, output_dir: Path,
           width: int, fps: int) -> None:
    """Fase 4: corpo animado + narração + legendas queimadas.

    Levanta `RuntimeError` quando ainda há itens pendentes (Fases 5–6):
    - cauda de loop (primeiro frame congelado);
    - mixagem de SFX;
    - créditos antes do ponto do loop;
    - QA final (movimento por segundo, pico de áudio < −1 dB, crédito visível,
      nenhum texto inventado, diferenças de frame < 1/255).
    """
    require_binary("ffmpeg")
    require_binary("ffprobe")
    if width != 1080 or fps != 30:
        raise ValueError("A especificação V1 exige --largura 1080 --fps 30.")

    base = roteiro_path.resolve().parent
    corpo = ponto_do_loop(data)

    # ---- narração: áudio externo (o motor não sintetiza voz) ----
    audio_rel = data["narracao"]["audio"]
    audio_path = Path(audio_rel)
    audio_path = audio_path if audio_path.is_absolute() else (base / audio_path)
    if not audio_path.is_file():
        raise ValueError(f"narracao.audio: arquivo não encontrado: {audio_path}")
    palavras = data["narracao"]["palavras"]
    dur_medida = duracao_audio(audio_path)
    alinh = verificar_alinhamento(palavras, dur_medida, corpo)
    if not alinh["ok"]:
        raise ValueError(
            "narracao: alinhamento dos tempos com o áudio medido falhou:\n  "
            + "\n  ".join(alinh["falhas"]))

    # ---- legendas: SRT (auxiliar) + ASS (palavra ativa em cor) ----
    leg = data["legendas"]
    max_cartao = int(leg.get("max_palavras_por_cartao", 4))
    cor_ativa = leg.get("palavra_ativa_cor", "#FFD400")
    output_dir.mkdir(parents=True, exist_ok=True)
    srt = output_dir / "saida.srt"
    ass = output_dir / "saida.ass"
    srt.write_text(gerar_srt(palavras, max_cartao), encoding="utf-8")
    ass.write_text(gerar_ass(palavras, cor_ativa=cor_ativa, max_cartao=max_cartao),
                   encoding="utf-8")
    cartoes = len(agrupar_cartoes(palavras, max_cartao))

    # ---- pipeline visual do corpo ----
    trabalho = output_dir / "trabalho"
    corpo_out = render_corpo(data, base, ass, audio_path,
                             trabalho, output_dir, w=width, h=1920, fps=fps)

    checks = [
        {"item": "validacao_json", "status": "passed"},
        {"item": "narracao_audio", "status": "passed",
         "arquivo": audio_path.name,
         "duracao_medida_s": alinh["duracao_medida_s"],
         "corpo_s": round(corpo, 3),
         "ultima_palavra_fim_s": alinh["ultima_palavra_fim_s"],
         "tolerancia_s": TOL_ALINH_S},
        {"item": "legendas", "status": "passed",
         "cartoes": cartoes, "palavras": len(palavras),
         "saida_srt": srt.name, "saida_ass": ass.name,
         "cor_ativa": cor_ativa},
        {"item": "render_corpo", "status": "passed",
         "saida": corpo_out["saida"],
         "medir": corpo_out["medir"],
         "movimentos": corpo_out["movimentos"],
         "limitacao": corpo_out["limitacao"]},
        {"item": "loop", "status": "not_implemented",
         "diagnostico": "cauda de loop (primeiro frame congelado) — Fase 5"},
        {"item": "sfx", "status": "not_implemented",
         "diagnostico": "mixagem de SFX e créditos — Fase 5"},
        {"item": "creditos", "status": "not_implemented",
         "diagnostico": "créditos visíveis antes do ponto do loop — Fase 5"},
        {"item": "qa_final", "status": "not_run"},
    ]
    write_report(output_dir / "saida-relatorio.json", checks, "incomplete")
    raise RuntimeError(
        "Fase 4 concluída: corpo animado (movimento por cena) + "
        "narração + legendas queimadas. Saída: `saida-corpo.mp4`. "
        "Fases 5–6 pendentes (loop, SFX, créditos, QA final).")
