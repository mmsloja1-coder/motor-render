from __future__ import annotations
from pathlib import Path

class ValidationError(ValueError):
    pass

REQUIRED_TOP = ("meta", "cenas", "narracao", "legendas", "sfx", "loop", "creditos")

def _need(condition: bool, message: str):
    if not condition:
        raise ValidationError(message)

def validate_script(data: dict, base_dir: Path | None = None) -> None:
    _need(isinstance(data, dict), "raiz: esperado objeto JSON")
    for key in REQUIRED_TOP:
        _need(key in data, f"{key}: campo obrigatório ausente")
    meta = data["meta"]
    _need(isinstance(meta, dict), "meta: esperado objeto")
    for key in ("titulo", "duracao_s", "plataforma", "formato", "fps"):
        _need(key in meta, f"meta.{key}: campo obrigatório ausente")
    _need(isinstance(meta["duracao_s"], (int, float)) and meta["duracao_s"] > 0,
          "meta.duracao_s: deve ser número positivo")
    _need(meta["formato"] == "1080x1920", "meta.formato: V1 exige 1080x1920")
    _need(meta["fps"] == 30, "meta.fps: V1 exige 30")
    _need(isinstance(data["cenas"], list) and len(data["cenas"]) > 0, "cenas: lista não vazia obrigatória")
    previous_end = 0.0
    duration = float(meta["duracao_s"])
    for i, scene in enumerate(data["cenas"]):
        prefix = f"cenas[{i}]"
        _need(isinstance(scene, dict), f"{prefix}: esperado objeto")
        for key in ("id", "inicio_s", "fim_s", "asset", "movimento"):
            _need(key in scene, f"{prefix}.{key}: campo obrigatório ausente")
        start, end = scene["inicio_s"], scene["fim_s"]
        _need(isinstance(start, (int, float)) and isinstance(end, (int, float)) and 0 <= start < end <= duration,
              f"{prefix}: intervalo inválido")
        _need(start >= previous_end, f"{prefix}.inicio_s: cenas fora de ordem ou sobrepostas")
        _need(isinstance(scene["movimento"], str) and scene["movimento"].strip(),
              f"{prefix}.movimento: movimento obrigatório")
        _need(isinstance(scene["asset"], str) and scene["asset"].strip(), f"{prefix}.asset: caminho inválido")
        if base_dir is not None:
            asset = Path(scene["asset"])
            if not asset.is_absolute():
                asset = base_dir / asset
            _need(asset.is_file(), f"{prefix}.asset: arquivo não encontrado: {asset}")
        previous_end = float(end)
    narration = data["narracao"]
    _need(isinstance(narration, dict), "narracao: esperado objeto")
    _need(isinstance(narration.get("texto"), str) and narration["texto"].strip(), "narracao.texto: texto obrigatório")
    _need(isinstance(narration.get("voz", "pt-BR"), str), "narracao.voz: esperado texto")
    _need(isinstance(data["legendas"], dict), "legendas: esperado objeto")
    _need(isinstance(data["sfx"], list), "sfx: esperado lista")
    for i, sfx in enumerate(data["sfx"]):
        _need(isinstance(sfx, dict) and "evento" in sfx and "tempo_s" in sfx and "arquivo" in sfx,
              f"sfx[{i}]: exige evento, tempo_s e arquivo")
        _need(0 <= float(sfx["tempo_s"]) < duration, f"sfx[{i}].tempo_s: fora da duração")
        if base_dir is not None:
            p = Path(sfx["arquivo"])
            if not p.is_absolute():
                p = base_dir / p
            _need(p.is_file(), f"sfx[{i}].arquivo: arquivo não encontrado: {p}")
    loop = data["loop"]
    _need(isinstance(loop, dict) and loop.get("modo") == "cauda_primeiro_frame",
          "loop.modo: V1 exige cauda_primeiro_frame")
    _need(isinstance(loop.get("cauda_s"), (int, float)) and loop["cauda_s"] > 0,
          "loop.cauda_s: deve ser positivo")
    credits = data["creditos"]
    _need(isinstance(credits, dict) and isinstance(credits.get("texto"), str) and "tempo_s" in credits,
          "creditos: exige texto e tempo_s")
    _need(0 <= float(credits["tempo_s"]) < duration, "creditos.tempo_s: fora da duração")
