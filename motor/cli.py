"""Interface de linha de comando."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from .qa import analisar_video
from .render import renderizar
from .schema import carregar_roteiro
from .utils import MotorError

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="motor", description="Motor de renderização de vídeos com Python + FFmpeg")
    sub = parser.add_subparsers(dest="comando", required=True)
    p_render = sub.add_parser("render", help="Renderiza um roteiro JSON")
    p_render.add_argument("roteiro")
    p_render.add_argument("--output", "-o")
    p_validate = sub.add_parser("validate", help="Valida um roteiro JSON")
    p_validate.add_argument("roteiro")
    p_qa = sub.add_parser("qa", help="Executa QA técnico de um MP4")
    p_qa.add_argument("video")
    args = parser.parse_args(argv)
    try:
        if args.comando == "validate":
            data, _ = carregar_roteiro(args.roteiro)
            print(f"OK: roteiro válido com {len(data['cenas'])} cena(s).")
        elif args.comando == "render":
            result = renderizar(args.roteiro, args.output)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            result = analisar_video(args.video)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["aprovado"] else 2
        return 0
    except (MotorError, ValueError, OSError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
