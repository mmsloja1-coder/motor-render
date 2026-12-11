"""Testes do fluxo da Fase 2 (reescopada): áudio externo + tempos → SRT/ASS."""
import json
from pathlib import Path

import pytest
from motor.render import duracao_audio, render, verificar_alinhamento


def roteiro_valido(duracao: float = 3.0, cauda: float = 1.0,
                   fim_ultima_palavra: float = 2.0) -> dict:
    corpo = duracao - cauda
    return {
        "meta": {"titulo": "T", "duracao_s": duracao, "plataforma": "reels",
                 "formato": "1080x1920", "fps": 30},
        "cenas": [
            {"id": "a", "inicio_s": 0, "fim_s": corpo, "asset": "a.png",
             "movimento": "zoom_lento"},
        ],
        "narracao": {"audio": "nar.mp3", "palavras": [
            {"palavra": "um", "inicio_s": 0.1, "fim_s": 0.5},
            {"palavra": "dois", "inicio_s": 0.6, "fim_s": fim_ultima_palavra},
        ]},
        "legendas": {"max_palavras_por_cartao": 4},
        "sfx": [],
        "loop": {"modo": "cauda_primeiro_frame", "cauda_s": cauda},
        "creditos": {"texto": "créditos", "tempo_s": 0.2},
    }


def _audio_real(tmp_path: Path, segundos: float) -> None:
    from motor.ffmpeg import require_binary, run
    ffmpeg = require_binary("ffmpeg")
    run([ffmpeg, "-y", "-f", "lavfi", "-i",
         f"anullsrc=r=44100:cl=mono:d={segundos:.3f}",
         "-codec:a", "libmp3lame", "-qscale:a", "9",
         str(tmp_path / "nar.mp3")])


def test_duracao_audio_medida(tmp_path: Path):
    _audio_real(tmp_path, 1.5)
    dur = duracao_audio(tmp_path / "nar.mp3")
    assert 1.4 < dur < 1.7


def test_fluxo_fase_2_gera_legendas_e_relatorio(tmp_path: Path):
    roteiro = roteiro_valido(duracao=4.0, cauda=1.0, fim_ultima_palavra=2.0)
    (tmp_path / "roteiro.json").write_text(
        json.dumps(roteiro, ensure_ascii=False), encoding="utf-8")
    _audio_real(tmp_path, 2.4)  # corpo 3,0 s; áudio 2,4 s termina após a última
    # criar asset real para o teste não falhar na leitura de arquivo
    from PIL import Image
    Image.new("RGB", (1080, 1920), color="blue").save(tmp_path / "a.png")
    out = tmp_path / "saida"
    with pytest.raises(RuntimeError, match="Fases 5-6 concluídas"):
        render(roteiro, roteiro_path=tmp_path / "roteiro.json",
               output_dir=out, width=1080, fps=30)
    assert (out / "saida.srt").is_file()
    assert (out / "saida.ass").is_file()
    rel = json.loads((out / "saida-relatorio.json").read_text(encoding="utf-8"))
    assert rel["status"] == "incomplete"
    items = {c["item"]: c for c in rel["verificacoes"]}
    assert items["narracao_audio"]["status"] == "passed"
    assert items["narracao_audio"]["duracao_medida_s"] > 0
    assert items["render_video"]["status"] == "not_implemented"


def test_falha_quando_audio_excede_corpo(tmp_path: Path):
    roteiro = roteiro_valido(duracao=3.0, cauda=1.0, fim_ultima_palavra=2.0)
    (tmp_path / "roteiro.json").write_text(
        json.dumps(roteiro, ensure_ascii=False), encoding="utf-8")
    _audio_real(tmp_path, 3.5)  # 3,5 s > corpo 2,0 s → diagnóstico claro
    with pytest.raises(ValueError, match="excede o corpo animado"):
        render(roteiro, roteiro_path=tmp_path / "roteiro.json",
               output_dir=tmp_path / "saida", width=1080, fps=30)


def test_falha_quando_palavra_excede_audio_medido(tmp_path: Path):
    roteiro = roteiro_valido(duracao=5.0, cauda=1.0, fim_ultima_palavra=2.5)
    (tmp_path / "roteiro.json").write_text(
        json.dumps(roteiro, ensure_ascii=False), encoding="utf-8")
    _audio_real(tmp_path, 1.5)  # áudio de 1,5 s; palavra termina em 2,5 s
    with pytest.raises(ValueError, match="termina em"):
        render(roteiro, roteiro_path=tmp_path / "roteiro.json",
               output_dir=tmp_path / "saida", width=1080, fps=30)


def test_verificar_alinhamento_limite_100ms():
    palavras = [{"palavra": "a", "inicio_s": 0, "fim_s": 0.2}]
    # áudio de 0,10s: offset exato de 100 ms → dentro da tolerância
    assert verificar_alinhamento(palavras, 0.10, 5.0)["ok"]
    # áudio de 0,05s: a palavra termina 150 ms depois do fim do áudio → falha
    assert not verificar_alinhamento(palavras, 0.05, 5.0)["ok"]
