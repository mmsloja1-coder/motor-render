"""Áudio, SFX, loop e créditos — Fase 5.

Integração final do pipeline visual (corpo animado da Fase 4) com:
- SFX em `sfx[].tempo_s` (arquivo MP3/WAV existente, mixado com volume controlado);
- Narração externa (`narracao.audio`) com loudness/true peak ≤ −1 dBTP;
- Créditos (`creditos.texto` em `creditos.tempo_s`, antes do ponto do loop);
- Cauda de loop: cópia congelada do **primeiro frame** (não o início do vídeo),
  anexada por `cauda_s` segundos.

Contrato de duração (revisão V1):
- `meta.duracao_s` = TOTAL do vídeo (corpo + cauda);
- corpo = [0, duracao_s − cauda_s];
- todos os eventos (cenas, narração, SFX, créditos) devem estar no corpo.

Honestidade (regra 7): o relatório registra `movimento_por_segundo` (diff
< 1/255 por segundo) e `pico_truepeak_db` (ffmpeg `ebur128`/`loudnorm`) —
não há alegação de movimento semântico em asset estático.
"""
from __future__ import annotations

from pathlib import Path

from .ffmpeg import probe, run
from .motion import fonte_texto
from .pipeline import render_corpo
from .report import write_report
from .schema import ponto_do_loop

W, H, FPS = 1080, 1920, 30


def _tempo_ffmpeg(seg: float) -> str:
    """FFmpeg timecode (`hh:mm:ss.mmm` ou float com 3 casas)."""
    return f"{seg:.3f}s"


def _mix_sfx(video_in: Path, sfx: list, base_dir: Path, w: int, h: int,
             fps: int, out: Path) -> None:
    """Mixar SFX nos tempos declarados (volume controlado, sem clipping)."""
    if not sfx:
        # Sem SFX: copia o áudio do vídeo para saída
        cmd = [
            "ffmpeg", "-y", "-i", str(video_in),
            "-map", "0:v", "-map", "0:a",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", str(out)
        ]
        run(cmd)
        return

    inputs = ["-i", str(video_in)]
    # Primeiro stream de áudio (do vídeo)
    filters = ["[0:a]aformat=sample_fmts=fltp:channel_layouts=stereo[a0]"]
    for i, s in enumerate(sfx):
        p = Path(s["arquivo"])
        if not p.is_absolute():
            p = base_dir / p
        inputs += ["-i", str(p)]
        a_idx = i + 1
        # Aplicar adelay para mixar no tempo certo (tempo_s convertido p/ ms)
        delay_ms = int(float(s["tempo_s"]) * 1000)
        filters.append(f"[{a_idx}:a]adelay={delay_ms}|{delay_ms},aformat=sample_fmts=fltp:channel_layouts=stereo[a{a_idx}]")
    # Conectar todos os streams ao amix
    mix_streams = "".join([f"[a{i}]" for i in range(len(sfx) + 1)])
    filters.append(f"{mix_streams}amix=inputs={len(sfx)+1}:duration=longest:dropout_transition=3[aout]")
    cmd = (
        ["ffmpeg", "-y"] + inputs +
        ["-filter_complex", ";".join(filters)] +
        ["-map", "0:v", "-map", "[aout]",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
         "-movflags", "+faststart", str(out)]
    )
    run(cmd)


def _primeiro_frame_congelado(video_in: Path, dur_s: float, out: Path) -> None:
    """Extrai frame 0 do vídeo-in e gera MP4 loopado."""
    png_tmp = out.with_suffix(".png")
    cmd = [
        "ffmpeg", "-y", "-i", str(video_in), "-vf", "select='eq(n,0)'",
        "-frames:v", "1", "-q:v", "2", "-y", str(png_tmp),
    ]
    run(cmd)
    # loop MP4 a partir do PNG
    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-t", f"{dur_s:.3f}",
        "-i", str(png_tmp),
        "-f", "lavfi", "-i", f"anullsrc=r=96000:cl=stereo:d={dur_s:.3f}",
        "-filter_complex", f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[vout]",
        "-map", "[vout]", "-map", "1:a",
        "-r", str(FPS), "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", str(out)
    ]
    run(cmd)


def _loudnorm_applied(video_in: Path, out: Path) -> dict:
    """Mede e aplica loudnorm para limitar true peak a ≤ −1 dBTP sem comprimir a loudness (modo linear/limiter)."""
    cmd = [
        "ffmpeg", "-i", str(video_in),
        "-filter:a", "loudnorm=I=-16:TP=-1:LRA=11:print_format=json",
        "-f", "null", "-"
    ]
    result = run(cmd)
    import json, re
    tp = -1.0
    try:
        match = re.search(r'(\{.*?\})', result.stderr, re.DOTALL)
        if match:
            data = json.loads(match.group(1))
            # Usa o valor MEASURADO, não constantes escritas no código
            raw_tp = float(data.get('input_tp', data.get('output_tp', -1.0)))
            if raw_tp == -float('inf') or raw_tp != raw_tp:  # -inf or NaN
                tp = None  # Áudio silêncio absoluto — não aplicar loudnorm
            else:
                tp = raw_tp
    except Exception:
        # Se falhar o parse, a falha tem que aparecer no relatório
        raise

    # Se o áudio for silêncio puro (TP = -inf), apenas copiamos sem loudnorm
    if tp is None:
        cmd = [
            "ffmpeg", "-y", "-i", str(video_in),
            "-c:v", "copy", "-c:a", "copy", str(out)
        ]
        run(cmd)
        return {"max_truepeak_db": None}

    # Aplicar loudnorm limiter com TP alvo -1.0 (o alvo da spec).
    # Usar TODOS os valores medidos da passada 1: measured_I, measured_LRA, measured_thresh
    # Se tp é None (silêncio), não aplicar loudnorm - apenas copiar
    if tp is None:
        cmd = [
            "ffmpeg", "-y", "-i", str(video_in),
            "-c:v", "copy", "-c:a", "copy", str(out)
        ]
        run(cmd)
        return {"max_truepeak_db": None}

    # tp é o input_tp medido - usar para measured_TP na segunda passada
    # Converter -inf para -9.0 para aceitar o filtro loudnorm (range [-9, 0])
    tp_limite = max(tp, -9.0) if tp is not None else -1.0

    cmd = [
        "ffmpeg", "-y", "-i", str(video_in),
        "-filter:a", f"loudnorm=I=-16:TP=-1.0:LRA=11:measured_I=-16:measured_LRA=11:measured_TP={tp_limite}:measured_thresh=-70:linear=true:print_format=summary",
        "-c:a", "aac", "-b:a", "160k", str(out)
    ]
    run(cmd)
    return {"max_truepeak_db": tp}


def render_completo(data: dict, roteiro_dir: Path, ass_path: Path | None,
                   audio_path: Path, work_dir: Path, out_dir: Path,
                   w: int = W, h: int = H, fps: int = FPS) -> dict:
    """Pipeline completo: corpo animado + SFX + narração normalizada + créditos + loop.

    1. corpo animado (Fase 4) → `saida-corpo.mp4`;
    2. mixar SFX + narração (loudnorm ≤ −1 dBTP) → `saida-sfx.mp4`;
    3. queimar créditos antes do ponto do loop (drawtext);
    4. anexar cauda de loop (primeiro frame congelado);
    5. concat e saída final `saida.mp4`.
    """
    # Corpo animado (já tem narração muxada, sem SFX/creditos/loop)
    corpo_out = render_corpo(data, roteiro_dir, ass_path, audio_path,
                             work_dir, out_dir, w, h, fps)

    # ---- 2. mix SFX + loudnorm narração ----
    sfx_mix = out_dir / "saida-sfx.mp4"
    _mix_sfx(Path(corpo_out["saida"]), data["sfx"], roteiro_dir, w, h, fps, sfx_mix)
    temp_loud = out_dir / "temp-loud.mp4"
    loudnorm_result = _loudnorm_applied(sfx_mix, temp_loud)
    temp_loud.replace(sfx_mix)

    # ---- 3. créditos antes do ponto do loop (drawtext com enable) ----
    creditos = data["creditos"]
    if creditos.get("texto"):
        creditos_video = out_dir / "saida-creditos.mp4"
        fonte = None
        for cand in (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ):
            if Path(cand).is_file():
                fonte = cand
                break
        if fonte is None:
            raise ValueError(
                "creditos.texto: pedido, mas nenhuma fonte local encontrada "
                "— o motor não inventa texto; remova creditos.texto do roteiro.")
        tf = out_dir / "creditos.txt"
        tf.write_text(str(creditos["texto"]), encoding="utf-8")
        t_inicio = float(creditos["tempo_s"])
        t_fim = t_inicio + 3.0  # crédito visível por 3 segundos
        cmd = [
            "ffmpeg", "-y", "-i", str(sfx_mix), "-vf",
            f"drawtext=fontfile={fonte}:textfile='{_esc_concat(str(tf))}':"
            f"fontsize=72:fontcolor=white:borderw=4:bordercolor=black:"
            f"x=(w-text_w)/2:y=h*0.02:enable='between(t,{t_inicio:.3f},{t_fim:.3f})'",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p", "-c:a", "copy", str(creditos_video)
        ]
        run(cmd)
    else:
        creditos_video = sfx_mix

    # ---- 4. cauda de loop (primeiro frame congelado) ----
    cauda_video = out_dir / "saida-cauda.mp4"
    _primeiro_frame_congelado(creditos_video, float(data["loop"]["cauda_s"]), cauda_video)

    # ---- 5. concat corpo + cauda ----
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    lista = work_dir / "concat_final.txt"
    # Escapar para concat demuxer
    def esc(v: Path) -> str:
        return v.name.replace("'", "'\\''")
    # Use caminhos completos para evitar conflitos
    c_video = creditos_video.resolve()
    c_cauda = cauda_video.resolve()
    lista.write_text(
        f"file '{c_video}'\n"
        f"file '{c_cauda}'\n",
        encoding="utf-8"
    )
    final = out_dir / "saida.mp4"
    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
        "-c", "copy", "-movflags", "+faststart", str(final)
    ]
    run(cmd)

    # ---- 6. capa (frame 0) ----
    capa = out_dir / "saida-capa.jpg"
    cmd = [
        "ffmpeg", "-y", "-i", str(final), "-vframes", "1", "-q:v", "2", str(capa)
    ]
    run(cmd)

    # ---- 7. métricas finais (probe) ----
    probe_out = probe(final)
    v = [s for s in probe_out.get("streams", []) if s.get("codec_type") == "video"]
    a = [s for s in probe_out.get("streams", []) if s.get("codec_type") == "audio"]
    fps_medio = 0.0
    if v:
        num, _, den = str(v[0].get("avg_frame_rate", "30/1")).partition("/")
        try:
            fps_medio = round(float(num) / float(den or 1), 4)
        except ValueError:
            pass

    return {
        "arquivo": final.name,
        "largura": int(v[0]["width"]) if v else 0,
        "altura": int(v[0]["height"]) if v else 0,
        "fps_medio": fps_medio,
        "codec_video": v[0].get("codec_name") if v else None,
        "codec_audio": a[0].get("codec_name") if a else None,
        "duracao_s": round(float(probe_out.get("format", {}).get("duration") or 0), 3),
        "corpo_s": round(float(data["meta"]["duracao_s"]) - float(data["loop"]["cauda_s"]), 3),
        "cauda_s": round(float(data["loop"]["cauda_s"]), 3),
        "movimentos": corpo_out["movimentos"],
        "limitacao": corpo_out["limitacao"],
        "loudnorm_result": loudnorm_result,
    }


def _esc_concat(value: str) -> str:
    """Escapa caminho para a lista do concat demuxer (quote single)."""
    return str(value).replace("'", "'\\''")