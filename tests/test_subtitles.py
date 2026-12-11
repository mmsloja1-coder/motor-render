"""Testes das legendas (SRT auxiliar + ASS estilizada) — Fase 2/3.

A camada de geração (cartões 2–4, cor, posição) vive aqui desde a Fase 2;
os testes de 'ausência de fala sem legenda' e da renderização estilizada do
ASS fecham a Fase 3 (regra 6 da specs/ESPECIFICACAO.md).
"""
from pathlib import Path

import pytest
from motor.subtitles import agrupar_cartoes, gerar_ass, gerar_srt


def _ffmpeg() -> str:
    import shutil
    exe = shutil.which("ffmpeg")
    if not exe:
        pytest.skip("ffmpeg não está no PATH")
    return exe

PALAVRAS = [
    {"palavra": "Seu", "inicio_s": 0.05, "fim_s": 0.28},
    {"palavra": "celular", "inicio_s": 0.30, "fim_s": 0.85},
    {"palavra": "acabou", "inicio_s": 0.90, "fim_s": 1.30},
    {"palavra": "de", "inicio_s": 1.32, "fim_s": 1.40},
    {"palavra": "prever", "inicio_s": 2.00, "fim_s": 2.50},
]


def test_cartao_respeita_maximo_4():
    cartoes = agrupar_cartoes(PALAVRAS, 4)
    assert all(len(c) <= 4 for c in cartoes)
    assert [c[0]["palavra"] for c in cartoes] == ["Seu", "prever"]


def test_pausa_larga_quebra_cartao():
    # pausa de 0,6 s entre "de" (1,40) e "prever" (2,00) > pausa_max (0,35)
    cartoes = agrupar_cartoes(PALAVRAS, 4)
    assert [w["palavra"] for w in cartoes[1]] == ["prever"]


def test_srt_gera_cartoes_com_tempos_reais():
    srt = gerar_srt(PALAVRAS, 4)
    assert "00:00:00,050 --> 00:00:01,400" in srt
    assert "Seu celular acabou de" in srt
    assert "00:00:02,000 --> 00:00:02,500" in srt
    assert "prever" in srt


def test_ass_evento_por_palavra():
    ass = gerar_ass(PALAVRAS)
    dialogues = [l for l in ass.splitlines() if l.startswith("Dialogue:")]
    # 5 palavras → 5 eventos de destaque
    assert len(dialogues) == 5


def test_ass_palavra_ativa_colorida():
    ass = gerar_ass(PALAVRAS)
    linhas_ass = [l for l in ass.splitlines() if l.startswith("Dialogue:")]
    # "Seu": cor ativa #FFD400 (RRGGBB) → &H0000D4FF& (BGRR, alfa 00)
    assert r"{\c&H0000D4FF&}Seu{\c&H00FFFFFF&}" in linhas_ass[0]


def test_ass_pausa_quebra_cartao_tambem():
    cartoes = agrupar_cartoes(PALAVRAS, 4)
    assert len(cartoes) == 2


def test_ass_usa_cor_customizada():
    ass = gerar_ass(PALAVRAS, cor_ativa="#00FF00")
    # #00FF00 RRGGBB → BGRR = &H0000FF00&
    assert "&H0000FF00&" in ass


def test_posicao_y_na_faixa_35_60():
    ass = gerar_ass(PALAVRAS)
    marginv = int(ass.split("Style: Legenda,")[1].split(",")[20])
    # Alignment 2 (embaixo-centro) + MarginV medido a partir da base
    topo = 1 - marginv / 1920
    assert 0.35 <= topo <= 0.60, f"posicao_y {topo} fora da faixa 35–60% do topo"


# ---------- "ausência de fala sem legenda" (Fase 3, regra 6) ----------

def test_toda_fala_tem_legenda():
    """Todo tempo de cada palavra fica coberto por exatamente um cartão.

    É a garantia de 'não há segundo de fala sem legenda': as palavras são
    contíguas e ordenadas (schema), e cartões os partem sem sobreposição —
    o que sobra entre cartões é silêncio, não fala.
    """
    cartoes = agrupar_cartoes(PALAVRAS, 4)
    coberta: set[tuple[float, float]] = set()
    for card in cartoes:
        # cada palavra pertence a um único cartão
        for w in card:
            coberta.add((w["inicio_s"], w["fim_s"]))
    esperadas = {(w["inicio_s"], w["fim_s"]) for w in PALAVRAS}
    assert coberta == esperadas, "há palavra falada sem legenda"


def test_cartao_some_no_silencio():
    """Entre o fim de um cartão e o início do próximo não há legenda acesa.

    A pausa de 0,6 s entre 'de' (fim 1,40) e 'prever' (início 2,00) deve
    ser silêncio: nenhum cartão aparece nesse intervalo.
    """
    cartoes = agrupar_cartoes(PALAVRAS, 4)
    fim_anterior = -1.0
    for card in cartoes:
        inicio = float(card[0]["inicio_s"])
        # início do cartão nunca é antes do fim do anterior + fala contínua;
        # a chave é: não existe cartão cobrindo a pausa
        assert inicio > fim_anterior
        fim_anterior = max(fim_anterior, float(card[-1]["fim_s"]))
    # a pausa (1,40 → 2,00) não está dentro de nenhum cartão
    for card in cartoes:
        s, e = float(card[0]["inicio_s"]), float(card[-1]["fim_s"])
        if s <= 1.40 < 2.00 <= e:
            raise AssertionError("cartão atravessou a pausa de silêncio")


# ---------- renderização estilizada do ASS (Fase 3: 'use ASS') ----------

def test_ass_renderiza_palavra_ativa_colorida(tmp_path: Path):
    """Queima o ASS em frames reais e confirma a cor amarelo-limão da palavra
    ativa dentro da faixa 35–60% do topo.

    Renderiza a cor preta com o filtro `ass` do ffmpeg num instante em que
    'Seu' está ativa (0,05–0,30 s) e mede os pixels: deve haver amarelo
    (#FFD400) da palavra ativa e texto branco dentro da faixa vertical.
    """
    from PIL import Image
    from motor.ffmpeg import run

    ass_path = tmp_path / "saida.ass"
    ass_path.write_text(gerar_ass(PALAVRAS), encoding="utf-8")

    def quadro(segundo: float) -> Image.Image:
        png = tmp_path / f"frame-{segundo}.png"
        run([_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=30:d=3",
             "-vf", f"ass={ass_path.as_posix()}",
             "-ss", f"{segundo:.3f}", "-frames:v", "1", str(png)])
        return Image.open(png).convert("RGB")

    px = quadro(0.15).load()  # dentro da janela de 'Seu' (0,05–0,30)
    amarelos = 0
    linhas_texto: list[int] = []
    for y in range(1920):
        for x in range(1080):
            r, g, b = px[x, y]
            if r > 220 and g > 170 and b < 90:      # #FFD400 (amarelo-limão)
                amarelos += 1
            if r > 200 and g > 200 and b > 200:      # branco (cartão)
                linhas_texto.append(y)
    assert amarelos > 200, f"palavra ativa não aparece em amarelo-limão ({amarelos} px)"
    assert linhas_texto, "nenhuma legenda branca visível no frame"
    centro = sum(linhas_texto) / len(linhas_texto) / 1920
    assert 0.35 <= centro <= 0.60, (
        f"centro da legenda em {centro:.2f} — fora da faixa 35–60% do topo")

