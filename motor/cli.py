from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from .schema import validate_script, ValidationError
from .render import render


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="motor", description="Motor local de renderização")
    sub = parser.add_subparsers(dest="command", required=True)
    p_validate = sub.add_parser("validate", help="validar roteiro JSON")
    p_validate.add_argument("roteiro", type=Path)
    p_render = sub.add_parser("render", help="renderizar roteiro JSON")
    p_render.add_argument("roteiro", type=Path)
    p_render.add_argument("--largura", type=int, default=1080)
    p_render.add_argument("--fps", type=int, default=30)
    p_render.add_argument("--saida", type=Path, default=Path("."))
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        data = json.loads(args.roteiro.read_text(encoding="utf-8"))
        validate_script(data, base_dir=args.roteiro.resolve().parent)
        if args.command == "validate":
            print("VALIDAÇÃO BÁSICA: OK")
            return 0
        render(data, roteiro_path=args.roteiro, output_dir=args.saida,
               width=args.largura, fps=args.fps)
        return 0
    except (OSError, json.JSONDecodeError, ValidationError, RuntimeError, ValueError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
