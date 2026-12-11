"""Legendas: SRT (saída auxiliar) e ASS (renderização estilizada).

Contrato V1 (specs/ESPECIFICACAO.md, regra 6; Fase 3 da specs/CLAUDE_TASKS.md):
- cartões de 2–4 palavras, respeitando pausas naturais da fala;
- palavra ativa em amarelo-limão (#FFD400), demais em branco, contorno escuro;
- posição vertical na faixa de 35–60% do topo (V1 fixa em 45% do topo);
- os tempos vêm de `narracao.palavras` (medidos na gravação do autor) —
  nada aqui estima tempo por divisão de duração;
- legenda aparece com a primeira palavra do cartão e some no silêncio
  (o cartão termina no fim da última palavra).

O SRT não representa palavra ativa colorida — a ASS é a saída de
renderização estilizada (queimada no vídeo na Fase 4) e o SRT fica como
arteato auxiliar.
"""
from __future__ import annotations

BRANCO = "#FFFFFF"
_ATIVA_PADRAO = "#FFD400"
# Faixa da spec: 35–60% do topo. V1 usa o meio da faixa.
_POSICAO_Y = 0.45


# ---------- formatação de tempos ----------

def _stamp_srt(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def _stamp_ass(seconds: float) -> str:
    """ASS usa H:MM:SS.cc (centissegundos)."""
    cs = max(0, round(seconds * 100))
    h, resto = divmod(cs, 360_000)
    m, resto = divmod(resto, 6_000)
    s, cs = divmod(resto, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _cor_ass(hex_color: str) -> str:
    """'#FFD400' (RRGGBB) -> '&H00D4FF&' (ASS usa BGRR, alfa 00 = opaco)."""
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b}{g}{r}&"


# ---------- agrupamento em cartões ----------

def agrupar_cartoes(palavras: list[dict], max_cartao: int = 4,
                    pausa_max: float = 0.35) -> list[list[dict]]:
    """Agrupa em cartões de 2–4 palavras, quebrando antes em pausas largas.

    `pausa_max` (s) é o intervalo entre palavras que força um novo cartão —
    respeita pausas naturais da fala. Um cartão de uma única palavra só
    ocorre quando uma pausa larga isola a palavra; é aceitável porque a
    palavra aparece sozinha por causa do silêncio ao redor.
    """
    if not palavras:
        return []
    cartoes: list[list[dict]] = [[palavras[0]]]
    for w in palavras[1:]:
        ultimo = cartoes[-1]
        intervalo = float(w["inicio_s"]) - float(ultimo[-1]["fim_s"])
        if len(ultimo) >= max_cartao or intervalo > pausa_max:
            cartoes.append([w])
        else:
            ultimo.append(w)
    return cartoes


# ---------- SRT (auxiliar) ----------

def gerar_srt(palavras: list[dict], max_cartao: int = 4,
              pausa_max: float = 0.35) -> str:
    linhas: list[str] = []
    for i, card in enumerate(agrupar_cartoes(palavras, max_cartao, pausa_max), 1):
        inicio = card[0]["inicio_s"]
        fim = card[-1]["fim_s"]
        texto = " ".join(str(w["palavra"]) for w in card)
        linhas.extend([str(i), f"{_stamp_srt(inicio)} --> {_stamp_srt(fim)}",
                       texto, ""])
    return "\n".join(linhas)


# ---------- ASS (estilizado) ----------

def _header_ass(res_x: int, res_y: int) -> str:
    marginv = int(round((1.0 - _POSICAO_Y) * res_y))
    return (
        "[Script Info]\n"
        "Title: Motor V1 - Legendas\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {res_x}\n"
        f"PlayResY: {res_y}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, Strikeout, ScaleX, "
        "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        # Branco primário, contorno escuro, alinhado embaixo-centro; MarginV
        # coloca a linha a 45% do topo (faixa permitida: 35–60%).
        f"Style: Legenda,DejaVu Sans,72,{_cor_ass(BRANCO)},{_cor_ass('#000000')},"
        f"{_cor_ass('#000000')},&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,40,40,"
        f"{marginv},1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n"
    )


def _cartao_eventos(card: list[dict], ativo: str, branco: str) -> list[str]:
    """Um evento por palavra do cartão; o destaque acompanha os tempos medidos.

    A janela de destaque da palavra i vai até o início da palavra i+1 (ou ao
    fim do cartão, se for a última) — o destaque segue o ritmo real da fala
    sem piscar nas micro-pausas dentro do cartão.
    """
    linhas: list[str] = []
    fim_cartao = float(card[-1]["fim_s"])
    for i, w in enumerate(card):
        start = float(w["inicio_s"])
        end = float(card[i + 1]["inicio_s"]) if i + 1 < len(card) else fim_cartao
        end = max(end, start + 0.02)  # destaque nunca tem duração ~zero
        partes: list[str] = []
        for j, outro in enumerate(card):
            texto = str(outro["palavra"])
            if j == i:
                partes.append(f"{{\\c{ativo}}}{texto}{{\\c{branco}}}")
            else:
                partes.append(texto)
        linhas.append(
            f"Dialogue: 0,{_stamp_ass(start)},{_stamp_ass(end)},Legenda,"
            f",0,0,0,,{' '.join(partes)}")
    return linhas


def gerar_ass(palavras: list[dict], cor_ativa: str = _ATIVA_PADRAO,
              max_cartao: int = 4, pausa_max: float = 0.35,
              res_x: int = 1080, res_y: int = 1920) -> str:
    """ASS com palavra ativa colorida, a partir dos tempos medidos.

    A cor ativa vem de `legendas.palavra_ativa_cor` (padrão #FFD400,
    amarelo-limão); as demais palavras são brancas com contorno escuro.
    """
    ativo = _cor_ass(cor_ativa)
    branco = _cor_ass(BRANCO)
    cartoes = agrupar_cartoes(palavras, max_cartao, pausa_max)
    blocos = [
        line
        for card in cartoes
        for line in _cartao_eventos(card, ativo, branco)
    ]
    return "\n".join([_header_ass(res_x, res_y), *blocos]) + "\n"
