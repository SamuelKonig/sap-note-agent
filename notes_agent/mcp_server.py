"""Servidor MCP do agente de notas SAP, só em modo simulado.

    listar_roteiros   notas com roteiro e o que falta em cada uma
    ver_roteiro       passos, trechos da nota, verificações e pendências
    ensaiar_nota      roda o fluxo com telas simuladas e gera um Word marcado como ENSAIO

Não conecta em SAP: só o ExecutorSimulado é importado. Nenhuma ferramenta edita
roteiros ou assina a revisão, que é um ato humano (portão 1).

Uso (stdio):
    python -m notes_agent.mcp_server
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

import yaml
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from .executores import ExecutorSimulado
from .fluxo import executar
from .roteiro import Roteiro, RoteiroInvalido, carregar, o_que_falta

RAIZ = Path(__file__).resolve().parent.parent
AMBIENTE = ("sid", "mandante", "request")  # dados do cliente: ficam no computador

INSTRUCOES = """Roteiros de passos manuais de SAP Notes, SOMENTE SIMULADO: nada aqui conecta em SAP.

- Nunca diga que uma nota foi aplicada, avaliada ou verificada em um sistema. Um ensaio mostra só o fluxo.
- "O que falta" vem de `pendencias`. A revisão e os campos <CONFIRMAR> são do consultor: não os preencha,
  não assine por ele e não edite o arquivo do roteiro sem que ele peça.
- Valores que começam com "regra:" só são conhecidos lendo o sistema. Não os deduza.
- Datas de vigência, versão atual da nota e prazos não estão aqui: consulte a base da reforma tributária
  (tax-reform-rag). Se a versão da nota lá for maior que a do roteiro, avise que o roteiro precisa ser refeito.
- Só ensaie quando a pessoa pedir. Informe a pasta do documento gerado."""

Nota = Annotated[str, Field(pattern=r"^\d{7}$", description="número da SAP Note, 7 dígitos")]


class Catalogo:
    def __init__(self, pasta: Path):
        self.pasta = pasta

    def ler(self) -> tuple[dict[str, Roteiro], list[dict[str, str]]]:
        """(roteiros por número da nota, arquivos com problema)."""
        if not self.pasta.is_dir():
            raise ToolError(f"Pasta de roteiros não encontrada: {self.pasta}")
        roteiros: dict[str, Roteiro] = {}
        problemas = []
        for arquivo in sorted([*self.pasta.glob("*.yaml"), *self.pasta.glob("*.yml")]):
            try:
                r = carregar(arquivo)
            except (RoteiroInvalido, yaml.YAMLError, OSError, AttributeError, TypeError, ValueError) as e:
                problemas.append({"arquivo": arquivo.name, "erro": str(e)})
                continue
            if r.numero_nota in roteiros:
                outro = roteiros[r.numero_nota].origem.name
                problemas.append({"arquivo": arquivo.name, "erro": f"nota {r.numero_nota} já está em {outro}; ignorado"})
                continue
            roteiros[r.numero_nota] = r
        return roteiros, problemas

    def obter(self, nota: str) -> Roteiro:
        roteiros, _ = self.ler()
        if nota not in roteiros:
            raise ToolError(f"Não há roteiro válido da nota {nota}. Existem: {', '.join(roteiros) or 'nenhum'}.")
        return roteiros[nota]


def resumo(r: Roteiro) -> dict[str, Any]:
    return {
        "nota": r.numero_nota,
        "titulo": r.nota["titulo"],
        "versao_do_roteiro": r.nota.get("versao"),
        "componente": r.nota.get("componente", ""),
        "passos": len(r.passos),
        "revisado": r.revisado,
        "pendencias": o_que_falta(r),
    }


def detalhe(r: Roteiro) -> dict[str, Any]:
    return {
        **resumo(r),
        "fonte": r.nota.get("fonte", ""),
        "observacoes": r.nota.get("observacoes") or [],
        "ambiente": {k: "falta" if "<CONFIRMAR" in r.sistema[k] else "preenchido" for k in AMBIENTE},
        "avaliacao": r.avaliacao,
        "lista_de_passos": [
            {
                "id": p.id, "tipo": p.tipo, "acao": p.acao, "descricao": p.descricao, "transacao": p.transacao,
                "objeto": p.objeto, "caminho": p.caminho, "campos": p.campos, "trecho_da_nota": p.trecho_da_nota,
                "observacao": p.observacao,
                "verificacao": vars(p.verificacao) if p.verificacao else None,
            }
            for p in r.passos
        ],
    }


def criar_servidor(roteiros: Path, ensaios: Path) -> MCPServer:
    servidor = MCPServer("sap-note-agent", instructions=INSTRUCOES)
    catalogo = Catalogo(roteiros)
    leitura = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    grava_local = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)

    @servidor.tool(annotations=leitura)
    def listar_roteiros() -> dict[str, Any]:
        """Lista as SAP Notes que têm roteiro de passos manuais e o que falta em cada uma."""
        validos, problemas = catalogo.ler()
        return {"modo": "simulado", "roteiros": [resumo(r) for r in validos.values()], "arquivos_com_problema": problemas}

    @servidor.tool(annotations=leitura)
    def ver_roteiro(nota: Nota) -> dict[str, Any]:
        """Mostra o roteiro de uma SAP Note: passos, trechos da nota, verificações, pré-requisitos e pendências."""
        return {"modo": "simulado", **detalhe(catalogo.obter(nota))}

    @servidor.tool(annotations=grava_local)
    def ensaiar_nota(nota: Nota) -> dict[str, Any]:
        """Ensaia uma SAP Note SEM conectar em SAP: gera telas fictícias e um Word marcado como ENSAIO,
        numa pasta local. Aceita roteiro incompleto e lista o que falta. Não serve para aprovação."""
        r = catalogo.obter(nota)
        faltas = o_que_falta(r)
        for chave in AMBIENTE:
            if "<CONFIRMAR" in r.sistema[chave]:
                r.sistema[chave] = "SIMULADO"
        pasta = ensaios / f"ensaio_{nota}_{datetime.now():%Y%m%d_%H%M%S_%f}"
        try:
            pacote = executar(r, ExecutorSimulado(), pasta, executado_por="Ensaio pelo servidor MCP",
                              gerar_pdf=False, ensaio=True)
        except OSError as e:
            raise ToolError(f"Não foi possível gravar o ensaio em {pasta}: {e}") from e
        return {
            "modo": "simulado",
            "aviso": "Ensaio com telas fictícias. Nenhum sistema SAP foi lido ou alterado.",
            "nota": nota,
            "status": pacote["status"],
            "passos_ensaiados": [p.id for p in r.passos],
            "falta_para_executar_de_verdade": faltas,
            "pasta": str(pasta),
            "documento": pacote["documento"],
            "proximo_passo": pacote["proximo_passo"],
        }

    return servidor


def main() -> None:
    roteiros = Path(os.getenv("ROTEIROS_DIR") or RAIZ / "exemplos").expanduser()
    ensaios = Path(os.getenv("ENSAIOS_DIR") or RAIZ / "saida").expanduser()
    criar_servidor(roteiros, ensaios).run("stdio")


if __name__ == "__main__":
    main()
