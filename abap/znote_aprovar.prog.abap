*&---------------------------------------------------------------------*
*& ZNOTE_APROVAR
*& Executado pelo aprovador. Confere que o documento lido é o registrado
*& (SHA-256), que a request não mudou desde o registro e que o aprovador
*& não é quem executou. Grava a decisão.
*&---------------------------------------------------------------------*
REPORT znote_aprovar.

PARAMETERS: p_req  TYPE trkorr OBLIGATORY,
            p_doc  TYPE zde_note_sha256 OBLIGATORY LOWER CASE,
            p_apr  RADIOBUTTON GROUP dec DEFAULT 'X',
            p_rej  RADIOBUTTON GROUP dec,
            p_com  TYPE zde_note_comentario LOWER CASE.

START-OF-SELECTION.

  AUTHORITY-CHECK OBJECT 'ZNOTE_APR'
    ID 'ACTVT' FIELD '43'. " 43 = liberar
  IF sy-subrc <> 0.
    MESSAGE 'Sem autorização para aprovar notas (objeto ZNOTE_APR)' TYPE 'E'.
  ENDIF.

  SELECT SINGLE * FROM znote_aprv WHERE trkorr = @p_req INTO @DATA(ls_aprv).
  IF sy-subrc <> 0.
    MESSAGE |{ p_req } não foi registrada em ZNOTE_REGISTRAR| TYPE 'E'.
  ENDIF.

  IF ls_aprv-executor = sy-uname.
    MESSAGE 'Quem executou a nota não pode aprovar a própria execução' TYPE 'E'.
  ENDIF.

  IF to_lower( p_doc ) <> ls_aprv-doc_sha256.
    MESSAGE 'O SHA-256 informado não é o do documento registrado. Confira a versão do PDF.' TYPE 'E'.
  ENDIF.

  TRY.
      DATA(lv_hash) = zcl_znote_request_hash=>calcular( p_req ).
    CATCH cx_abap_message_digest.
      MESSAGE 'Falha ao calcular o conteúdo da request' TYPE 'E'.
  ENDTRY.
  IF lv_hash <> ls_aprv-req_sha256.
    MESSAGE 'A request mudou depois do registro. Peça nova evidência ao consultor.' TYPE 'E'.
  ENDIF.

  IF p_rej = abap_true AND p_com IS INITIAL.
    MESSAGE 'Informe o motivo da rejeição' TYPE 'E'.
  ENDIF.

  GET TIME STAMP FIELD DATA(lv_agora).
  ls_aprv-status      = COND #( WHEN p_apr = abap_true THEN 'A' ELSE 'R' ).
  ls_aprv-aprovador   = sy-uname.
  ls_aprv-decidido_em = lv_agora.
  ls_aprv-comentario  = p_com.

  UPDATE znote_aprv FROM @ls_aprv.
  COMMIT WORK.

  WRITE: / |Nota { ls_aprv-nota }, request { p_req }: | &&
           COND string( WHEN ls_aprv-status = 'A' THEN `APROVADA` ELSE `REJEITADA` ) &&
           | por { sy-uname }.|.
