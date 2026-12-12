"""Testes V2: texto_tela que cabe, crédito sem caixa, loudnorm medido,
true peak reportado = true peak do arquivo final."""
import json
import re
from pathlib import Path

from motor.final import _filtro_loudnorm_segunda_passada, medir_truepeak
from motor.motion import fonte_texto
from motor.pipeline import _largura_texto, _texto_filter, ajustar_texto_tela, texto_sem_caixa


def test_v2_texto_tela_longo_cabe_na_largura():
    fonte = fonte_texto()
    for texto in ("TESTE DO MOTOR", "IMAGENS DO CHATGPT",
                  "SFX AOS 6 SEGUNDOS",
                  "UM TEXTO DE TELA MUITO LONGO QUE ANTES ESTOURAVA A TELA INTEIRA"):
        linhas, fontsize = ajustar_texto_tela(texto, fonte, largura=1080)
        assert linhas
        for linha in linhas:
            assert _largura_texto(linha, fonte, fontsize) <= 1080 - 96, (
                texto, linha, fontsize)


def test_v2_texto_filter_quebra_em_linhas():
    fonte = fonte_texto()
    filtro = _texto_filter("IMAGENS DO CHATGPT", fonte, largura=1080, altura=1920)
    # texto que estourava a 110px agora quebra e/ou reduz a fonte
    assert filtro.count("drawtext=") >= 2 or "fontsize=110" not in filtro


def test_v2_credito_sem_caixa_vazia():
    fonte = fonte_texto()
    assert texto_sem_caixa("Editado por Muse 🎬", fonte) == "Editado por Muse"
    assert texto_sem_caixa("Créditos 🎬 ação", fonte) == "Créditos ação"


def test_v2_loudnorm_usa_valores_medidos():
    medido = {"input_i": "-23.50", "input_lra": "7.20", "input_tp": "-15.01",
              "input_thresh": "-34.10", "target_offset": "0.30"}
    filtro = _filtro_loudnorm_segunda_passada(medido)
    assert "measured_I=-23.50" in filtro
    assert "measured_LRA=7.20" in filtro
    assert "measured_TP=-15.01" in filtro
    assert "measured_thresh=-34.10" in filtro
    assert "measured_I=-16" not in filtro
    assert "measured_thresh=-70" not in filtro


def test_v2_tp_reportado_e_o_do_arquivo_final(tmp_path: Path):
    """Render completo: pico_truepeak_db do relatório = TP medido do saida.mp4."""
    from motor.ffmpeg import require_binary, run
    from motor.render import render
    from PIL import Image

    ffmpeg = require_binary("ffmpeg")
    # narração audível (tom), não silêncio: TP real e mensurável
    run([ffmpeg, "-y", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=2.4:sample_rate=44100",
         "-codec:a", "libmp3lame", "-qscale:a", "9",
         str(tmp_path / "nar.mp3")])
    Image.new("RGB", (1080, 1920), color="blue").save(tmp_path / "a.png")
    roteiro = {
        "meta": {"titulo": "T", "duracao_s": 5.0, "plataforma": "reels",
                 "formato": "1080x1920", "fps": 30},
        "cenas": [{"id": "a", "inicio_s": 0, "fim_s": 4.0, "asset": "a.png",
                   "movimento": "zoom_lento",
                   "texto_tela": "IMAGENS DO CHATGPT"}],
        "narracao": {"audio": "nar.mp3", "palavras": [
            {"palavra": "um", "inicio_s": 0.1, "fim_s": 2.0}]},
        "legendas": {"max_palavras_por_cartao": 4},
        "sfx": [],
        "loop": {"modo": "cauda_primeiro_frame", "cauda_s": 1.0},
        "creditos": {"texto": "Editado por Muse 🎬", "tempo_s": 2.0},
    }
    (tmp_path / "roteiro.json").write_text(
        json.dumps(roteiro, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "saida"
    render(roteiro, roteiro_path=tmp_path / "roteiro.json",
           output_dir=out, width=1080, fps=30)

    rel = json.loads((out / "saida-relatorio.json").read_text(encoding="utf-8"))
    checks = {c["item"]: c for c in rel["verificacoes"]}
    tp_str = checks["qa_final"]["pico_truepeak_db"]
    reportado = float(re.search(r"(-?\d+\.?\d*)\s*dBTP", tp_str).group(1))
    medido_final = medir_truepeak(out / "saida.mp4")
    assert medido_final is not None
    assert abs(reportado - medido_final) <= 0.5, (reportado, medido_final)
    assert reportado <= -1.0


def test_v2_clipe_como_cena_e_imagem_no_mesmo_roteiro(tmp_path: Path):
    """V2: cena de clipe animado (loop p/ duração da cena, áudio do clipe
    descartado, texto_tela por cima) + cena de imagem no mesmo render."""
    import copy

    import pytest
    from motor.ffmpeg import probe, require_binary, run
    from motor.render import render
    from motor.schema import ValidationError, validate_script
    from PIL import Image

    ffmpeg = require_binary("ffmpeg")
    Image.new("RGB", (540, 960), color="red").save(tmp_path / "img.png")
    # clipe de 1s gerado da imagem existente, COM áudio (tem de ser descartado)
    run([ffmpeg, "-y", "-loop", "1", "-t", "1", "-i", str(tmp_path / "img.png"),
         "-f", "lavfi", "-i", "sine=frequency=880:duration=1",
         "-vf", "zoompan=z='1+0.3*on/29':d=30:s=540x960:fps=30",
         "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(tmp_path / "clipe.mp4")])
    run([ffmpeg, "-y", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=2.4:sample_rate=44100",
         "-codec:a", "libmp3lame", "-qscale:a", "9",
         str(tmp_path / "nar.mp3")])
    roteiro = {
        "meta": {"titulo": "T", "duracao_s": 5.0, "plataforma": "reels",
                 "formato": "1080x1920", "fps": 30},
        "cenas": [
            # clipe de 1s numa cena de 2s: repete em loop até encher
            {"id": "clipe", "inicio_s": 0, "fim_s": 2.0, "asset": "clipe.mp4",
             "movimento": "nenhum", "texto_tela": "CLIPE ANIMADO"},
            {"id": "foto", "inicio_s": 2.0, "fim_s": 4.0, "asset": "img.png",
             "movimento": "zoom_lento", "texto_tela": "IMAGEM PARADA"},
        ],
        "narracao": {"audio": "nar.mp3", "palavras": [
            {"palavra": "um", "inicio_s": 0.1, "fim_s": 2.0}]},
        "legendas": {"max_palavras_por_cartao": 4},
        "sfx": [],
        "loop": {"modo": "cauda_primeiro_frame", "cauda_s": 1.0},
        "creditos": {"texto": "Editado por Muse 🎬", "tempo_s": 3.0},
    }
    validate_script(roteiro, tmp_path)
    # "nenhum" em imagem parada continua rejeitado
    ruim = copy.deepcopy(roteiro)
    ruim["cenas"][1]["movimento"] = "nenhum"
    with pytest.raises(ValidationError):
        validate_script(ruim, tmp_path)

    (tmp_path / "roteiro.json").write_text(
        json.dumps(roteiro, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "saida"
    render(roteiro, roteiro_path=tmp_path / "roteiro.json",
           output_dir=out, width=1080, fps=30)
    dados = probe(out / "saida.mp4")
    dur = float(dados["format"]["duration"])
    assert abs(dur - 5.0) <= 0.35, dur
    streams = {(s["codec_type"]) for s in dados["streams"]}
    assert streams == {"video", "audio"}
    rel = json.loads((out / "saida-relatorio.json").read_text(encoding="utf-8"))
    checks = {c["item"]: c for c in rel["verificacoes"]}
    movs = {m["cena"]: m for m in checks["render_corpo"]["movimentos"]}
    assert movs["clipe"]["tipo_asset"] == "video"
    assert movs["clipe"]["mecanismo"] == "clipe_video"
    assert movs["foto"]["tipo_asset"] == "imagem"
    assert checks["qa_final"]["status"] == "passed"
