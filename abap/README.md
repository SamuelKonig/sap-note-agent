# Trava de liberação (parte ABAP)

Pacote Z pequeno que impede liberar a request de uma nota sem aprovação registrada no SAP. É a única parte que roda dentro do SAP.

> O código ainda não foi ativado em nenhum sistema. Crie num DEV/sandbox, rode o syntax check e o ATC antes de usar. Confira no SE18 a assinatura de `CHECK_BEFORE_RELEASE` do BAdI `CTS_REQUEST_CHECK` no seu release.

## Como funciona

1. O consultor (ou o agente) termina a execução e roda **ZNOTE_REGISTRAR** com a request, o número da nota e o SHA-256 do PDF de evidência. Status vira `P` (pendente) e o conteúdo da request (E071/E071K) é registrado como hash.
2. O aprovador recebe o PDF e roda **ZNOTE_APROVAR** informando o SHA-256 do PDF que leu. O programa recusa se o hash não bate, se a request mudou desde o registro ou se o aprovador é quem executou.
3. Na liberação (SE09/SE10), o BAdI **CTS_REQUEST_CHECK** verifica: request registrada precisa estar com status `A` e com o mesmo conteúdo da aprovação. Caso contrário, a liberação é cancelada.

Requests que não estão em `ZNOTE_APRV` não são afetadas.

## Objetos a criar

| Objeto | Tipo | Onde |
| --- | --- | --- |
| `ZDE_NOTE_SHA256` | Elemento de dados, CHAR 64, minúsculas | SE11 |
| `ZDE_NOTE_NUMERO` | Elemento de dados, CHAR 10 | SE11 |
| `ZDE_NOTE_LINK` | Elemento de dados, CHAR 255, minúsculas | SE11 |
| `ZDE_NOTE_COMENTARIO` | Elemento de dados, CHAR 255, minúsculas | SE11 |
| `ZNOTE_APRV` | Tabela transparente (abaixo) | SE11 |
| `ZCL_ZNOTE_REQUEST_HASH` | Classe | [zcl_znote_request_hash.clas.abap](zcl_znote_request_hash.clas.abap) |
| `ZCL_IM_ZNOTE_RELEASE_CHECK` | Implementação do BAdI `CTS_REQUEST_CHECK` | SE19, [código](zcl_im_znote_release_check.clas.abap) |
| `ZNOTE_REGISTRAR` | Programa + transação de mesmo nome | [znote_registrar.prog.abap](znote_registrar.prog.abap) |
| `ZNOTE_APROVAR` | Programa + transação de mesmo nome | [znote_aprovar.prog.abap](znote_aprovar.prog.abap) |
| `ZNOTE_APR` | Objeto de autorização com campo `ACTVT` (43 = liberar) | SU21 |

### Tabela `ZNOTE_APRV`

Classe de entrega A, manutenção pelo SE11 bloqueada (só os programas gravam).

| Campo | Chave | Tipo | Conteúdo |
| --- | --- | --- | --- |
| `MANDT` | X | `MANDT` | Mandante |
| `TRKORR` | X | `TRKORR` | Request principal |
| `NOTA` | | `ZDE_NOTE_NUMERO` | Número da nota |
| `DOC_SHA256` | | `ZDE_NOTE_SHA256` | Hash do PDF de evidência |
| `REQ_SHA256` | | `ZDE_NOTE_SHA256` | Hash do conteúdo da request no registro |
| `DOC_LINK` | | `ZDE_NOTE_LINK` | Onde está o PDF (SharePoint, Solman etc.) |
| `EXECUTOR` | | `SYUNAME` | Quem registrou |
| `REGISTRADO_EM` | | `TIMESTAMP` | Data e hora do registro |
| `STATUS` | | `CHAR1` | `P` pendente, `A` aprovada, `R` rejeitada |
| `APROVADOR` | | `SYUNAME` | Quem decidiu |
| `DECIDIDO_EM` | | `TIMESTAMP` | Data e hora da decisão |
| `COMENTARIO` | | `ZDE_NOTE_COMENTARIO` | Comentário ou motivo da rejeição |

## Limitações conhecidas

- Quem tem autorização de debug com alteração ou acesso ao SE16N com edição consegue contornar a tabela. A trava é um controle de processo, não de segurança absoluta.
- Se a request receber objetos depois do registro, é preciso registrar de novo (o status volta para `P`).
