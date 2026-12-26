"""Roteiro: os passos manuais de uma nota SAP em formato estruturado.

O roteiro é o contrato entre o que a nota pede e o que o agente executa.
Ele é escrito (pelo agente ou pelo consultor), revisado por uma pessoa e só
então executado.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

TIPOS_SUPORTADOS = {"sm30", "spro", "se91", "report"}
ACOES = {"incluir", "alterar", "excluir"}


class RoteiroInvalido(ValueError):
    """O arquivo de roteiro não segue o formato esperado."""


@dataclass
class Verificacao:
    tabela: str
    chave: dict[str, str]
    esperado: dict[str, str]
    deve_existir: bool = True


@dataclass
class Passo:
    id: str
    tipo: str
    descricao: str
    transacao: str
    trecho_da_nota: str
    campos: dict[str, str]
    verificacao: Verificacao | None = None
    objeto: str | None = None
    caminho: list[str] = field(default_factory=list)
    acao: str = "incluir"
    observacao: str = ""


@dataclass
class Roteiro:
    nota: dict[str, Any]
    sistema: dict[str, str]
    avaliacao: dict[str, Any]
    revisao: dict[str, str]
    passos: list[Passo]
    origem: Path | None = None
    a_confirmar: int = 0  # quantos marcadores <CONFIRMAR> ainda há no arquivo

    @property
    def numero_nota(self) -> str:
        return str(self.nota["numero"])

    @property
    def request(self) -> str:
        return str(self.sistema["request"])

    @property
    def revisado(self) -> bool:
        return bool(str(self.revisao.get("revisado_por", "")).strip())


def _exigir(dados: dict, chave: str, onde: str) -> Any:
    if chave not in dados or dados[chave] in (None, ""):
        raise RoteiroInvalido(f"{onde}: campo obrigatório '{chave}' ausente")
    return dados[chave]


def _texto(valores: dict | None) -> dict[str, str]:
    return {str(k): str(v) for k, v in (valores or {}).items()}


def campos_a_confirmar(valor: Any, onde: str = "") -> list[str]:
    """Onde ainda há <CONFIRMAR>, por exemplo ["sistema.sid", "passos.P1.campos.MWSKZ"]."""
    if isinstance(valor, dict):
        itens = list(valor.items())
    elif isinstance(valor, list):
        itens = [(v.get("id", i) if isinstance(v, dict) else i, v) for i, v in enumerate(valor, start=1)]
    else:
        return [onde] if "<CONFIRMAR" in str(valor) else []
    return [c for k, v in itens for c in campos_a_confirmar(v, f"{onde}.{k}" if onde else str(k))]


def o_que_falta(r: "Roteiro") -> list[str]:
    """O que ainda impede a execução de verdade, lido do arquivo do roteiro."""
    dados = yaml.safe_load(r.origem.read_text(encoding="utf-8"))
    faltas = [f"Preencher {c}" for c in campos_a_confirmar(dados)]
    if not r.revisado:
        faltas.append("Revisão do consultor (revisao.revisado_por)")
    faltas += [f"{p.id} sem critério de verificação" for p in r.passos if p.verificacao is None]
    return faltas


def carregar(caminho: str | Path) -> Roteiro:
    caminho = Path(caminho)
    texto = caminho.read_text(encoding="utf-8")
    dados = yaml.safe_load(texto) or {}

    nota = _exigir(dados, "nota", "roteiro")
    _exigir(nota, "numero", "nota")
    _exigir(nota, "titulo", "nota")

    sistema = _texto(_exigir(dados, "sistema", "roteiro"))
    for chave in ("sid", "mandante", "request"):
        _exigir(sistema, chave, "sistema")

    passos: list[Passo] = []
    ids: set[str] = set()
    for i, bruto in enumerate(_exigir(dados, "passos", "roteiro"), start=1):
        onde = f"passo {i}"
        pid = str(_exigir(bruto, "id", onde))
        if pid in ids:
            raise RoteiroInvalido(f"{onde}: id '{pid}' repetido")
        ids.add(pid)
        tipo = str(_exigir(bruto, "tipo", onde)).lower()
        if tipo not in TIPOS_SUPORTADOS:
            raise RoteiroInvalido(
                f"{onde}: tipo '{tipo}' não suportado no MVP "
                f"(aceitos: {', '.join(sorted(TIPOS_SUPORTADOS))})"
            )
        acao = str(bruto.get("acao", "incluir")).lower()
        if acao not in ACOES:
            raise RoteiroInvalido(f"{onde}: ação '{acao}' inválida (aceitas: {', '.join(sorted(ACOES))})")
        ver = bruto.get("verificacao")
        passos.append(
            Passo(
                id=pid,
                tipo=tipo,
                descricao=str(_exigir(bruto, "descricao", onde)),
                transacao=str(_exigir(bruto, "transacao", onde)),
                trecho_da_nota=str(_exigir(bruto, "trecho_da_nota", onde)),
                campos=_texto(_exigir(bruto, "campos", onde)),
                verificacao=Verificacao(
                    tabela=str(_exigir(ver, "tabela", f"{onde}.verificacao")),
                    chave=_texto(ver.get("chave")),
                    esperado=_texto(ver.get("esperado")),
                    deve_existir=bool(ver.get("deve_existir", True)),
                )
                if ver
                else None,
                objeto=bruto.get("objeto"),
                caminho=[str(c) for c in bruto.get("caminho", [])],
                acao=acao,
                observacao=str(bruto.get("observacao", "")),
            )
        )

    return Roteiro(
        nota=nota,
        sistema=sistema,
        avaliacao=dados.get("avaliacao") or {},
        revisao=_texto(dados.get("revisao")),
        passos=passos,
        origem=caminho,
        a_confirmar=sum(
            linha.split("#", 1)[0].count("<CONFIRMAR") for linha in texto.splitlines()
        ),
    )
