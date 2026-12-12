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
from .pipeline import render_corpo, texto_sem_caixa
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
    # V2: silêncio da cauda no MESMO sample rate/canais do corpo — cauda
    # 96kHz estéreo + corpo mono 44,1kHz no concat -c copy quebrava a
    # duração e o áudio do MP4 final (TP media -inf).
    taxa, canais = 48000, "stereo"
    for stream in probe(video_in).get("streams", []):
        if stream.get("codec_type") == "audio":
            taxa = int(stream.get("sample_rate") or taxa)
            canais = "mono" if int(stream.get("channels") or 2) == 1 else "stereo"
            break
    # loop MP4 a partir do PNG
    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-t", f"{dur_s:.3f}",
        "-i", str(png_tmp),
        "-f", "lavfi", "-i", f"anullsrc=r={taxa}:cl={canais}:d={dur_s:.3f}",
        "-filter_complex", f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[vout]",
        "-map", "[vout]", "-map", "1:a",
        "-r", str(FPS), "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", str(out)
    ]
    run(cmd)


def _medir_loudnorm(video_in: Path) -> dict:
    """Passada 1 do loudnorm: valores medidos do arquivo (JSON do ffmpeg)."""
    import json, re
    cmd = [
        "ffmpeg", "-i", str(video_in),
        "-filter:a", "loudnorm=I=-16:TP=-1:LRA=11:print_format=json",
        "-f", "null", "-"
    ]
    result = run(cmd)
    blocos = re.findall(r'\{[^{}]*"input_i"[^{}]*\}', result.stderr, re.DOTALL)
    if not blocos:
        raise RuntimeError(f"loudnorm: medição sem JSON para {video_in.name}")
    return json.loads(blocos[-1])


def medir_truepeak(video_in: Path) -> float | None:
    """True peak medido DESTE arquivo (input_tp da passada de medição).

    V2: o QA reporta o TP do MP4 final, não o da entrada do loudnorm.
    Retorna None só para silêncio absoluto (input_tp = -inf).
    """
    dados = _medir_loudnorm(video_in)
    tp = float(dados["input_tp"])
    return None if tp == float("-inf") else tp


def _filtro_loudnorm_segunda_passada(medido: dict) -> str:
    """Filtro da passada 2 com os valores REALMENTE medidos na passada 1.

    V2: nada de constantes measured_I=-16/measured_LRA=11/measured_thresh=-70.
    """
    def num(chave: str, minimo: float, maximo: float) -> float:
        valor = float(medido[chave])
        return max(minimo, min(maximo, valor))
    return (
        "loudnorm=I=-16:TP=-1.0:LRA=11"
        f":measured_I={num('input_i', -99, 0):.2f}"
        f":measured_LRA={num('input_lra', 0, 99):.2f}"
        f":measured_TP={num('input_tp', -99, 99):.2f}"
        f":measured_thresh={num('input_thresh', -99, 0):.2f}"
        f":offset={num('target_offset', -99, 99):.2f}"
        ":linear=true:print_format=summary"
    )


def _loudnorm_applied(video_in: Path, out: Path) -> dict:
    """Mede e aplica loudnorm (alvo TP ≤ −1 dBTP) com valores medidos.

    Retorna o TP medido no arquivo de SAÍDA desta etapa; o TP do MP4
    final (após cauda/concat) é medido de novo em `render_completo`.
    """
    medido = _medir_loudnorm(video_in)
    if float(medido["input_tp"]) == float("-inf"):
        # Silêncio absoluto: nada a normalizar, copia sem loudnorm.
        run(["ffmpeg", "-y", "-i", str(video_in),
             "-c:v", "copy", "-c:a", "copy", str(out)])
        return {"max_truepeak_db": None, "medido_entrada": medido}
    cmd = [
        "ffmpeg", "-y", "-i", str(video_in),
        "-map", "0:v", "-map", "0:a",
        "-filter:a", _filtro_loudnorm_segunda_passada(medido),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", str(out)
    ]
    run(cmd)
    return {"max_truepeak_db": medir_truepeak(out), "medido_entrada": medido}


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
        # V2: emoji/sem-glifo na fonte virava caixa vazia — remove antes.
        tf.write_text(texto_sem_caixa(str(creditos["texto"]), fonte),
                      encoding="utf-8")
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
    # V2: QA reporta o true peak medido no MP4 FINAL (não o da entrada
    # do loudnorm, que era o defeito: relatório -15,01 vs final -2,83).
    loudnorm_result = dict(loudnorm_result)
    loudnorm_result["max_truepeak_db"] = medir_truepeak(final)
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