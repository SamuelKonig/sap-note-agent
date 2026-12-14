*&---------------------------------------------------------------------*
*& ZNOTE_REGISTRAR
*& Executado pelo consultor (ou pelo agente via SAP GUI) ao terminar a
*& execução: registra a request da nota, o SHA-256 do documento de
*& evidência e o retrato do conteúdo da request. Status = P (pendente).
*&---------------------------------------------------------------------*
REPORT znote_registrar.

PARAMETERS: p_req  TYPE trkorr OBLIGATORY,
            p_nota TYPE zde_note_numero OBLIGATORY,
            p_doc  TYPE zde_note_sha256 OBLIGATORY LOWER CASE,
            p_link TYPE zde_note_link LOWER CASE.

START-OF-SELECTION.

  SELECT SINGLE trkorr, as4user, trstatus, strkorr FROM e070
    WHERE trkorr = @p_req INTO @DATA(ls_e070).
  IF sy-subrc <> 0 OR ls_e070-strkorr IS NOT INITIAL.
    MESSAGE |{ p_req } não é uma request principal| TYPE 'E'.
  ENDIF.
  IF ls_e070-trstatus = 'R'.
    MESSAGE |{ p_req } já foi liberada| TYPE 'E'.
  ENDIF.

  TRY.
      DATA(lv_hash) = zcl_znote_request_hash=>calcular( p_req ).
    CATCH cx_abap_message_digest.
      MESSAGE 'Falha ao calcular o conteúdo da request' TYPE 'E'.
  ENDTRY.

  GET TIME STAMP FIELD DATA(lv_agora).

  " Novo registro sempre volta para pendente, mesmo que já houvesse aprovação
  DATA(ls_aprv) = VALUE znote_aprv(
    trkorr        = p_req
    nota          = p_nota
    doc_sha256    = to_lower( p_doc )
    req_sha256    = lv_hash
    doc_link      = p_link
    executor      = sy-uname
    registrado_em = lv_agora
    status        = 'P' ).

  MODIFY znote_aprv FROM @ls_aprv.
  COMMIT WORK.

  WRITE: / |Request { p_req } registrada para a nota { p_nota }. Aguardando aprovação.|,
         / |Documento SHA-256: { ls_aprv-doc_sha256 }|,
         / |Conteúdo da request: { lv_hash }|.
