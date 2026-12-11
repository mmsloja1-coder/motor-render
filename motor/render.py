"""Pipeline de renderização de cenas, narração, trilha e legendas."""
from __future__ import annotations
import json
import math
import shlex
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
    if movimento == "static":
        return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={fps},format=yuv420p"
    z = "1.0" if movimento == "zoom_out" else "min(zoom+0.0012,1.16)"
    if movimento == "pan_left":
        x = "iw/2-(iw/zoom/2)+((iw-iw/zoom)*on/{})".format(max(frames - 1, 1))
        y = "ih/2-ih/zoom/2"
    elif movimento == "pan_right":
        x = "iw/2-(iw/zoom/2)+((iw-iw/zoom)*(1-on/{}) )".format(max(frames - 1, 1))
        y = "ih/2-ih/zoom/2"
    else:
        x, y = "iw/2-iw/zoom/2", "ih/2-ih/zoom/2"
    return (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},format=yuv420p")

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
    voz_cfg = data.get("voz", {})
    audio_cfg = data.get("audio", {})
    blocos_legenda: list[tuple[float, float, str]] = []
    clipes: list[Path] = []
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
        filtro = _filtro_movimento(cena.get("movimento", "zoom_in"), w, h, fps, dur)
        args = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-i", str(imagem)]
        if texto:
            args += ["-i", str(voz_path)]
            args += ["-vf", filtro, "-af", f"apad,atrim=0:{dur:.3f},volume={audio_cfg.get('volume_voz', 1.0)}",
                     "-map", "0:v:0", "-map", "1:a:0"]
        else:
            args += ["-vf", filtro, "-an"]
        args += ["-t", f"{dur:.3f}", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "20", "-pix_fmt", "yuv420p"]
        if texto:
            args += ["-c:a", "aac", "-b:a", "192k"]
        args += ["-movflags", "+faststart", str(clip)]
        executar(args)
        clipes.append(clip)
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

    inputs = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(combinado)]
    filtros = []
    audio_labels = []
    audio_index = 1
    musica = resolver(base, audio_cfg.get("musica"))
    if musica:
        if not musica.is_file():
            raise MotorError(f"Arquivo de música não encontrado: {musica}")
        inputs += ["-stream_loop", "-1", "-i", str(musica)]
        filtros.append(f"[{audio_index}:a]volume={float(audio_cfg.get('volume_musica', 0.12))},atrim=0:{cursor:.3f}[mus]")
        audio_labels.append("[mus]")
        audio_index += 1
    for cena_idx, cena in enumerate(data["cenas"], 1):
        for efeito in cena.get("efeitos", []):
            if isinstance(efeito, str):
                arquivo, inicio, volume = efeito, sum(float(c.get("duracao", 5)) for c in data["cenas"][:cena_idx-1]), 0.8
            else:
                arquivo = efeito.get("arquivo")
                inicio = float(efeito.get("inicio", sum(float(c.get("duracao", 5)) for c in data["cenas"][:cena_idx-1])))
                volume = float(efeito.get("volume", 0.8))
            efeito_path = resolver(base, arquivo)
            if not efeito_path or not efeito_path.is_file():
                raise MotorError(f"Efeito sonoro não encontrado: {efeito_path}")
            inputs += ["-i", str(efeito_path)]
            delay = max(0, round(inicio * 1000))
            filtros.append(f"[{audio_index}:a]volume={volume},adelay={delay}|{delay},apad,atrim=0:{cursor:.3f}[sfx{audio_index}]")
            audio_labels.append(f"[sfx{audio_index}]")
            audio_index += 1

    tem_audio_extra = bool(audio_labels)
    if tem_audio_extra:
        filtros.insert(0, f"[0:a]volume={float(audio_cfg.get('volume_voz', 1.0))}[voz]")
        audio_labels.insert(0, "[voz]")
        filtros.append(f"{''.join(audio_labels)}amix=inputs={len(audio_labels)}:duration=first:dropout_transition=2,alimiter=limit=0.95[aout]")
    filtro_video = ""
    if srt.exists():
        leg = escapar_subtitles(srt)
        tamanho = int(legendas_cfg.get("tamanho", 58))
        cor = str(legendas_cfg.get("cor", "white"))
        fundo = str(legendas_cfg.get("fundo", "black@0.55"))
        filtro_video = f"subtitles='{leg}':force_style='FontName=Arial,FontSize={tamanho},PrimaryColour=&H00FFFFFF,Outline=3,Shadow=1,Alignment=2,MarginV=150,BackColour=&H80000000'"
    if filtro_video:
        inputs += ["-vf", filtro_video]
    if tem_audio_extra:
        inputs += ["-filter_complex", ";".join(filtros), "-map", "0:v:0", "-map", "[aout]"]
    inputs += ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(destino)]
    executar(inputs)
    relatorio = analisar_video(destino, w, h)
    relatorio["roteiro"] = str(Path(caminho_roteiro).resolve())
    relatorio["cenas"] = len(clipes)
    relatorio["legendas_queimadas"] = bool(srt.exists())
    relatorio["qa_aprovado"] = relatorio["aprovado"]
    (destino.parent / f"{destino.stem}.qa.json").write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    if not relatorio["aprovado"]:
        raise MotorError(f"QA reprovado. Relatório: {destino.stem}.qa.json")
    return relatorio
