import json
from pathlib import Path

import pytest

from notes_agent.executores import ExecutorSimulado
from notes_agent.fluxo import RoteiroNaoRevisado, executar
from notes_agent.roteiro import RoteiroInvalido, carregar

EXEMPLO = Path(__file__).parent.parent / "exemplos" / "nota_exemplo.yaml"


def _revisado():
    r = carregar(EXEMPLO)
    r.revisao["revisado_por"] = "Revisor"
    r.revisao["data"] = "2026-12-14"
    return r


def test_carrega_exemplo():
    r = carregar(EXEMPLO)
    assert r.numero_nota == "0000001"
    assert [p.id for p in r.passos] == ["P1", "P2", "P3"]
    assert not r.revisado


def test_roteiro_sem_revisao_nao_executa(tmp_path):
    with pytest.raises(RoteiroNaoRevisado):
        executar(carregar(EXEMPLO), ExecutorSimulado(), tmp_path, gerar_pdf=False)
    assert not list(tmp_path.glob("*.docx"))


def test_fluxo_completo_simulado(tmp_path):
    pacote = executar(_revisado(), ExecutorSimulado(), tmp_path, executado_por="Consultor", gerar_pdf=False)
    assert pacote["status"] == "aguardando_aprovacao"
    assert pacote["pendencias"] == []
    assert (tmp_path / pacote["documento"]).exists()
    assert len(pacote["documento_sha256"]) == 64
    assert len(list((tmp_path / "prints").glob("*.png"))) == 6
    salvo = json.loads((tmp_path / "pacote_aprovacao.json").read_text(encoding="utf-8"))
    assert salvo["request"] == "DEVK900123"
    eventos = [json.loads(l)["evento"] for l in (tmp_path / "auditoria.jsonl").read_text().splitlines()]
    assert eventos[0] == "inicio" and eventos[-1] == "fim"


def test_erro_para_execucao(tmp_path):
    pacote = executar(_revisado(), ExecutorSimulado(falhar_em="P2"), tmp_path, gerar_pdf=False)
    assert pacote["status"] == "com_pendencias"
    assert any("P2 parou" in p for p in pacote["pendencias"])
    assert any("Não executados: P3" in p for p in pacote["pendencias"])


def test_tipo_nao_suportado(tmp_path):
    arq = tmp_path / "r.yaml"
    arq.write_text(
        "nota: {numero: '1', titulo: t}\n"
        "sistema: {sid: DEV, mandante: '100', request: X}\n"
        "passos:\n  - {id: P1, tipo: se11, descricao: d, transacao: SE11, trecho_da_nota: t, campos: {A: B}}\n",
        encoding="utf-8",
    )
    with pytest.raises(RoteiroInvalido, match="não suportado"):
        carregar(arq)


def test_rascunho_3804101_carrega_mas_nao_executa(tmp_path):
    r = carregar(EXEMPLO.parent / "nota_3804101.yaml")
    assert r.numero_nota == "3804101"
    assert [p.acao for p in r.passos] == ["excluir", "alterar", "alterar"]
    assert r.a_confirmar > 0
    r.revisao["revisado_por"] = "Revisor"
    with pytest.raises(RoteiroNaoRevisado, match="CONFIRMAR"):
        executar(r, ExecutorSimulado(), tmp_path, gerar_pdf=False)


def test_documento_de_avaliacao(tmp_path):
    from notes_agent.avaliacao import gerar

    dados = {
        "sistema": "SBX", "mandante": "100", "release": "S4CORE 108",
        "passos": [{"id": "P1", "situacao": "Já atende", "evidencia": "tabela vazia"}],
        "leituras": [{"titulo": "Teste", "detalhe": "sem print"}],
        "conclusao": "ok",
    }
    doc = gerar(EXEMPLO.parent / "nota_3804101.yaml", dados, tmp_path, tmp_path, pdf=False)
    assert doc.exists() and doc.suffix == ".docx"
