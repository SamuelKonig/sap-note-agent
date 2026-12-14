"""Linha de comando.

Exemplo:
    python -m notes_agent exemplos/nota_exemplo.yaml --simulado --saida saida/ --revisado-por "Nome"
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .executores import ExecutorSapGui, ExecutorSimulado
from .fluxo import RoteiroNaoRevisado, executar
from .roteiro import RoteiroInvalido, carregar


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="notes_agent", description=__doc__.splitlines()[0])
    ap.add_argument("roteiro", type=Path, help="arquivo YAML do roteiro da nota")
    ap.add_argument("--saida", type=Path, default=Path("saida"), help="pasta de saída")
    ap.add_argument("--simulado", action="store_true", help="não toca em SAP; gera telas de exemplo")
    ap.add_argument("--falhar-em", help="(simulado) id de passo que deve falhar")
    ap.add_argument("--revisado-por", help="assina a revisão do roteiro nesta execução")
    ap.add_argument("--executado-por", help="nome do consultor que executa")
    ap.add_argument("--sem-pdf", action="store_true", help="gera só o Word")
    args = ap.parse_args(argv)

    try:
        roteiro = carregar(args.roteiro)
    except (RoteiroInvalido, OSError) as e:
        print(f"Roteiro inválido: {e}", file=sys.stderr)
        return 2

    if args.revisado_por:
        roteiro.revisao["revisado_por"] = args.revisado_por
        roteiro.revisao.setdefault("data", date.today().isoformat())
        if not roteiro.revisao["data"]:
            roteiro.revisao["data"] = date.today().isoformat()

    executor = ExecutorSimulado(falhar_em=args.falhar_em) if args.simulado else ExecutorSapGui()

    try:
        pacote = executar(
            roteiro, executor, args.saida, executado_por=args.executado_por, gerar_pdf=not args.sem_pdf
        )
    except RoteiroNaoRevisado as e:
        print(str(e), file=sys.stderr)
        return 3

    print(f"Status: {pacote['status']}")
    print(f"Documento: {args.saida / pacote['documento']}")
    print(f"SHA-256: {pacote['documento_sha256']}")
    for p in pacote["pendencias"]:
        print(f"Pendência: {p}")
    return 0 if pacote["status"] == "aguardando_aprovacao" else 1


if __name__ == "__main__":
    raise SystemExit(main())
