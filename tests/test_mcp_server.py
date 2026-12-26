import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp")

from docx import Document  # noqa: E402
from mcp import Client, StdioServerParameters, stdio_client  # noqa: E402

from notes_agent.executores import ExecutorSimulado  # noqa: E402
from notes_agent.fluxo import executar  # noqa: E402
from notes_agent.mcp_server import criar_servidor  # noqa: E402
from notes_agent.roteiro import campos_a_confirmar, carregar  # noqa: E402

EXEMPLOS = Path(__file__).parent.parent / "exemplos"


def chamar(servidor, ferramenta, **args):
    async def ir():
        async with Client(servidor) as c:
            return await c.call_tool(ferramenta, args)

    return asyncio.run(ir())


@pytest.fixture
def pastas(tmp_path):
    roteiros = tmp_path / "roteiros"
    shutil.copytree(EXEMPLOS, roteiros)
    return roteiros, tmp_path / "ensaios é"


@pytest.fixture
def servidor(pastas):
    return criar_servidor(*pastas)


def test_campos_a_confirmar():
    dados = {"sistema": {"sid": "<CONFIRMAR>", "idioma": "PT"}, "passos": [{"id": "P1", "campos": {"A": "x <CONFIRMAR: y>"}}]}
    assert campos_a_confirmar(dados) == ["sistema.sid", "passos.P1.campos.A"]


def test_listar(servidor, pastas):
    (pastas[0] / "quebrado.yaml").write_text("nota: {numero: '1'}", encoding="utf-8")
    shutil.copy(pastas[0] / "nota_3804101.yaml", pastas[0] / "zz_copia.yaml")
    saida = chamar(servidor, "listar_roteiros").structured_content
    por_nota = {r["nota"]: r for r in saida["roteiros"]}
    assert set(por_nota) == {"0000001", "3804101"}
    assert "Preencher sistema.sid" in por_nota["3804101"]["pendencias"]
    assert any("revisado_por" in p for p in por_nota["3804101"]["pendencias"])
    assert {p["arquivo"] for p in saida["arquivos_com_problema"]} == {"quebrado.yaml", "zz_copia.yaml"}


def test_ver_nao_devolve_dados_do_ambiente(servidor, pastas):
    arquivo = pastas[0] / "nota_3804101.yaml"
    arquivo.write_text(arquivo.read_text(encoding="utf-8").replace('sid: "<CONFIRMAR>"', "sid: XPTO9"), encoding="utf-8")
    saida = chamar(servidor, "ver_roteiro", nota="3804101").structured_content
    assert saida["ambiente"] == {"sid": "preenchido", "mandante": "falta", "request": "falta"}
    assert "XPTO9" not in json.dumps(saida)
    assert [p["id"] for p in saida["lista_de_passos"]] == ["P1", "P2", "P3"]


def test_ensaio_de_roteiro_incompleto(servidor, pastas):
    antes = {p.name: p.read_bytes() for p in pastas[0].iterdir()}
    saida = chamar(servidor, "ensaiar_nota", nota="3804101").structured_content
    pasta = Path(saida["pasta"])
    assert saida["status"] == "ensaio" and len(saida["falta_para_executar_de_verdade"]) == 4
    texto = "\n".join(p.text for p in Document(str(pasta / saida["documento"])).paragraphs)
    assert "ENSAIO: não serve para aprovação" in texto and "sem revisão" in texto and "ZNOTE_APROVAR" not in texto
    assert "Falta: Preencher sistema.sid" in texto
    assert (pasta / "pacote_ensaio.json").exists() and not (pasta / "pacote_aprovacao.json").exists()
    assert {p.name: p.read_bytes() for p in pastas[0].iterdir()} == antes  # o roteiro não é alterado


def test_ensaio_exige_executor_simulado(tmp_path):
    class Real(ExecutorSimulado):
        nome = "sap-gui"

    with pytest.raises(ValueError, match="simulado"):
        executar(carregar(EXEMPLOS / "nota_3804101.yaml"), Real(), tmp_path, ensaio=True)
    assert not list(tmp_path.iterdir())


def test_nota_invalida_ou_sem_roteiro(servidor):
    assert chamar(servidor, "ver_roteiro", nota="../segredo").is_error
    resposta = chamar(servidor, "ensaiar_nota", nota="9999999")
    assert resposta.is_error and "3804101" in resposta.content[0].text


def test_so_simulado():
    """O executor real não pode ser alcançado a partir do servidor."""
    codigo = "import notes_agent.mcp_server as m; print(hasattr(m, 'ExecutorSapGui'))"
    assert subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True).stdout.strip() == "False"


def test_processo_stdio(tmp_path):
    async def ir():
        p = StdioServerParameters(command=sys.executable, args=["-m", "notes_agent.mcp_server"],
                                  env={**os.environ, "ENSAIOS_DIR": str(tmp_path)})
        async with Client(stdio_client(p)) as c:
            return {t.name for t in (await c.list_tools()).tools}, await c.call_tool("ensaiar_nota", {"nota": "0000001"})

    nomes, saida = asyncio.run(ir())
    assert nomes == {"listar_roteiros", "ver_roteiro", "ensaiar_nota"}
    assert not saida.is_error and list(tmp_path.glob("ensaio_0000001_*/*.docx"))
