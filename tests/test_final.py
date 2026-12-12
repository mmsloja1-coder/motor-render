"""Testes da Fase 5-6: QA final + loop + SFX + créditos."""
import json
import tempfile
from pathlib import Path

import pytest
from motor.render import render, verificar_alinhamento


def _audio_real(tmp_path: Path, segundos: float) -> None:
    from motor.ffmpeg import require_binary, run
    ffmpeg = require_binary("ffmpeg")
    run([ffmpeg, "-y", "-f", "lavfi", "-i",
         f"anullsrc=r=44100:cl=mono:d={segundos:.3f}",
         "-codec:a", "libmp3lame", "-qscale:a", "9",
         str(tmp_path / "nar.mp3")])


def _sfx_real(tmp_path: Path, nome: str, segundos: float = 0.5) -> None:
    from motor.ffmpeg import require_binary, run
    ffmpeg = require_binary("ffmpeg")
    run([ffmpeg, "-y", "-f", "lavfi", "-i",
         f"sine=frequency=440:duration={segundos}",
         "-codec:a", "libmp3lame", "-qscale:a", "9",
         str(tmp_path / nome)])


def test_fase56_completa(tmp_path: Path):
    """Fase 5-6: corpo + loop + SFX + créditos + QA final."""
    roteiro = {
        "meta": {"titulo": "T", "duracao_s": 5.0, "plataforma": "reels",
                 "formato": "1080x1920", "fps": 30},
        "cenas": [
            {"id": "a", "inicio_s": 0, "fim_s": 4.0, "asset": "a.png",
             "movimento": "zoom_lento", "texto_tela": "SEU CELULAR JÁ SABE"},
        ],
        "narracao": {"audio": "nar.mp3", "palavras": [
            {"palavra": "um", "inicio_s": 0.1, "fim_s": 0.5},
            {"palavra": "dois", "inicio_s": 0.6, "fim_s": 2.0},
        ]},
        "legendas": {"max_palavras_por_cartao": 4, "palavra_ativa_cor": "#FFD400"},
        "sfx": [
            {"evento": "notificacao", "tempo_s": 1.0, "arquivo": "ding.mp3"},
            {"evento": "transicao", "tempo_s": 3.0, "arquivo": "whoosh.mp3"},
        ],
        "loop": {"modo": "cauda_primeiro_frame", "cauda_s": 1.0},
        "creditos": {"texto": "Editado por Muse 🎬", "tempo_s": 2.0},
    }
    (tmp_path / "roteiro.json").write_text(
        json.dumps(roteiro, ensure_ascii=False), encoding="utf-8")
    _audio_real(tmp_path, 2.4)  # corpo 4.0 s; áudio 2.4 s
    _sfx_real(tmp_path, "ding.mp3")
    _sfx_real(tmp_path, "whoosh.mp3")
    # asset real
    from PIL import Image
    Image.new("RGB", (1080, 1920), color="blue").save(tmp_path / "a.png")
    out = tmp_path / "saida"
    render(roteiro, roteiro_path=tmp_path / "roteiro.json",
           output_dir=out, width=1080, fps=30)
    # saídas
    assert (out / "saida.mp4").is_file()
    assert (out / "saida.srt").is_file()
    assert (out / "saida.ass").is_file()
    assert (out / "saida-capa.jpg").is_file()
    rel = json.loads((out / "saida-relatorio.json").read_text(encoding="utf-8"))
    assert rel["status"] == "completed"
    checks = {c["item"]: c for c in rel["verificacoes"]}
    assert checks["qa_final"]["status"] == "passed"
    assert "movimento_por_segundo" in checks["qa_final"]
    assert "pico_truepeak_db" in checks["qa_final"]
    # O pico true peak deve ser um valor medido, não "not_checked"
    tp_str = checks["qa_final"]["pico_truepeak_db"]
    assert "dBTP" in tp_str
    # O valor deve ser <= -1.0 (espec): aceita -1.0, -1.5, etc. Rejeita -0.9, -0.5
    assert tp_str != "not_checked"
    # Extrair o valor numérico para validar
    import re
    match = re.search(r'(-?\d+\.?\d*)\s*dBTP', tp_str)
    assert match, f"Não conseguiu extrair TP de '{tp_str}'"
    tp_val = float(match.group(1))
    assert tp_val <= -1.0, f"True peak {tp_val} dBTP > -1.0 dBTP (limite da spec)"


def test_fase56_credito_visivel_antes_loop(tmp_path: Path):
    """créditos.tempo_s deve ser < ponto_do_loop (corpo)."""
    roteiro = {
        "meta": {"titulo": "T", "duracao_s": 5.0, "plataforma": "reels",
                 "formato": "1080x1920", "fps": 30},
        "cenas": [
            {"id": "a", "inicio_s": 0, "fim_s": 4.0, "asset": "a.png",
             "movimento": "zoom_lento"},
        ],
        "narracao": {"audio": "nar.mp3", "palavras": [
            {"palavra": "um", "inicio_s": 0.1, "fim_s": 2.0},
        ]},
        "legendas": {"max_palavras_por_cartao": 4},
        "sfx": [],
        "loop": {"modo": "cauda_primeiro_frame", "cauda_s": 1.0},
        # crédito após o ponto do loop (4.0 = corpo) → deve falhar na validação CLI
        "creditos": {"texto": "créditos", "tempo_s": 4.5},
    }
    (tmp_path / "roteiro.json").write_text(
        json.dumps(roteiro, ensure_ascii=False), encoding="utf-8")
    _audio_real(tmp_path, 2.4)
    from PIL import Image
    Image.new("RGB", (1080, 1920), color="blue").save(tmp_path / "a.png")
    out = tmp_path / "saida"
    # render() não valida - só CLI.valida_script() faz. O teste verifica que o CLI captura o erro.
    from motor.cli import main
    assert main(["render", str(tmp_path / "roteiro.json"), "--largura", "1080", "--fps", "30"]) == 2


def test_fase56_sfx_tempo_fora_corpo(tmp_path: Path):
    """SFX tempo_s deve estar em [0, corpo). O CLI.valida_script() falha."""
    roteiro = {
        "meta": {"titulo": "T", "duracao_s": 5.0, "plataforma": "reels",
                 "formato": "1080x1920", "fps": 30},
        "cenas": [
            {"id": "a", "inicio_s": 0, "fim_s": 4.0, "asset": "a.png",
             "movimento": "zoom_lento"},
        ],
        "narracao": {"audio": "nar.mp3", "palavras": [
            {"palavra": "um", "inicio_s": 0.1, "fim_s": 2.0},
        ]},
        "legendas": {"max_palavras_por_cartao": 4},
        "sfx": [{"evento": "tarde", "tempo_s": 4.5, "arquivo": "ding.mp3"}],
        "loop": {"modo": "cauda_primeiro_frame", "cauda_s": 1.0},
        "creditos": {"texto": "créditos", "tempo_s": 2.0},
    }
    (tmp_path / "roteiro.json").write_text(
        json.dumps(roteiro, ensure_ascii=False), encoding="utf-8")
    _audio_real(tmp_path, 2.4)
    _sfx_real(tmp_path, "ding.mp3")
    from PIL import Image
    Image.new("RGB", (1080, 1920), color="blue").save(tmp_path / "a.png")
    out = tmp_path / "saida"
    # render() não valida schema - só CLI.valida_script() faz
    from motor.cli import main
    # CLI.main() returns int exit code (0=success, 2=error)
    assert main(["render", str(tmp_path / "roteiro.json"), "--largura", "1080", "--fps", "30"]) == 2