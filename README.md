# sap-note-agent

Agente que aplica os passos manuais de SAP Notes em DEV, tira prints de cada tela, gera um documento de evidência e só deixa liberar a request depois que um aprovador assina.

Desenho completo: [Agente de notas SAP com aprovação](https://claude.ai/artifact/CoaGeSnmD7R2tzPPwZbV14).

## Estado atual (passo 1 do plano)

| Parte | Estado |
| --- | --- |
| Formato do roteiro (YAML) | Pronto, com exemplo fictício e o rascunho da nota piloto [3804101](exemplos/nota_3804101.yaml) |
| Fluxo (avaliar, executar, verificar, documentar) | Pronto, com executor **simulado** |
| Documento de evidência Word/PDF | Pronto |
| Log de auditoria e pacote de aprovação | Pronto |
| Trava ABAP (tabela, registro, aprovação, BAdI) | Código escrito, **ainda não ativado em nenhum sistema**: veja [abap/](abap/README.md) |
| Servidor MCP (listar, ver e ensaiar roteiros) | Pronto, **só simulado** |
| Executor real (SAP GUI MCP + ADT) | Próximo passo, no piloto em DEV |

Nada aqui conecta em SAP ainda. O modo simulado gera telas marcadas como SIMULADO.

## Como rodar (Windows)

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,windows-pdf]"

# roteiro sem revisão: é bloqueado de propósito
python -m notes_agent exemplos\nota_exemplo.yaml --simulado

# com revisão assinada
python -m notes_agent exemplos\nota_exemplo.yaml --simulado --saida saida --revisado-por "Seu nome"

# simulando um erro no passo P2
python -m notes_agent exemplos\nota_exemplo.yaml --simulado --saida saida --revisado-por "Seu nome" --falhar-em P2
```

O PDF usa o Word (via `docx2pdf`) no Windows ou o LibreOffice no Linux. Sem nenhum dos dois, sai só o `.docx` (ou use `--sem-pdf`).

Saída em `saida/`:

- `evidencia_nota_<nota>_<request>.docx` e `.pdf`: o documento para aprovação
- `prints/`: telas antes e depois de cada passo
- `auditoria.jsonl`: uma linha por ação do agente
- `pacote_aprovacao.json`: request, SHA-256 do documento, pendências e próximo passo

Testes: `pytest`.

## Servidor MCP (só simulado)

Permite que um orquestrador, como o Claude Code, consulte e ensaie os roteiros. Não conecta em SAP: o executor real
não é importado e nenhuma ferramenta o oferece.

| Ferramenta | O que faz |
| --- | --- |
| `listar_roteiros` | Notas com roteiro, com o que falta em cada uma |
| `ver_roteiro` | Passos, trechos da nota, verificações e pendências |
| `ensaiar_nota` | Roda o fluxo com telas simuladas e gera um Word marcado como ENSAIO |

```powershell
pip install -e ".[dev]"
claude mcp add sap-note-agent --scope user -- "$PWD\.venv\Scripts\python.exe" -m notes_agent.mcp_server
```

- Nenhuma ferramenta edita roteiros nem assina a revisão. O ensaio aceita um roteiro incompleto, mas o resultado
  lista o que falta e não serve para aprovação.
- SID, mandante e request não são devolvidos ao modelo: aparece só se estão preenchidos.
- `ROTEIROS_DIR` aponta uma pasta local de roteiros, fora do repositório (padrão: `exemplos/`).
  `ENSAIOS_DIR` define onde salvar os ensaios (padrão: `saida/`).

## Fluxo

1. **Roteiro**: os passos manuais da nota viram um YAML (transação, objeto ou caminho na SPRO, valores, trecho da nota, critério de verificação). Tipos aceitos no MVP: `sm30`, `spro`, `se91`, `report`; ações `incluir`, `alterar`, `excluir`. Campos marcados `<CONFIRMAR>` bloqueiam a execução.
2. **Portão 1**: sem `revisao.revisado_por` o agente não executa.
3. **Avaliação**: release, status no SNOTE, pré-requisitos. Se a nota não se aplica, nada é executado.
4. **Execução**: print antes, preenchimento, gravação na request, print depois. O primeiro erro para tudo.
5. **Verificação**: releitura das tabelas contra o esperado.
6. **Documento e pacote de aprovação**.
7. **Portão 2 (no SAP)**: `ZNOTE_REGISTRAR` → `ZNOTE_APROVAR` → liberação checada pelo BAdI `CTS_REQUEST_CHECK`.

## Estrutura

```
notes_agent/
  roteiro.py      formato e validação do roteiro
  executores.py   executor simulado e o esqueleto do executor real
  fluxo.py        orquestração, auditoria, pacote de aprovação
  documento.py    Word/PDF de evidência
  mcp_server.py   servidor MCP, só simulado
abap/             trava de liberação (pacote Z)
exemplos/         roteiro de exemplo fictício
tests/
```

## Próximos passos

- Executor real com o [SAP GUI MCP](https://github.com/kts982/mcp-sap-gui) e ADT somente leitura, orquestrado pelo Claude Agent SDK.
- Gerar o roteiro a partir do texto da nota (SAP Notes MCP ou PDF baixado pelo consultor), sempre com revisão humana.
- Piloto somente leitura em DEV com uma nota real.
