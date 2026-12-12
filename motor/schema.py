"""Validação do contrato do roteiro JSON — Motor V1.

Regra geral: qualquer campo fora do contrato é ERRO (não aviso), porque a
especificação exige falha fechada. As mensagens apontam o caminho JSON do
problema, ex.: `cenas[0].movimento`.

Contrato (specs/ESPECIFICACAO.md, seção 2 + regras de retenção):

- `meta` fixo do V1: formato "1080x1920", fps 30, duração positiva.
- `cenas` ordenadas e contíguas a partir de 0s (nunca um segundo parado),
  cada uma com `movimento` reconhecido. `texto_tela` é opcional — o motor
  exibe o que vier no JSON e nunca inventa texto.
- `narracao.audio` + `narracao.palavras`: o motor recebe o ÁUDIO DA NARRAÇÃO
  (voz do autor, arquivo externo) e os TEMPOS MEDIDOS POR PALAVRA. Ele NÃO
  sintetiza voz — Edge-TTS sai do caminho de render. Os tempos de `palavras`
  alimentam as legendas ASS (Fase 2 reescreve este escopo). `voz`, `velocidade`
  e `engine` são campos-mortsos removidos do contrato.
- `sfx` referenciam arquivos existentes; `loop` é cauda_primeiro_frame
  (cópia congelada do primeiro frame anexada à cauda; o início nunca
  congela); `creditos` devem aparecer antes do ponto do loop.

Decisão documentada de duração (esclarecida aqui, implementada na Fase 5):
`meta.duracao_s` é a duração TOTAL da saída, cauda inclusa. O corpo animado
ocupa [0, duracao_s - cauda_s] e a cauda congelada ocupa os últimos
`cauda_s` segundos.

Movimentos reconhecidos: combinação de átomos separados por " + "
(ex.: "zoom_lento + varredura_de_luz"). Átomos V1:

- zoom_in / zoom_out / zoom_lento — zoom local sobre imagem estática
  (mecanismo de movimento, NÃO é alegação de animação semântica);
- pan_esquerda / pan_direita (aliases pan_left / pan_right);
- varredura_de_luz — banda de luz animada sobre a cena;
- parallax — camadas em velocidades diferentes (limitado a um único asset
  no V1; aproximado por velocidades diferenciadas de zoom/pan).

`static` é rejeitado de propósito: regra "Nunca um segundo parado" — cena
estática viola o contrato e falharia no QA de movimento (Fase 6).
"""
from __future__ import annotations

import re
from pathlib import Path

REQUIRED_TOP = ("meta", "cenas", "narracao", "legendas", "sfx", "loop", "creditos")

# Tolerância para comparação de tempos (JSON em segundos; evita artefato de
# ponto flutuante em 3.3 vs 0.2+3.1 etc.).
EPS = 1e-6

MOVIMENTO_ATOMOS = frozenset({
    "zoom_in", "zoom_out", "zoom_lento",
    "pan_esquerda", "pan_direita", "pan_left", "pan_right",
    "varredura_de_luz",
    "parallax",
    # V2: "nenhum" = sem movimento mecânico adicional; válido SÓ para
    # asset de vídeo animado (o clipe já se move). Imagem parada com
    # "nenhum" continua rejeitada na validação da cena.
    "nenhum",
})

# V2: asset de cena pode ser clipe de vídeo animado, não só imagem.
EXTENSOES_VIDEO = frozenset({".mp4", ".mov", ".webm", ".mkv"})


def asset_e_video(asset: object) -> bool:
    """True se o asset da cena é clipe de vídeo (pela extensão)."""
    return Path(str(asset)).suffix.lower() in EXTENSOES_VIDEO

_PLATFORMAS = frozenset({"reels", "shorts", "tiktok"})
_ESTILOS_LEGENDA = frozenset({"branco_com_contorno"})
_MODOS_LOOP = frozenset({"cauda_primeiro_frame"})
_COR_HEX = re.compile(r"^#?[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")

# Chaves aceitas por seção — contrato fechado: chave fora da lista é ERRO.
_META_KEYS = frozenset({"titulo", "duracao_s", "plataforma", "formato", "fps"})
_CENA_KEYS = frozenset({"id", "inicio_s", "fim_s", "asset", "movimento", "texto_tela"})
# `texto` é opcional (transcrição de referência); `voz`/`velocidade`/`engine`
# são campos-mortsos da base V0 e caem aqui pela rejeição de chave desconhecida.
_NARRACAO_KEYS = frozenset({"audio", "texto", "palavras"})
_PALAVRA_KEYS = frozenset({"palavra", "inicio_s", "fim_s"})
_LEGENDAS_KEYS = frozenset({"estilo", "palavra_ativa_cor", "posicao_y", "max_palavras_por_cartao"})
_SFX_KEYS = frozenset({"evento", "tempo_s", "arquivo"})
_LOOP_KEYS = frozenset({"modo", "cauda_s"})
_CREDITOS_KEYS = frozenset({"texto", "tempo_s"})


class ValidationError(ValueError):
    """Roteiro fora do contrato V1."""


def _need(conditional: bool, message: str) -> None:
    if not conditional:
        raise ValidationError(message)


def _is_number(value: object) -> bool:
    """Número real (exclui bool, que é subclasse de int em Python)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _rejeitar_desconhecidos(obj: dict, chaves: frozenset, prefixo: str) -> None:
    """Contrato fechado: qualquer chave fora do contrato é ERRO (não aviso)."""
    extras = sorted(set(obj) - chaves)
    _need(not extras,
          f"{prefixo}: campo(s) fora do contrato V1: {extras}. "
          f"Caminho válido: {sorted(chaves)}.")


def parse_movimento(movimento: object, prefixo: str = "cenas[i].movimento") -> list[str]:
    """Valida e devolve os átomos de movimento de uma cena.

    Formato: "áto1" ou "áto1 + áto2". Átomo desconhecido é erro, com a
    lista do que é aceito no V1.
    """
    _need(isinstance(movimento, str) and bool(movimento.strip()),
          f"{prefixo}: movimento obrigatório (string não vazia)")
    partes = [p.strip() for p in str(movimento).split("+")]
    if any(not p for p in partes):
        raise ValidationError(
            f"{prefixo}: formato inválido {movimento!r} — combine átomos com ' + ' "
            f"sem espaços vazios.")
    desconhecidos = sorted(set(partes) - MOVIMENTO_ATOMOS)
    if desconhecidos:
        raise ValidationError(
            f"{prefixo}: átomo(s) não reconhecido(s) no V1: {desconhecidos}. "
            f"Átomos válidos: {sorted(MOVIMENTO_ATOMOS)}.")
    if "nenhum" in partes and len(partes) > 1:
        raise ValidationError(
            f"{prefixo}: 'nenhum' não combina com outros átomos — "
            "use 'nenhum' sozinho (clipe) ou os átomos de movimento.")
    return partes


def _arquivo_referenciado(caminho: str, base_dir: Path | None, prefixo: str) -> None:
    """Checa existência de arquivo referenciado no roteiro (quando base_dir dado)."""
    if base_dir is None or not caminho:
        return
    alvo = Path(caminho)
    alvo = alvo if alvo.is_absolute() else base_dir / alvo
    _need(alvo.is_file(), f"{prefixo}: arquivo não encontrado: {alvo}")


def ponto_do_loop(data: dict) -> float:
    """Instante em que a cauda congelada começa: duracao_s - cauda_s."""
    return float(data["meta"]["duracao_s"]) - float(data["loop"]["cauda_s"])


def validate_script(data: dict, base_dir: Path | None = None) -> None:
    """Valida o roteiro completo contra o contrato V1.

    `base_dir` habilita a checagem de arquivos referenciados (assets, sfx).
    """
    _need(isinstance(data, dict), "raiz: esperado objeto JSON")
    for key in REQUIRED_TOP:
        _need(key in data, f"{key}: campo obrigatório ausente")
    extras = sorted(set(data) - set(REQUIRED_TOP))
    _need(not extras,
          f"raiz: campo(s) fora do contrato V1: {extras}. "
          f"Campos válidos: {sorted(REQUIRED_TOP)}.")

    # ---------- meta
    meta = data["meta"]
    _need(isinstance(meta, dict), "meta: esperado objeto")
    _rejeitar_desconhecidos(meta, _META_KEYS, "meta")
    for key in ("titulo", "duracao_s", "plataforma", "formato", "fps"):
        _need(key in meta, f"meta.{key}: campo obrigatório ausente")
    _need(isinstance(meta["titulo"], str) and meta["titulo"].strip(),
          "meta.titulo: texto obrigatório")
    _need(_is_number(meta["duracao_s"]) and meta["duracao_s"] > 0,
          "meta.duracao_s: deve ser número positivo")
    duracao = float(meta["duracao_s"])
    _need(meta["formato"] == "1080x1920", 'meta.formato: V1 exige "1080x1920"')
    _need(_is_number(meta["fps"]) and meta["fps"] == 30, "meta.fps: V1 exige 30")
    _need(meta["plataforma"] in _PLATFORMAS,
          f"meta.plataforma: não reconhecida: {meta['plataforma']!r} "
          f"(V1: {sorted(_PLATFORMAS)})")

    # ---------- loop (necessário para o corpo: duracao_s inclui a cauda)
    loop = data["loop"]
    _need(isinstance(loop, dict), "loop: esperado objeto")
    _rejeitar_desconhecidos(loop, _LOOP_KEYS, "loop")
    _need(loop.get("modo") in _MODOS_LOOP,
          f"loop.modo: V1 exige 'cauda_primeiro_frame' (obtido: {loop.get('modo')!r})")
    _need(_is_number(loop.get("cauda_s")) and loop["cauda_s"] > 0,
          "loop.cauda_s: deve ser número positivo")
    _need(float(loop["cauda_s"]) < duracao,
          "loop.cauda_s: deve ser menor que meta.duracao_s "
          "(a cauda é parte da duração total)")
    corpo = ponto_do_loop(data)  # = duracao_s - cauda_s

    # ---------- cenas (ordenadas, contíguas a partir de 0, dentro do corpo)
    cenas = data["cenas"]
    _need(isinstance(cenas, list) and len(cenas) > 0,
          "cenas: lista não vazia obrigatória")
    ids: set[str] = set()
    cursor = 0.0
    for i, cena in enumerate(cenas):
        p = f"cenas[{i}]"
        _need(isinstance(cena, dict), f"{p}: esperado objeto")
        _rejeitar_desconhecidos(cena, _CENA_KEYS, f"{p}")
        for key in ("id", "inicio_s", "fim_s", "asset", "movimento"):
            _need(key in cena, f"{p}.{key}: campo obrigatório ausente")
        _need(isinstance(cena["id"], str) and cena["id"].strip(),
              f"{p}.id: texto obrigatório")
        _need(cena["id"] not in ids, f"{p}.id: id duplicado: {cena['id']!r}")
        ids.add(cena["id"])
        start, end = cena["inicio_s"], cena["fim_s"]
        _need(_is_number(start) and _is_number(end),
              f"{p}.inicio_s/fim_s: devem ser números")
        _need(start >= -EPS, f"{p}.inicio_s: deve ser >= 0")
        _need(end > start, f"{p}.fim_s: deve ser maior que inicio_s")
        _need(abs(start - cursor) <= EPS,
              f"{p}.inicio_s: cenas devem ser contíguas e ordenadas a partir de 0s "
              f"(esperado {cursor}, obtido {start})")
        _need(end <= corpo + EPS,
              f"{p}.fim_s: excede o corpo animado ({corpo}s = duracao_s - cauda_s; "
              f"a cauda é o primeiro frame congelado)")
        cursor = float(end)
        atomos = parse_movimento(cena["movimento"], f"{p}.movimento")
        _need(isinstance(cena["asset"], str) and cena["asset"].strip(),
              f"{p}.asset: caminho obrigatório")
        _need(atomos != ["nenhum"] or asset_e_video(cena["asset"]),
              f"{p}.movimento: 'nenhum' só é válido para asset de vídeo "
              f"animado {sorted(EXTENSOES_VIDEO)} — imagem parada exige "
              "movimento mecânico (nunca um segundo parado)")
        _arquivo_referenciado(cena["asset"], base_dir, f"{p}.asset")
        if "texto_tela" in cena:
            _need(isinstance(cena["texto_tela"], str),
                  f"{p}.texto_tela: esperado string (o motor não inventa texto)")

    # ---------- narracao (áudio externo + tempos medidos; o motor NÃO gera voz)
    narr = data["narracao"]
    _need(isinstance(narr, dict), "narracao: esperado objeto")
    _rejeitar_desconhecidos(narr, _NARRACAO_KEYS, "narracao")
    _need(isinstance(narr.get("audio"), str) and narr["audio"].strip(),
          "narracao.audio: caminho do áudio de narração obrigatório (o motor não "
          "sintetiza voz; o áudio chega pronto)")
    _arquivo_referenciado(narr["audio"], base_dir, "narracao.audio")
    if "texto" in narr:
        _need(isinstance(narr["texto"], str),
              "narracao.texto: esperado string (referencial; nunca sintetizado)")
    palavras = narr.get("palavras")
    _need(isinstance(palavras, list) and len(palavras) > 0,
          "narracao.palavras: lista não vazia obrigatória — tempos medidos por "
          "palavra são a base da sincronização das legendas")
    fim_anterior = 0.0
    for j, pal in enumerate(palavras):
        q = f"narracao.palavras[{j}]"
        _need(isinstance(pal, dict), f"{q}: esperado objeto")
        _rejeitar_desconhecidos(pal, _PALAVRA_KEYS, q)
        _need(isinstance(pal.get("palavra"), str) and pal["palavra"].strip(),
              f"{q}.palavra: texto obrigatório")
        s, e = pal.get("inicio_s"), pal.get("fim_s")
        _need(_is_number(s) and _is_number(e),
              f"{q}.inicio_s/fim_s: devem ser números (segundos)")
        _need(s >= -EPS, f"{q}.inicio_s: deve ser >= 0")
        _need(e > s, f"{q}.fim_s: deve ser maior que inicio_s")
        _need(e <= corpo + EPS,
              f"{q}.fim_s: excede o corpo animado ({corpo}s) — a narração termina "
              f"antes da cauda congelada")
        _need(s >= fim_anterior - EPS,
              f"{q}.inicio_s: palavras devem ser ordenadas e sem sobreposição "
              f"(a anterior termina em {fim_anterior})")
        fim_anterior = float(e)

    # ---------- legendas
    leg = data["legendas"]
    _need(isinstance(leg, dict), "legendas: esperado objeto")
    _rejeitar_desconhecidos(leg, _LEGENDAS_KEYS, "legendas")
    estilo = leg.get("estilo", "branco_com_contorno")
    _need(estilo in _ESTILOS_LEGENDA,
          f"legendas.estilo: estilo não reconhecido: {estilo!r} "
          f"(V1: {sorted(_ESTILOS_LEGENDA)})")
    if "palavra_ativa_cor" in leg:
        _need(bool(_COR_HEX.match(str(leg["palavra_ativa_cor"]))),
              "legendas.palavra_ativa_cor: use cor hex (#RRGGBB; padrão #FFD400)")
    if "posicao_y" in leg:
        _need(isinstance(leg["posicao_y"], str) and leg["posicao_y"].strip(),
              "legendas.posicao_y: esperado texto (V1: faixa fixa de 35-60% do topo)")
    m = leg.get("max_palavras_por_cartao", 4)
    _need(isinstance(m, int) and not isinstance(m, bool) and 2 <= m <= 4,
          "legendas.max_palavras_por_cartao: deve ser inteiro de 2 a 4")

    # ---------- sfx
    sfx = data["sfx"]
    _need(isinstance(sfx, list), "sfx: esperado lista")
    for j, evento in enumerate(sfx):
        q = f"sfx[{j}]"
        _need(isinstance(evento, dict), f"{q}: esperado objeto")
        _rejeitar_desconhecidos(evento, _SFX_KEYS, q)
        for key in ("evento", "tempo_s", "arquivo"):
            _need(key in evento, f"{q}.{key}: campo obrigatório ausente")
        _need(isinstance(evento["evento"], str) and evento["evento"].strip(),
              f"{q}.evento: texto obrigatório")
        _need(_is_number(evento["tempo_s"]) and 0 <= evento["tempo_s"] < corpo + EPS,
              f"{q}.tempo_s: deve estar em [0, {corpo}) — eventos ocorrem no corpo "
              f"animado, não na cauda congelada")
        _need(isinstance(evento["arquivo"], str) and evento["arquivo"].strip(),
              f"{q}.arquivo: caminho obrigatório")
        _arquivo_referenciado(evento["arquivo"], base_dir, f"{q}.arquivo")

    # ---------- creditos (visíveis antes do ponto do loop)
    cred = data["creditos"]
    _need(isinstance(cred, dict), "creditos: esperado objeto")
    _rejeitar_desconhecidos(cred, _CREDITOS_KEYS, "creditos")
    _need(isinstance(cred.get("texto"), str) and cred["texto"].strip(),
          "creditos.texto: texto obrigatório")
    _need(_is_number(cred.get("tempo_s")) and 0 <= cred["tempo_s"],
          "creditos.tempo_s: deve ser número >= 0")
    _need(cred["tempo_s"] < corpo - EPS,
          f"creditos.tempo_s: os créditos devem ser visíveis antes do ponto do loop "
          f"({corpo}s, início da cauda). Obtido: {cred['tempo_s']}")


def carregar_roteiro(caminho: Path | str, checar_arquivos: bool = True) -> dict:
    """Lê e valida um roteiro a partir do caminho.

    `checar_arquivos=False` valida só a estrutura (útil para testes sem assets).
    """
    import json
    path = Path(caminho).expanduser().resolve()
    _need(path.is_file(), f"raiz: roteiro não encontrado: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError(
            f"raiz: JSON inválido em {path} (linha {exc.lineno}): {exc.msg}") from exc
    base_dir = path.parent if checar_arquivos else None
    validate_script(data, base_dir=base_dir)
    return data
