"""Fluxo completo: avaliar, executar, verificar, documentar e preparar a aprovação."""

from __future__ import annotations

import getpass
import hashlib
import json
import re
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .documento import Execucao, converter_pdf, gerar_docx
from .executores import Executor
from .roteiro import Roteiro, o_que_falta


class RoteiroNaoRevisado(RuntimeError):
    """Portão 1: o roteiro precisa de revisão humana antes de qualquer execução."""


class Auditoria:
    """Log de auditoria em JSON Lines: uma linha por ação do agente."""

    def __init__(self, arquivo: Path) -> None:
        self.arquivo = arquivo
        arquivo.parent.mkdir(parents=True, exist_ok=True)

    def registrar(self, evento: str, **dados: object) -> None:
        linha = {"quando": datetime.now().isoformat(timespec="seconds"), "evento": evento, **dados}
        with self.arquivo.open("a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False, default=str) + "\n")


def sha256(arquivo: Path) -> str:
    h = hashlib.sha256()
    with arquivo.open("rb") as f:
        for bloco in iter(lambda: f.read(65536), b""):
            h.update(bloco)
    return h.hexdigest()


def executar(
    roteiro: Roteiro,
    executor: Executor,
    saida: Path,
    executado_por: str | None = None,
    gerar_pdf: bool = True,
    ensaio: bool = False,
) -> dict:
    """Roda o fluxo e devolve o pacote de aprovação (também salvo em JSON).

    ensaio: roda um roteiro ainda sem revisão ou com campos a confirmar, só com o
    executor simulado. O resultado diz o que falta e não serve para aprovação.
    """
    if ensaio and executor.nome != "simulado":
        raise ValueError("O ensaio só existe com o executor simulado.")
    executado_por = executado_por or getpass.getuser()
    saida.mkdir(parents=True, exist_ok=True)
    log = Auditoria(saida / "auditoria.jsonl")
    inicio = datetime.now()
    log.registrar("inicio", nota=roteiro.numero_nota, request=roteiro.request, executor=executor.nome, ensaio=ensaio)

    if not roteiro.revisado and not ensaio:
        log.registrar("bloqueado", motivo="roteiro sem revisão")
        raise RoteiroNaoRevisado(
            "O roteiro não tem 'revisao.revisado_por'. Revise os passos e assine antes de executar."
        )

    if roteiro.a_confirmar and not ensaio:
        log.registrar("bloqueado", motivo=f"{roteiro.a_confirmar} campos <CONFIRMAR>")
        raise RoteiroNaoRevisado(
            f"O roteiro ainda tem {roteiro.a_confirmar} campos <CONFIRMAR>. "
            "Preencha com o texto oficial da nota antes de executar."
        )

    avaliacao = executor.avaliar(roteiro)
    log.registrar("avaliacao", decisao=avaliacao.decisao, motivo=avaliacao.motivo)

    resultados, verificacoes = [], []
    pendencias = [f"Falta: {f}" for f in o_que_falta(roteiro)] if ensaio else []
    if avaliacao.decisao != "aplicável":
        pendencias.append(f"Execução não iniciada: nota {avaliacao.decisao}. {avaliacao.motivo}")
    else:
        prints = saida / "prints"
        for passo in roteiro.passos:
            res = executor.executar_passo(roteiro, passo, prints)
            resultados.append(res)
            log.registrar("passo", passo=passo.id, ok=res.ok, mensagem=res.mensagem)
            if not res.ok:
                pendencias.append(f"{passo.id} parou com erro: {res.mensagem}")
                restantes = [p.id for p in roteiro.passos[len(resultados):]]
                if restantes:
                    pendencias.append(f"Não executados: {', '.join(restantes)}")
                break
        for passo, res in zip(roteiro.passos, resultados):
            if not res.ok:
                continue
            ver = executor.verificar(roteiro, passo)
            verificacoes.append(ver)
            log.registrar("verificacao", passo=passo.id, ok=ver.ok, divergencias=ver.divergencias)
            pendencias.extend(f"{passo.id}: {d}" for d in ver.divergencias)

    execucao = Execucao(
        roteiro=roteiro,
        executor=executor.nome,
        executado_por=executado_por,
        avaliacao=avaliacao,
        resultados=resultados,
        verificacoes=verificacoes,
        pendencias=pendencias,
        inicio=inicio,
        fim=datetime.now(),
        ensaio=ensaio,
    )

    tipo = "ensaio" if ensaio else "evidencia"
    nome = re.sub(r'[<>:"/\\|?*\s]+', "_", f"{tipo}_nota_{roteiro.numero_nota}_{roteiro.request}")
    docx = gerar_docx(execucao, saida / f"{nome}.docx")
    pdf = converter_pdf(docx) if gerar_pdf else None
    aprovado_sobre = pdf or docx
    log.registrar("documento", arquivo=aprovado_sobre.name, sha256=sha256(aprovado_sobre))

    pacote = {
        "nota": roteiro.numero_nota,
        "titulo": roteiro.nota["titulo"],
        "sistema": roteiro.sistema["sid"],
        "mandante": roteiro.sistema["mandante"],
        "request": roteiro.request,
        "executado_por": executado_por,
        "executor": executor.nome,
        "concluida": execucao.concluida,
        "pendencias": pendencias,
        "documento": aprovado_sobre.name,
        "documento_sha256": sha256(aprovado_sobre),
        "status": "aguardando_aprovacao" if execucao.concluida else "com_pendencias",
        "proximo_passo": (
            "Registrar na transação ZNOTE_REGISTRAR (request + sha256) e enviar o "
            "documento ao aprovador. A liberação fica bloqueada até a aprovação em ZNOTE_APROVAR."
        ),
        "avaliacao": asdict(avaliacao),
    }
    if ensaio:
        pacote["status"] = "ensaio"
        pacote["proximo_passo"] = (
            "Completar e revisar o roteiro. O ensaio não serve para aprovação nem deve ser registrado no SAP."
        )
    (saida / ("pacote_ensaio.json" if ensaio else "pacote_aprovacao.json")).write_text(
        json.dumps(pacote, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log.registrar("fim", status=pacote["status"])
    return pacote
