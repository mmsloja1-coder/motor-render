"""Pipeline de renderização de cenas, narração, trilha e legendas."""
from __future__ import annotations
import json
import math
from pathlib import Path
from .qa import analisar_video
from .schema import carregar_roteiro
from .subtitles import gerar_srt, escapar_subtitles
from .tts import gerar_voz
from .utils import MotorError, exigir_binario, executar, resolver

def _duracao(path: Path) -> float:
    ffprobe = exigir_binario("ffprobe")
    out = executar([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)])
    return max(0.1, float(out.strip()))

def _filtro_movimento(movimento: str, w: int, h: int, fps: int, dur: float) -> str:
    frames = max(1, math.ceil(dur * fps))
    base = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    if movimento == "static":
        return f"{base},fps={fps},format=yuv420p"
    zoom = "max(zoom-0.0012,1.0)" if movimento == "zoom_out" else "min(zoom+0.0012,1.16)"
    if movimento == "pan_left":
        x = f"iw/2-iw/zoom/2+(iw-iw/zoom)*on/{max(frames-1,1)}"
    elif movimento == "pan_right":
        x = f"iw/2-iw/zoom/2+(iw-iw/zoom)*(1-on/{max(frames-1,1)})"
    else:
        x = "iw/2-iw/zoom/2"
    y = "ih/2-ih/zoom/2"
    return f"{base},zoompan=z='{zoom}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},format=yuv420p"

def renderizar(caminho_roteiro: str | Path, output: str | Path | None = None) -> dict:
    data, base = carregar_roteiro(caminho_roteiro)
    ffmpeg = exigir_binario("ffmpeg")
    fmt = data.get("formato", {})
    w, h, fps = fmt.get("largura", 1080), fmt.get("altura", 1920), fmt.get("fps", 30)
    if w % 2 or h % 2:
        raise MotorError("Largura e altura precisam ser números pares para codificação H.264.")
    destino = Path(output or data.get("saida", "saida/video.mp4")).expanduser()
    if not destino.is_absolute():
        destino = (base / destino).resolve()
    destino.parent.mkdir(parents=True, exist_ok=True)
    work = destino.parent / ".motor-work"
    work.mkdir(parents=True, exist_ok=True)
    voz_cfg, audio_cfg = data.get("voz", {}), data.get("audio", {})
    blocos_legenda: list[tuple[float, float, str]] = []
    clipes: list[Path] = []
    inicios_cena: list[float] = []
    cursor = 0.0

    for idx, cena in enumerate(data["cenas"], 1):
        imagem = resolver(base, cena["imagem"])
        if not imagem or not imagem.is_file():
            raise MotorError(f"Cena {idx}: imagem não encontrada: {imagem}")
        texto = cena.get("texto", "").strip()
        solicitado = float(cena.get("duracao", 5))
        voz_path = work / f"voz_{idx:03}.mp3"
        voz_dur = 0.0
        if texto:
            gerar_voz(texto, voz_path, {**voz_cfg, **cena.get("voz", {})})
            voz_dur = _duracao(voz_path)
        dur = max(solicitado, voz_dur + 0.15)
        clip = work / f"cena_{idx:03}.mp4"
        args = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-i", str(imagem)]
        if texto:
            args += ["-i", str(voz_path)]
        else:
            args += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        args += ["-vf", _filtro_movimento(cena.get("movimento", "zoom_in"), w, h, fps, dur),
                 "-map", "0:v:0", "-map", "1:a:0", "-af", f"apad,atrim=0:{dur:.3f}",
                 "-t", f"{dur:.3f}", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                 "-movflags", "+faststart", str(clip)]
        executar(args)
        clipes.append(clip)
        inicios_cena.append(cursor)
        if texto:
            blocos_legenda.append((cursor, cursor + dur, texto))
        cursor += dur

    lista = work / "concat.txt"
    lista.write_text("".join(f"file '{p.as_posix()}'\n" for p in clipes), encoding="utf-8")
    combinado = work / "combinado.mp4"
    executar([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
              "-i", str(lista), "-c", "copy", str(combinado)])

    srt = work / "legendas.srt"
    legendas_cfg = data.get("legendas", {})
    if legendas_cfg.get("habilitadas", True) and blocos_legenda:
        gerar_srt(blocos_legenda, srt)

    args_final = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(combinado)]
    filtros: list[str] = []
    labels: list[str] = []
    audio_index = 1
    musica = resolver(base, audio_cfg.get("musica"))
    if musica:
        if not musica.is_file():
            raise MotorError(f"Arquivo de música não encontrado: {musica}")
        args_final += ["-stream_loop", "-1", "-i", str(musica)]
        filtros.append(f"[{audio_index}:a]volume={float(audio_cfg.get('volume_musica', 0.12))},atrim=0:{cursor:.3f}[mus]")
        labels.append("[mus]")
        audio_index += 1
    for cena_idx, cena in enumerate(data["cenas"]):
        for efeito in cena.get("efeitos", []):
            if isinstance(efeito, str):
                arquivo, inicio, volume = efeito, inicios_cena[cena_idx], 0.8
            else:
                arquivo = efeito.get("arquivo")
                inicio = float(efeito.get("inicio", inicios_cena[cena_idx]))
                volume = float(efeito.get("volume", 0.8))
            efeito_path = resolver(base, arquivo)
            if not efeito_path or not efeito_path.is_file():
                raise MotorError(f"Efeito sonoro não encontrado: {efeito_path}")
            args_final += ["-i", str(efeito_path)]
            delay = max(0, round(inicio * 1000))
            filtros.append(f"[{audio_index}:a]volume={volume},adelay={delay}|{delay},apad,atrim=0:{cursor:.3f}[sfx{audio_index}]")
            labels.append(f"[sfx{audio_index}]")
            audio_index += 1

    fade = max(0.0, min(float(audio_cfg.get("fade_out", 1.0)), cursor))
    fade_start = max(0.0, cursor - fade)
    if labels:
        filtros.insert(0, "[0:a]anull[voz]")
        labels.insert(0, "[voz]")
        filtros.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:dropout_transition=2,alimiter=limit=0.95,afade=t=out:st={fade_start:.3f}:d={fade:.3f}[aout]")
    else:
        filtros.append(f"[0:a]afade=t=out:st={fade_start:.3f}:d={fade:.3f}[aout]")
    args_final += ["-filter_complex", ";".join(filtros), "-map", "0:v:0", "-map", "[aout]"]

    if srt.exists():
        leg = escapar_subtitles(srt)
        tamanho = int(legendas_cfg.get("tamanho", 58))
        args_final += ["-vf", f"subtitles='{leg}':force_style='FontName=Arial,FontSize={tamanho},PrimaryColour=&H00FFFFFF,Outline=3,Shadow=1,Alignment=2,MarginV=150,BackColour=&H80000000'"]
    args_final += ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
                   "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(destino)]
    executar(args_final)
    relatorio = analisar_video(destino, w, h)
    relatorio.update({"roteiro": str(Path(caminho_roteiro).resolve()), "cenas": len(clipes),
                      "legendas_queimadas": bool(srt.exists()), "qa_aprovado": relatorio["aprovado"]})
    (destino.parent / f"{destino.stem}.qa.json").write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    if not relatorio["aprovado"]:
        raise MotorError(f"QA reprovado. Relatório: {destino.stem}.qa.json")
    return relatorio
