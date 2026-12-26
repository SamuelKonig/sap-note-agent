"""Gera o documento de evidência (Word e, se possível, PDF)."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Cm, Pt, RGBColor

from .executores import Avaliacao, ResultadoPasso, ResultadoVerificacao
from .roteiro import Roteiro


@dataclass
class Execucao:
    roteiro: Roteiro
    executor: str
    executado_por: str
    avaliacao: Avaliacao
    resultados: list[ResultadoPasso]
    verificacoes: list[ResultadoVerificacao]
    pendencias: list[str]
    inicio: datetime
    fim: datetime
    ensaio: bool = False

    @property
    def concluida(self) -> bool:
        return (
            len(self.resultados) == len(self.roteiro.passos)
            and all(r.ok for r in self.resultados)
            and all(v.ok for v in self.verificacoes)
        )


def _tabela(doc: Document, linhas: list[tuple[str, str]]) -> None:
    t = doc.add_table(rows=0, cols=2)
    t.style = "Light Grid Accent 1"
    for rotulo, valor in linhas:
        c = t.add_row().cells
        c[0].text = rotulo
        c[1].text = valor
        c[0].paragraphs[0].runs[0].bold = True


def gerar_docx(ex: Execucao, destino: Path) -> Path:
    r = ex.roteiro
    doc = Document()
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(10)

    if ex.executor == "simulado":
        aviso = doc.add_paragraph()
        run = aviso.add_run(
            "EXECUÇÃO SIMULADA: nenhum sistema SAP foi alterado."
            + (" ENSAIO: não serve para aprovação." if ex.ensaio else "")
        )
        run.bold = True
        run.font.color.rgb = RGBColor(0xB0, 0x20, 0x20)

    # 1. Capa
    doc.add_heading(f"Nota {r.numero_nota}: {r.nota['titulo']}", level=0)
    _tabela(
        doc,
        [
            ("Nota / versão", f"{r.numero_nota} / {r.nota.get('versao', '-')}"),
            ("Componente", str(r.nota.get("componente", "-"))),
            ("Sistema / mandante", f"{r.sistema['sid']} / {r.sistema['mandante']}"),
            ("Request", r.request),
            ("Executado por", ex.executado_por),
            ("Executor", ex.executor),
            ("Início / fim", f"{ex.inicio:%d/%m/%Y %H:%M} / {ex.fim:%d/%m/%Y %H:%M}"),
            ("Resultado", "Ensaio" if ex.ensaio else "Concluída" if ex.concluida else "Com pendências"),
        ],
    )

    # 2. Avaliação
    doc.add_heading("1. Avaliação do ambiente", level=1)
    doc.add_paragraph(f"Decisão: {ex.avaliacao.decisao}. {ex.avaliacao.motivo}")
    _tabela(doc, list(ex.avaliacao.detalhes.items()))
    pre = r.avaliacao.get("pre_requisitos") or []
    if pre:
        doc.add_paragraph("Pré-requisitos declarados no roteiro:")
        for item in pre:
            doc.add_paragraph(str(item), style="List Bullet")
    for obs in r.nota.get("observacoes") or []:
        doc.add_paragraph(f"Observação: {obs}")

    # 3. Roteiro
    doc.add_heading("2. Roteiro revisado" if r.revisado else "2. Roteiro (sem revisão)", level=1)
    revisao = (
        f"Revisado por {r.revisao.get('revisado_por')} em {r.revisao.get('data', '-')}. "
        if r.revisado
        else "Ainda sem revisão humana. "
    )
    doc.add_paragraph(f"{revisao}Fonte: {r.nota.get('fonte', 'texto da nota')}.")
    for p in r.passos:
        doc.add_paragraph(f"{p.id} ({p.transacao}): {p.descricao}", style="List Number")

    # 4. Execução
    doc.add_heading("3. Execução", level=1)
    por_id = {res.passo_id: res for res in ex.resultados}
    for p in r.passos:
        doc.add_heading(f"{p.id}: {p.descricao}", level=2)
        linhas = [("Transação", p.transacao), ("Ação", p.acao)]
        if p.caminho:
            linhas.append(("Caminho", " > ".join(p.caminho)))
        if p.objeto:
            linhas.append(("Objeto", p.objeto))
        linhas.append(("Valores", ", ".join(f"{k} = {v}" for k, v in p.campos.items())))
        linhas.append(("Trecho da nota", p.trecho_da_nota))
        if p.observacao:
            linhas.append(("Observação", p.observacao))
        res = por_id.get(p.id)
        linhas.append(("Mensagem do sistema", res.mensagem if res else "Não executado"))
        _tabela(doc, linhas)
        if res:
            for rotulo, img in (("Antes", res.print_antes), ("Depois", res.print_depois)):
                if img and img.exists():
                    doc.add_paragraph(rotulo).runs[0].italic = True
                    doc.add_picture(str(img), width=Cm(15))

    # 5. Verificação
    doc.add_heading("4. Verificação", level=1)
    t = doc.add_table(rows=1, cols=3)
    t.style = "Light Grid Accent 1"
    for c, txt in zip(t.rows[0].cells, ("Passo", "Resultado", "Detalhe")):
        c.text = txt
    for v in ex.verificacoes:
        c = t.add_row().cells
        c[0].text = v.passo_id
        c[1].text = "OK" if v.ok else "Divergente"
        c[2].text = "; ".join(v.divergencias) or ", ".join(f"{k} = {x}" for k, x in v.lido.items())

    # 6. Pendências
    doc.add_heading("5. Pendências e desvios", level=1)
    for item in ex.pendencias or ["Nenhuma."]:
        doc.add_paragraph(item, style="List Bullet")

    # 7. Aprovação (um ensaio não vai para aprovação)
    if not ex.ensaio:
        doc.add_heading("6. Aprovação", level=1)
        doc.add_paragraph(
            "A aprovação é registrada no SAP (transação ZNOTE_APROVAR). A liberação da "
            "request fica bloqueada até lá. Preenchido após a decisão:"
        )
        _tabela(doc, [("Aprovador", ""), ("Data", ""), ("Decisão", ""), ("Comentário", "")])

    destino.parent.mkdir(parents=True, exist_ok=True)
    doc.save(destino)
    return destino


def converter_pdf(docx: Path) -> Path | None:
    """Converte para PDF com LibreOffice (Linux) ou Word via docx2pdf (Windows)."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(docx.parent), str(docx)],
            check=True,
            capture_output=True,
            timeout=180,
        )
        pdf = docx.with_suffix(".pdf")
        return pdf if pdf.exists() else None
    try:
        from docx2pdf import convert  # type: ignore[import-not-found]
    except ImportError:
        return None
    convert(str(docx), str(docx.with_suffix(".pdf")))
    return docx.with_suffix(".pdf")
