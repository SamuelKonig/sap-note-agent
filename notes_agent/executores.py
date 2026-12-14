"""Executores: quem de fato mexe (ou finge mexer) no SAP.

- ExecutorSimulado: não toca em nenhum sistema. Gera telas de exemplo
  marcadas como SIMULADO, para testar o fluxo e o documento.
- ExecutorSapGui: vai falar com o SAP GUI MCP (kts982/mcp-sap-gui) e com o
  ADT somente leitura. Fica para o piloto em DEV (passos 3 e 4 do plano).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Protocol

from PIL import Image, ImageDraw, ImageFont

from .roteiro import Passo, Roteiro


@dataclass
class Avaliacao:
    decisao: str  # "aplicável", "já implementada" ou "não aplicável"
    motivo: str
    detalhes: dict[str, str] = field(default_factory=dict)


@dataclass
class ResultadoPasso:
    passo_id: str
    ok: bool
    mensagem: str
    print_antes: Path | None
    print_depois: Path | None
    inicio: datetime
    fim: datetime


@dataclass
class ResultadoVerificacao:
    passo_id: str
    ok: bool
    lido: dict[str, str]
    divergencias: list[str]


class Executor(Protocol):
    nome: str

    def avaliar(self, roteiro: Roteiro) -> Avaliacao: ...

    def executar_passo(self, roteiro: Roteiro, passo: Passo, pasta: Path) -> ResultadoPasso: ...

    def verificar(self, roteiro: Roteiro, passo: Passo) -> ResultadoVerificacao: ...


# --------------------------------------------------------------------------- simulado


def _fonte(tamanho: int) -> ImageFont.ImageFont:
    for nome in ("DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(nome, tamanho)
        except OSError:
            continue
    return ImageFont.load_default()


def _tela(destino: Path, titulo: str, linhas: list[tuple[str, str]], rodape: str, erro: bool) -> Path:
    """Desenha uma tela parecida com o SAP GUI, com a marca SIMULADO."""
    img = Image.new("RGB", (960, 540), (236, 240, 244))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 960, 44], fill=(53, 74, 95))
    d.text((16, 12), titulo, font=_fonte(18), fill="white")
    y = 80
    for rotulo, valor in linhas:
        d.text((40, y + 6), rotulo, font=_fonte(15), fill=(40, 40, 40))
        d.rectangle([300, y, 700, y + 30], fill="white", outline=(150, 160, 170))
        d.text((310, y + 6), valor, font=_fonte(15), fill=(0, 0, 0))
        y += 46
    cor = (190, 40, 40) if erro else (30, 120, 60)
    d.rectangle([0, 500, 960, 540], fill=(222, 226, 230))
    d.text((16, 510), rodape, font=_fonte(15), fill=cor)
    d.text((700, 220), "SIMULADO", font=_fonte(48), fill=(200, 205, 212))
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino)
    return destino


class ExecutorSimulado:
    """Finge executar cada passo. Útil para testar o fluxo sem SAP.

    falhar_em: id de um passo que deve terminar com erro, para testar
    o caminho de exceção.
    """

    nome = "simulado"

    def __init__(self, falhar_em: str | None = None) -> None:
        self.falhar_em = falhar_em
        self._gravado: dict[str, dict[str, str]] = {}

    def avaliar(self, roteiro: Roteiro) -> Avaliacao:
        return Avaliacao(
            decisao="aplicável",
            motivo="Simulação: release e status da nota assumidos compatíveis.",
            detalhes={
                "Sistema": f"{roteiro.sistema['sid']}/{roteiro.sistema['mandante']}",
                "Release mínimo da nota": str(roteiro.avaliacao.get("release_minimo", "-")),
                "Release do sistema": "(simulado)",
                "Status no SNOTE": "não implementada (simulado)",
            },
        )

    def executar_passo(self, roteiro: Roteiro, passo: Passo, pasta: Path) -> ResultadoPasso:
        inicio = datetime.now()
        titulo = f"{passo.transacao}  {passo.objeto or ' > '.join(passo.caminho)}"
        antes = _tela(
            pasta / f"{passo.id}_antes.png",
            titulo,
            [(campo, "") for campo in passo.campos],
            "Pronto",
            erro=False,
        )
        if passo.id == self.falhar_em:
            mensagem = "E: Entrada bloqueada por outro usuário (simulado)"
            depois = _tela(
                pasta / f"{passo.id}_depois.png", titulo, list(passo.campos.items()), mensagem, erro=True
            )
            return ResultadoPasso(passo.id, False, mensagem, antes, depois, inicio, datetime.now())

        mensagem = f"S: Dados gravados na request {roteiro.request} (simulado)"
        depois = _tela(
            pasta / f"{passo.id}_depois.png", titulo, list(passo.campos.items()), mensagem, erro=False
        )
        if passo.verificacao:
            self._gravado[passo.id] = dict(passo.verificacao.esperado)
        return ResultadoPasso(passo.id, True, mensagem, antes, depois, inicio, datetime.now())

    def verificar(self, roteiro: Roteiro, passo: Passo) -> ResultadoVerificacao:
        if not passo.verificacao:
            return ResultadoVerificacao(passo.id, True, {}, ["Passo sem critério de verificação"])
        if not passo.verificacao.deve_existir:
            return ResultadoVerificacao(passo.id, True, {"registro": "não encontrado (simulado)"}, [])
        lido = self._gravado.get(passo.id, {})
        divergencias = [
            f"{campo}: esperado '{valor}', lido '{lido.get(campo, '(vazio)')}'"
            for campo, valor in passo.verificacao.esperado.items()
            if lido.get(campo) != valor
        ]
        return ResultadoVerificacao(passo.id, not divergencias, lido, divergencias)


# --------------------------------------------------------------------------- real


class ExecutorSapGui:
    """Executor real, via SAP GUI MCP e ADT somente leitura. Ainda não implementado.

    Plano: o agente Claude (Claude Agent SDK) recebe o passo, usa as tools do
    SAP GUI MCP para navegar, preencher e tirar os prints, e lê as tabelas via
    ADT para a verificação. Toda gravação passa pela confirmação do próprio
    SAP GUI MCP.
    """

    nome = "sap-gui"

    def __init__(self, *_, **__) -> None:
        raise NotImplementedError(
            "O executor real entra no piloto em DEV. Use --simulado por enquanto."
        )
