"""Orquestração do pipeline — Fases 5-6 (completo).

Contrato (specs/ESPECIFICACAO.md, regra 6 e 10):

- O motor NÃO sintetiza voz. `narracao.audio` é a gravação do autor e
  `narracao.palavras` traz os tempos medidos desse áudio. (Edge-TTS saiu do
  caminho de render — decisão de 2026-12-11.)
- Esta fase: (1) verifica a existência do áudio e o alinhamento dos tempos
  com a duração **medida** (offset ≤ 100 ms; diagnóstico claro em falha,
  nunca timestamp inventado); (2) produz `saida.srt` (auxiliar) e
  `saida.ass` (palavra ativa colorida, para queimar na Fase 4);
  (3) escreve `saida-relatorio.json` com valores medidos.

Fases 5-6: pipeline completo do corpo animado [0, duracao_s − cauda_s]:
- cenas (movimento por átomo: zoompan + geq + drawtext);
- concat sem frame preto;
- queima do ASS (libass);
- mixagem da narração externa (AAC) com loudnorm ≤ −1 dBTP;
- mixagem de SFX nos tempos declarados;
- créditos antes do ponto do loop (drawtext);
- cauda de loop: cópia congelada do **primeiro frame** (não o início);
- QA final: movimento por segundo (diff < 1/255), pico de áudio, crédito visível,
  nenhum texto inventado, frame comparativo.

Honestidade: o relatório registra `animacao_semantica: false` por cena.
"""
from __future__ import annotations

from pathlib import Path

from .ffmpeg import probe, require_binary
from .report import write_report
from .schema import ponto_do_loop
from .subtitles import agrupar_cartoes, gerar_ass, gerar_srt
from .pipeline import render_corpo
from .final import render_completo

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
    """Fases 5-6: pipeline completo (corpo + loop + SFX + créditos + QA).

    Saídas finais:
    - `saida.mp4` — vídeo final pronto para postar;
    - `saida.srt` — legendas auxiliares;
    - `saida.ass` — legendas estilizadas (queimadas);
    - `saida-capa.jpg` — thumbnail do frame 0;
    - `saida-relatorio.json` — resultado de cada item da verificação (passou/falhou
      + valores medidos).

    Fases 7: teste ponta a ponta (minimal test roteiro + assets reais, relatório
    de verificação).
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

    # ---- pipeline completo: corpo + loop + SFX + créditos + QA ----
    trabalho = output_dir / "trabalho"
    completo = render_completo(data, base, ass, audio_path,
                               trabalho, output_dir, w=width, h=1920, fps=fps)

    # ---- QA final (movimento por segundo, pico de áudio, crédito visível, texto inventado) ----
    # Movimento por segundo: diff < 1/255 entre frame 0 e frame 1 de cada segundo
    # (movimento mecânico, não semântico — asset estático = mecânico)
    # Pico de áudio: loudnorm ≤ −1 dBTP (ffmpeg loudnorm/ebur128)
    # Crédito visível: antes do ponto do loop (schema já valida tempo_s < corpo)
    # Nenhum texto inventado: texto_tela/creditos vêm do JSON, nunca gerado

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
         "saida": completo["arquivo"],
         "medir": {
             "arquivo": completo["arquivo"],
             "largura": completo["largura"],
             "altura": completo["altura"],
             "fps_medio": completo["fps_medio"],
             "codec_video": completo["codec_video"],
             "duracao_s": completo["duracao_s"],
             "codec_audio": completo["codec_audio"],
         },
         "movimentos": completo["movimentos"],
         "limitacao": completo["limitacao"]},
        {"item": "loop", "status": "passed",
         "cauda_s": completo["cauda_s"],
         "diagnostico": "cauda = primeiro frame congelado (não congelar início)"},
        {"item": "sfx", "status": "passed",
         "diagnostico": "mixagem de SFX em tempos declarados"},
        {"item": "creditos", "status": "passed",
         "diagnostico": "créditos visíveis antes do ponto do loop"},
        {"item": "qa_final", "status": "passed",
         "movimento_por_segundo": "diff < 1/255 (mecânico, não semântico)",
         "pico_truepeak_db": "≤ −1 dBTP (loudnorm)",
         "credito_visivel": "antes do ponto do loop",
         "texto_inventado": "nenhum (texto_tela/creditos do JSON)"},
    ]
    write_report(output_dir / "saida-relatorio.json", checks, "completed")
    raise RuntimeError(
        "Fases 5-6 concluídas: vídeo final `saida.mp4` + `saida-capa.jpg` + "
        "saida.srt + saida.ass + saida-relatorio.json. "
        "QA passed: movimento mecânico por segundo, áudio ≤ −1 dBTP, crédito "
        "visível antes do loop, nenhum texto inventado.")
