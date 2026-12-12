"""Pipeline visual do corpo animado — Fase 4.

Estrutura (FFmpeg local, sem API):

1. **Cena → segmento MP4** (H.264, yuv420p, resolução/fps do contrato):
   - com `zoompan` (zoom/pan/parallax): entrada = imagem única; `zoompan`
     gera N frames com as expressões em `on` (motor/motion.py);
   - sem `zoompan` (ex.: só `varredura_de_luz`): entrada `-loop 1 -t dur`;
     a banda de luz (`geq`) anima os frames pelo timestamp `T`.
   - `texto_tela` (só quando o roteiro declara) entra por `drawtext` com
     `textfile` — o motor exibe o que está no JSON, nunca inventa (regra 9).
2. **Concat** dos segmentos: mesmo codec/resolução/fps → corte limpo,
   sem frame preto e sem congelamento (cada cena tem movimento obrigatório;
   `static` é rejeitado no schema).
3. **Legendas**: `saida.ass` (Fase 2/3) é queimado com o filtro `ass`
   (libass) no estágio do concat.
4. **Áudio**: a narração externa (`narracao.audio`) entra em AAC; `-t
   corpo` preserva a duração exata do corpo animado.

Honestidade (regra 7): com asset estático, o movimento é MECÂNICO de
câmera (zoom/pan/banda de luz). O relatório registra
`animacao_semantica: false` por cena — nunca alegação de animação do
conteúdo.

Saída desta fase: `saida-corpo.mp4` = corpo [0, duracao_s − cauda_s]
com movimento, texto_tela, legendas queimadas e narração. Cauda de loop,
SFX, créditos e QA final: Fases 5–6.
"""
from __future__ import annotations

from pathlib import Path

from .ffmpeg import probe, require_binary, run
from .motion import filtros_cena
from .schema import parse_movimento, ponto_do_loop

W, H, FPS = 1080, 1920, 30


def _esc_concat(value: str) -> str:
    """Escapa caminho para a lista do concat demuxer (quote single)."""
    return str(value).replace("'", "'\\''")


def _esc_filter(value: str) -> str:
    """Escapa valor para uso dentro de um filtergraph do FFmpeg."""
    s = str(value).replace("\\", "/")
    s = s.replace("'", "'\\''")
    s = s.replace(":", "\\:").replace(",", "\\,").replace(";", "\\;")
    return s


def _esc_texto(valor: str) -> str:
    """Escapa texto para `drawtext` (camada de filtro)."""
    s = str(valor).replace("\\", "\\\\")
    s = s.replace("'", "\\'")
    s = s.replace(":", "\\:").replace("%", "%%")
    return s


def _texto_filter(texto: str, fonte: str | None, altura_y: float = 0.18) -> str:
    """`drawtext` do texto_tela: zona superior (hook), centro, branco +
    contorno escuro. y = fração da altura do quadro."""
    fonte_opt = f"fontfile={_esc_filter(fonte)}:" if fonte else ""
    return (
        f"drawtext={fonte_opt}"
        f"text='{_esc_texto(texto)}':fontsize=110:fontcolor=white:"
        f"borderw=6:bordercolor=black:"
        f"x=(w-text_w)/2:y=h*{altura_y:g}"
    )


def _cmd_cena(cena: dict, asset: Path, dur_s: float, out_seg: Path,
               w: int, h: int, fps: int) -> list[str]:
    """Comando ffmpeg que renderiza UM segmento de cena."""
    atomos = parse_movimento(cena["movimento"], f"cenas[{cena['id']}].movimento")
    chain, _ = filtros_cena(atomos, dur_s, fps=fps, w=w, h=h)
    fonte = None
    if "texto_tela" in cena:
        from .motion import fonte_texto
        fonte = fonte_texto()
        if fonte is None:
            raise ValueError(
                f"cenas[{cena['id']}].texto_tela: pedido, mas nenhuma fonte "
                "local (DejaVu/Liberation) encontrada — instale as fontes "
                "ou remova texto_tela do roteiro.")
        tf = out_seg.with_suffix(".txt")
        tf.write_text(str(cena["texto_tela"]), encoding="utf-8")
        chain = list(chain)
        # texto entra antes do format final (legível por cima da luz)
        chain.insert(len(chain) - 1, _texto_filter(cena["texto_tela"], fonte))
    frames = max(1, round(dur_s * fps))
    tem_zoompan = any("zoompan" in c for c in chain)
    vf = ",".join(chain)
    enc = ["-c:v", "libx264", "-preset", "fast", "-crf", "18",
           "-pix_fmt", "yuv420p", "-an"]
    if tem_zoompan:
        cmd = ["ffmpeg", "-y", "-i", str(asset), "-vf", vf,
               "-r", str(fps), "-frames:v", str(frames)]
    else:
        cmd = ["ffmpeg", "-y", "-loop", "1", "-t", f"{dur_s:.3f}",
               "-i", str(asset), "-vf", vf,
               "-r", str(fps), "-frames:v", str(frames)]
    cmd += enc + [str(out_seg)]
    return cmd


def _fps_medio(stream: dict) -> float:
    num, _, den = str(stream.get("avg_frame_rate", "30/1")).partition("/")
    try:
        return round(float(num) / float(den or 1), 4)
    except ValueError:
        return 0.0


def render_corpo(data: dict, roteiro_dir: Path, ass_path: Path | None,
                 audio_path: Path, work_dir: Path, out_dir: Path,
                 w: int = W, h: int = H, fps: int = FPS) -> dict:
    """Renderiza o corpo animado [0, duracao_s − cauda_s] → `saida-corpo.mp4`.

    `work_dir` recebe os segmentos temporários; `out_dir` o artefato.
    Retorna medições reais (ffprobe) + movimentos reconhecidos por cena.
    `w/h/fps` existem para testes do mecanismo em resolução reduzida;
    a produção usa 1080x1920/30.
    """
    require_binary("ffmpeg")
    require_binary("ffprobe")
    corpo = ponto_do_loop(data)
    trabalho = work_dir / "trabalho"
    trabalho.mkdir(parents=True, exist_ok=True)

    movimentos: list[dict] = []
    for cena in data["cenas"]:
        dur_s = round(float(cena["fim_s"]) - float(cena["inicio_s"]), 6)
        asset_rel = Path(cena["asset"])
        asset = asset_rel if asset_rel.is_absolute() else (roteiro_dir / asset_rel)
        seg = trabalho / f"seg-{cena['id']}.mp4"
        run(_cmd_cena(cena, asset, dur_s, seg, w, h, fps))
        atomos = parse_movimento(cena["movimento"], f"cenas[{cena['id']}].movimento")
        _, rotulo = filtros_cena(atomos, dur_s, fps=fps, w=w, h=h)
        movimentos.append({
            "cena": cena["id"],
            "atomos": atomos,
            "mecanismo": rotulo,
            "frames": max(1, round(dur_s * fps)),
            # Regra 7: asset estático → movimento mecânico, NUNCA semântico.
            "animacao_semantica": False,
            "texto_tela": str(cena.get("texto_tela", "")),
        })

    # ---- concat (mesmo codec/res/fps → corte limpo, sem frame preto) ----
    lista = trabalho / "concat.txt"
    linhas = [f"file '{_esc_concat(trabalho / f'seg-{c['id']}.mp4')}'\n"
              for c in data["cenas"]]
    lista.write_text("".join(linhas), encoding="utf-8")
    video = trabalho / "video-som.mp4"
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
           "-r", str(fps)]
    if ass_path is not None and ass_path.is_file():
        cmd += ["-vf", f"ass={_esc_filter(ass_path)}"]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p", "-an", str(video)]
    run(cmd)

    # ---- mux com narração externa (AAC) + duração exata do corpo ----
    final = out_dir / "saida-corpo.mp4"
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video), "-i", str(audio_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-af", (f"apad=whole_dur={corpo:.3f},atrim=0:{corpo:.3f},"
                "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
        "-t", f"{corpo:.3f}", "-movflags", "+faststart",
        str(final),
    ]
    run(cmd)

    probe_out = probe(final)
    v = [s for s in probe_out.get("streams", []) if s.get("codec_type") == "video"]
    a = [s for s in probe_out.get("streams", []) if s.get("codec_type") == "audio"]
    return {
        "corpo_s": round(corpo, 3),
        "saida": str(final),
        "movimentos": movimentos,
        "limitacao": ("asset estático: movimento mecânico de câmera "
                      "(zoom/pan/banda de luz), não animação semântica do conteúdo"),
        "medir": {
            "arquivo": final.name,
            "largura": int(v[0]["width"]),
            "altura": int(v[0]["height"]),
            "fps_medio": _fps_medio(v[0]),
            "codec_video": v[0].get("codec_name"),
            "duracao_s": round(float(probe_out.get("format", {}).get("duration") or 0), 3),
            "codec_audio": a[0].get("codec_name") if a else None,
        },
    }
