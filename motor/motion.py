"""Movimento de cena — Fase 4.

Os átomos do contrato V1 produzem MOVIMENTO DE CÂMERA local sobre o asset
(mecanismo ffmpeg: `zoompan` para zoom/pan, `geq` para a banda de luz).

Honestidade obrigatória (regra 7 de specs/INSTRUCAO_CLAUDE.md): quando o
asset é uma imagem ESTÁTICA, o que existe aqui é movimento mecânico de
câmera — NÃO é alegação de animação semântica do conteúdo. O relatório do
render registra `animacao_semantica: false` por cena.

Limitações documentadas:
- `parallax` com um único asset é APROXIMADO (zoom lento diferenciado +
  deriva suave). Parallax de camadas separadas é pós-V1.
- `varredura_de_luz` é uma banda de luma (gaussiana, 32 níveis, sigma
  110 px) varrendo da esquerda para a direita durante a cena (geq).
- Combinações contraditórias (zoom_out + zoom_in/zoom_lento/parallax,
  pan_esquerda + pan_direita) são rejeitadas no schema.

Fórmulas (zoompan, `on` = nº do frame de saída, N = nº de frames − 1):
- zoom_in     z: 1.00 → 1.30   (amplitude 0.30)
- zoom_lento  z: 1.00 → 1.12   (amplitude 0.12)
- zoom_out    z: 1.30 → 1.00   (abre a câmera)
- pan_*       z fixo em 1.30 (margem para o pan) + x varre [0, iw−iw/z]
- parallax    z: 1.00 → 1.15   (aproximação; drift central suave)
- combinações somam as amplitudes de zoom e usam o pan como x.
"""
from __future__ import annotations

from pathlib import Path
from functools import lru_cache

W, H = 1080, 1920

ZOOM_IN = 0.30
ZOOM_LENTO = 0.12
ZOOM_OUT = 0.30
PAN_ZOOM = 1.30
PARALLAX_ZOOM = 0.15

LUM_AMPLITUDE = 32.0   # níveis de luma da banda de luz (0-255)
LUM_SIGMA_PX = 110.0   # espessura da banda (px)

_PAN_ESQ = frozenset({"pan_esquerda", "pan_left"})
_PAN_DIR = frozenset({"pan_direita", "pan_right"})


def _n_frames(dur_s: float, fps: int) -> tuple[int, int]:
    frames = max(1, round(dur_s * fps))
    return frames, max(frames - 1, 1)


def filtro_zoompan(atomos: list[str], dur_s: float, fps: int = 30,
                   w: int = W, h: int = H) -> str | None:
    """Filtro `zoompan` para os átomos de câmera; `None` se a cena não tem
    nenhum átomo de zoom/pan/parallax (só luz, por exemplo)."""
    a = set(atomos)
    tem_zoom = a & {"zoom_in", "zoom_out", "zoom_lento"}
    tem_pan = a & (_PAN_ESQ | _PAN_DIR)
    tem_par = "parallax" in a
    if not (tem_zoom or tem_pan or tem_par):
        return None

    frames, n = _n_frames(dur_s, fps)

    if "zoom_out" in a:
        z = f"1+{ZOOM_OUT:.2f}-{ZOOM_OUT:.2f}*on/{n}"
    else:
        amp = 0.0
        if "zoom_in" in a:
            amp += ZOOM_IN
        if "zoom_lento" in a:
            amp += ZOOM_LENTO
        if tem_par:
            amp += PARALLAX_ZOOM
        z = f"1+{amp:.2f}*on/{n}" if amp > 0 else "1.0"

    if a & _PAN_ESQ:
        x = f"(iw-iw/zoom)*(1-on/{n})"
    elif a & _PAN_DIR:
        x = f"(iw-iw/zoom)*on/{n}"
    else:
        x = "(iw-iw/zoom)/2"
    y = "(ih-ih/zoom)/2"
    return (
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:"
        f"s={w}x{h}:fps={fps}"
    )


def filtro_luz(dur_s: float, w: int = W) -> str:
    """Banda de luz em varredura esquerda→direita via `geq` (plano luma).

    Centro da banda xc(t) varre de −0.2·W a +1.2·W ao longo da cena;
    gaussiana de amplitude `LUM_AMPLITUDE` e sigma `LUM_SIGMA_PX`.
    """
    dur = max(float(dur_s), 0.5)
    xc = f"({w}*(-0.2+1.4*(T/{dur:.3f})))"
    lum = (
        f"min(lum(X,Y)+{LUM_AMPLITUDE:g}*exp(-((X-{xc})^2)"
        f"/(2*{LUM_SIGMA_PX:g}*{LUM_SIGMA_PX:g})),255)"
    )
    return f"geq=lum='{lum}':cb='cb(X,Y)':cr='cr(X,Y)'"


def filtros_cena(atomos: list[str], dur_s: float, fps: int = 30,
                 w: int = W, h: int = H) -> tuple[list[str], str]:
    """Cadeia de filtros do vídeo de uma cena + rótulo curto do mecanismo.

    Ordem: base (cover w:h) → zoompan (se houver) → [yuv + geq (se
    houver luz)] → yuv final. Cada elemento da lista é um estágio.
    """
    chain = [
        f"scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},setsar=1"
    ]
    rotulos: list[str] = []
    zp = filtro_zoompan(atomos, dur_s, fps, w=w, h=h)
    if zp:
        chain.append(zp)
        rotulos.append("zoompan")
    if "varredura_de_luz" in atomos:
        chain.append("format=yuv420p")
        chain.append(filtro_luz(dur_s, w))
        rotulos.append("geq(luz)")
    chain.append("format=yuv420p")
    return chain, "+".join(rotulos) if rotulos else "estático_base"


def fonte_texto() -> str | None:
    """Fonte local para `drawtext` (texto_tela/créditos)."""
    for cand in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if Path(cand).is_file():
            return cand
    return None