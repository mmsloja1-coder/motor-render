"""Testes das legendas (SRT auxiliar + ASS estilizada) — Fase 2."""
from motor.subtitles import agrupar_cartoes, gerar_ass, gerar_srt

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
