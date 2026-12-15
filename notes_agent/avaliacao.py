"""Documento de evidência de uma avaliação somente leitura.

Usado quando o agente só lê o sistema (nada é gravado): registra o estado
encontrado, passo a passo do roteiro, com os prints.

Formato do JSON de entrada:
{
  "sistema": "UMD", "mandante": "100", "release": "S4CORE 108 SP02",
  "executado_por": "...", "data": "2026-12-15",
  "leituras": [ {"titulo": "...", "detalhe": "...", "print": "arquivo.png"} ],
  "passos": [ {"id": "P1", "situacao": "Já atende", "evidencia": "..."} ],
  "conclusao": "..."
}

Uso:
    python -m notes_agent.avaliacao ROTEIRO.yaml AVALIACAO.json --prints PASTA --saida PASTA
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from docx import Document
from docx.shared import Cm, Pt, RGBColor

from .documento import _tabela, converter_pdf
from .fluxo import sha256
from .roteiro import carregar


def gerar(roteiro_arq: Path, dados: dict, prints: Path, saida: Path, pdf: bool = True) -> Path:
    r = carregar(roteiro_arq)
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)

    aviso = doc.add_paragraph().add_run("AVALIAÇÃO SOMENTE LEITURA: nada foi gravado no sistema.")
    aviso.bold = True
    aviso.font.color.rgb = RGBColor(0x1F, 0x5F, 0x9F)

    doc.add_heading(f"Nota {r.numero_nota}: {r.nota['titulo']}", level=0)
    _tabela(
        doc,
        [
            ("Nota / versão", f"{r.numero_nota} / {r.nota.get('versao', '-')}"),
            ("Componente", str(r.nota.get("componente", "-"))),
            ("Sistema / mandante", f"{dados.get('sistema', '-')} / {dados.get('mandante', '-')}"),
            ("Release", str(dados.get("release", "-"))),
            ("Avaliado por", str(dados.get("executado_por", "-"))),
            ("Data", str(dados.get("data", "-"))),
        ],
    )

    doc.add_heading("1. Conclusão", level=1)
    doc.add_paragraph(str(dados.get("conclusao", "")))

    doc.add_heading("2. Situação de cada passo do roteiro", level=1)
    por_id = {p.get("id"): p for p in dados.get("passos", [])}
    t = doc.add_table(rows=1, cols=4)
    t.style = "Light Grid Accent 1"
    for c, txt in zip(t.rows[0].cells, ("Passo", "O que a nota pede", "Situação", "Evidência")):
        c.text = txt
    for p in r.passos:
        info = por_id.get(p.id, {})
        c = t.add_row().cells
        c[0].text = p.id
        c[1].text = p.descricao
        c[2].text = str(info.get("situacao", "Não avaliado"))
        c[3].text = str(info.get("evidencia", ""))

    doc.add_heading("3. Leituras no sistema", level=1)
    for item in dados.get("leituras", []):
        doc.add_heading(str(item.get("titulo", "")), level=2)
        if item.get("detalhe"):
            doc.add_paragraph(str(item["detalhe"]))
        img = prints / str(item.get("print", "")) if item.get("print") else None
        if img and img.is_file():
            doc.add_picture(str(img), width=Cm(16))

    doc.add_heading("4. Observações da nota", level=1)
    for obs in r.nota.get("observacoes") or []:
        doc.add_paragraph(str(obs), style="List Bullet")

    saida.mkdir(parents=True, exist_ok=True)
    destino = saida / f"avaliacao_nota_{r.numero_nota}_{dados.get('sistema', 'SID')}.docx"
    doc.save(destino)
    gerado = (converter_pdf(destino) if pdf else None) or destino
    print(f"Documento: {gerado}")
    print(f"SHA-256: {sha256(gerado)}")
    return gerado


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="notes_agent.avaliacao")
    ap.add_argument("roteiro", type=Path)
    ap.add_argument("avaliacao", type=Path, help="JSON no formato descrito no topo do arquivo")
    ap.add_argument("--prints", type=Path, default=Path("."))
    ap.add_argument("--saida", type=Path, default=Path("saida"))
    ap.add_argument("--sem-pdf", action="store_true")
    a = ap.parse_args(argv)
    dados = json.loads(a.avaliacao.read_text(encoding="utf-8"))
    gerar(a.roteiro, dados, a.prints, a.saida, pdf=not a.sem_pdf)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
