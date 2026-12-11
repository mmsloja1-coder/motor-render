"""Testes do schema V1: estrutura válida + casos inválidos.

Cada teste inválido valida UM critério da Fase 1, exigindo que a mensagem de
erro aponte o caminho JSON (ex.: `cenas[0].movimento`).
"""
import json
from pathlib import Path

import pytest
from motor.schema import (
    ValidationError,
    carregar_roteiro,
    parse_movimento,
    ponto_do_loop,
    validate_script,
)


def valid_data() -> dict:
    """Roteiro mínimo e completo do V1, sem checagem de filesystem.

    Nota: `duracao_s` (5) inclui a cauda (1s); o corpo animado é 0–4s.
    """
    return {
        "meta": {"titulo": "Teste", "duracao_s": 5, "plataforma": "reels",
                 "formato": "1080x1920", "fps": 30},
        "cenas": [
            {"id": "hook", "inicio_s": 0, "fim_s": 2.0, "asset": "a.png",
             "movimento": "zoom_lento"},
            {"id": "prova", "inicio_s": 2.0, "fim_s": 4.0, "asset": "b.png",
             "movimento": "varredura_de_luz", "texto_tela": "PROVA"},
        ],
        "narracao": {"audio": "nar.mp3", "texto": "Olá mundo",
                     "palavras": [
                         {"palavra": "Olá", "inicio_s": 0.1, "fim_s": 0.5},
                         {"palavra": "mundo", "inicio_s": 0.6, "fim_s": 1.2},
                     ]},
        "legendas": {"estilo": "branco_com_contorno", "max_palavras_por_cartao": 3},
        "sfx": [],
        "loop": {"modo": "cauda_primeiro_frame", "cauda_s": 1.0},
        "creditos": {"texto": "Editado por Muse 🎬", "tempo_s": 3.0},
    }


def test_valid_structure_without_filesystem():
    validate_script(valid_data())


def test_ponto_do_loop():
    assert ponto_do_loop(valid_data()) == pytest.approx(4.0)


# ---------- meta ----------

def test_raiz_nao_objeto():
    with pytest.raises(ValidationError, match="raiz"):
        validate_script([])


def test_campo_topo_ausente():
    data = valid_data()
    del data["creditos"]
    with pytest.raises(ValidationError, match="creditos: campo obrigatório ausente"):
        validate_script(data)


def test_fps_incorreto():
    data = valid_data()
    data["meta"]["fps"] = 60
    with pytest.raises(ValidationError, match="meta.fps"):
        validate_script(data)


def test_formato_incorreto():
    data = valid_data()
    data["meta"]["formato"] = "720x1280"
    with pytest.raises(ValidationError, match="meta.formato"):
        validate_script(data)


@pytest.mark.parametrize("valor", [0, -2, "x", None, True])
def test_duracao_invalida(valor):
    data = valid_data()
    data["meta"]["duracao_s"] = valor
    with pytest.raises(ValidationError, match="meta.duracao_s"):
        validate_script(data)


# ---------- cenas / movimento ----------

def test_cena_sem_movimento_falha():
    data = valid_data()
    del data["cenas"][0]["movimento"]
    with pytest.raises(ValidationError, match="cenas\\[0\\]"):
        validate_script(data)


def test_movimento_estatico_rejeitado():
    data = valid_data()
    data["cenas"][0]["movimento"] = "static"
    with pytest.raises(ValidationError, match="cenas\\[0\\].movimento"):
        validate_script(data)


def test_movimento_atomo_desconhecido():
    data = valid_data()
    data["cenas"][1]["movimento"] = "voar_para_cima"
    with pytest.raises(ValidationError, match="cenas\\[1\\].movimento"):
        validate_script(data)


@pytest.mark.parametrize("bruto", ["", "   ", "zoom_lento +", "+ zoom_in", "a + + b"])
def test_movimento_formato_invalido(bruto):
    with pytest.raises(ValidationError):
        parse_movimento(bruto)


def test_movimento_combinacao_valida():
    assert parse_movimento("zoom_lento + varredura_de_luz") == [
        "zoom_lento", "varredura_de_luz"]


def test_cenas_nao_ordenadas():
    data = valid_data()
    data["cenas"][0]["inicio_s"], data["cenas"][0]["fim_s"] = 1.0, 3.0
    data["cenas"][1]["inicio_s"], data["cenas"][1]["fim_s"] = 0.0, 1.0
    with pytest.raises(ValidationError, match="cenas\\[0\\].inicio_s"):
        validate_script(data)


def test_cenas_com_lacuna():
    data = valid_data()
    data["cenas"][1]["inicio_s"] = 3.0  # lacuna de 1s (esperado 2.0)
    with pytest.raises(ValidationError, match="cenas\\[1\\].inicio_s"):
        validate_script(data)


def test_cenas_excedem_corpo():
    data = valid_data()
    data["cenas"][1]["fim_s"] = 4.5  # corpo termina em 4.0 (cauda de 1s)
    with pytest.raises(ValidationError, match="cenas\\[1\\].fim_s"):
        validate_script(data)


def test_fim_s_menor_que_inicio():
    data = valid_data()
    data["cenas"][0]["inicio_s"], data["cenas"][0]["fim_s"] = 2.0, 1.0
    with pytest.raises(ValidationError, match="cenas\\[0\\].fim_s"):
        validate_script(data)


def test_id_duplicado():
    data = valid_data()
    data["cenas"][1]["id"] = "hook"
    with pytest.raises(ValidationError, match="cenas\\[1\\].id"):
        validate_script(data)


def test_texto_tela_tipo_errado():
    data = valid_data()
    data["cenas"][0]["texto_tela"] = 42
    with pytest.raises(ValidationError, match="cenas\\[0\\].texto_tela"):
        validate_script(data)


# ---------- narracao (áudio externo + tempos medidos; motor NÃO sintetiza voz) ----------

def test_narracao_audio_obrigatorio():
    data = valid_data()
    del data["narracao"]["audio"]
    with pytest.raises(ValidationError, match="narracao.audio"):
        validate_script(data)


def test_narracao_palavras_obrigatorias():
    data = valid_data()
    data["narracao"]["palavras"] = []
    with pytest.raises(ValidationError, match="narracao.palavras"):
        validate_script(data)


def test_palavra_sem_tempos_validos():
    data = valid_data()
    data["narracao"]["palavras"].append(
        {"palavra": "x", "inicio_s": 1.2, "fim_s": 0.5})
    with pytest.raises(ValidationError, match="narracao.palavras\\[2\\].fim_s"):
        validate_script(data)


def test_palavras_sobrepostas():
    data = valid_data()
    data["narracao"]["palavras"].append(
        {"palavra": "y", "inicio_s": 1.0, "fim_s": 1.5})  # sobrepõe 0.6–1.2
    with pytest.raises(ValidationError, match="narracao.palavras\\[2\\].inicio_s"):
        validate_script(data)


def test_palavra_excede_corpo():
    data = valid_data()
    data["narracao"]["palavras"][0].update({"inicio_s": 3.9, "fim_s": 4.5})
    with pytest.raises(ValidationError, match="narracao.palavras\\[0\\].fim_s"):
        validate_script(data)


# ---------- legendas ----------

@pytest.mark.parametrize("valor", [1, 5, "4"])
def test_legenda_cartao_fora_da_faixa(valor):
    data = valid_data()
    data["legendas"]["max_palavras_por_cartao"] = valor
    with pytest.raises(ValidationError, match="max_palavras_por_cartao"):
        validate_script(data)


# ---------- sfx ----------

def test_sfx_fora_do_corpo():
    data = valid_data()
    data["sfx"].append({"evento": "ding", "tempo_s": 9.0, "arquivo": "d.mp3"})
    with pytest.raises(ValidationError, match="sfx\\[0\\].tempo_s"):
        validate_script(data)


def test_sfx_campo_ausente():
    data = valid_data()
    data["sfx"].append({"evento": "ding", "tempo_s": 1.0})
    with pytest.raises(ValidationError, match="sfx\\[0\\].arquivo"):
        validate_script(data)


# ---------- loop / creditos ----------

def test_loop_modo_invalido():
    data = valid_data()
    data["loop"]["modo"] = "cabeca_congelada"
    with pytest.raises(ValidationError, match="loop.modo"):
        validate_script(data)


def test_cauda_maior_que_duracao():
    data = valid_data()
    data["loop"]["cauda_s"] = 6.0
    with pytest.raises(ValidationError, match="loop.cauda_s"):
        validate_script(data)


def test_creditos_depois_do_ponto_do_loop():
    data = valid_data()
    data["creditos"]["tempo_s"] = 4.5  # cauda começa em 4.0
    with pytest.raises(ValidationError, match="creditos.tempo_s"):
        validate_script(data)


# ---------- contrato fechado: campos fora do V1 são erro ----------

@pytest.mark.parametrize("secao, chave, esperado", [
    ("meta", "resolucao", "meta"),
    ("cenas", "zoom", "cenas\\[0\\]"),
    ("narracao", "voz", "narracao"),
    ("narracao", "velocidade", "narracao"),
    ("narracao", "engine", "narracao"),
    ("legendas", "habilitadas", "legendas"),
    ("loop", "pulo", "loop"),
    ("creditos", "fonte", "creditos"),
])
def test_campo_desconhecido_rejeitado(secao, chave, esperado):
    data = valid_data()
    if secao == "cenas":
        data["cenas"][0][chave] = 1
    else:
        data[secao][chave] = 1
    with pytest.raises(ValidationError, match=esperado):
        validate_script(data)


def test_sfx_campo_desconhecido_rejeitado():
    data = valid_data()
    data["sfx"].append({"evento": "ding", "tempo_s": 0.5, "arquivo": "d.mp3", "volume": 0.5})
    with pytest.raises(ValidationError, match="sfx\\[0\\]"):
        validate_script(data)


def test_palavra_desconhecida_rejeitada():
    data = valid_data()
    data["narracao"]["palavras"][0]["dicao"] = "forte"
    with pytest.raises(ValidationError, match="narracao.palavras\\[0\\]"):
        validate_script(data)


def test_campo_topo_desconhecido_rejeitado():
    data = valid_data()
    data["musica"] = "trilha.mp3"
    with pytest.raises(ValidationError, match="raiz"):
        validate_script(data)


# ---------- arquivos referenciados ----------

def test_arquivo_ausente_ao_validar_caminho(tmp_path: Path):
    data = valid_data()
    alvo = tmp_path / "roteiro.json"
    alvo.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValidationError, match="cenas\\[0\\].asset"):
        carregar_roteiro(alvo)
    validate_script(data)  # base_dir=None não checa filesystem


def test_json_invalido_dentro_do_arquivo(tmp_path: Path):
    alvo = tmp_path / "quebrado.json"
    alvo.write_text("{ nao é json ]", encoding="utf-8")
    with pytest.raises(ValidationError, match="JSON inválido"):
        carregar_roteiro(alvo)


def test_exemplo_do_repo_valida_sem_base_dir():
    """O exemplo do repo é estruturalmente válido (arquivos em Fase 7/fixture)."""
    raiz = Path(__file__).resolve().parent.parent
    exemplo = json.loads((raiz / "exemplos" / "roteiro-exemplo.json").read_text(
        encoding="utf-8"))
    validate_script(exemplo)  # base_dir=None: sem checagem de arquivos
