"! Implementação do BAdI clássico CTS_REQUEST_CHECK (SE19).
"! Bloqueia a liberação de uma request registrada para nota SAP enquanto
"! não houver aprovação válida em ZNOTE_APRV.
"!
"! IMPORTANTE: confira a assinatura de CHECK_BEFORE_RELEASE no SE18 do seu
"! sistema antes de ativar. Os outros métodos da interface ficam vazios.
CLASS zcl_im_znote_release_check DEFINITION
  PUBLIC FINAL CREATE PUBLIC.

  PUBLIC SECTION.
    INTERFACES if_ex_cts_request_check.
ENDCLASS.


CLASS zcl_im_znote_release_check IMPLEMENTATION.

  METHOD if_ex_cts_request_check~check_before_release.
    " Só a request principal é controlada; tarefas liberam normalmente.
    SELECT SINGLE strkorr FROM e070 WHERE trkorr = @request INTO @DATA(lv_pai).
    IF lv_pai IS NOT INITIAL.
      RETURN.
    ENDIF.

    SELECT SINGLE * FROM znote_aprv WHERE trkorr = @request INTO @DATA(ls_aprv).
    IF sy-subrc <> 0.
      RETURN. " Request não é de nota: fora do controle
    ENDIF.

    CASE ls_aprv-status.
      WHEN 'A'.
        " segue para a checagem de conteúdo
      WHEN 'R'.
        MESSAGE |Request { request } foi rejeitada por { ls_aprv-aprovador }: { ls_aprv-comentario }| TYPE 'I'.
        RAISE cancel.
      WHEN OTHERS.
        MESSAGE |Request { request } (nota { ls_aprv-nota }) aguarda aprovação em ZNOTE_APROVAR| TYPE 'I'.
        RAISE cancel.
    ENDCASE.

    TRY.
        DATA(lv_hash) = zcl_znote_request_hash=>calcular( request ).
      CATCH cx_abap_message_digest.
        MESSAGE |Não foi possível calcular o conteúdo da request { request }| TYPE 'I'.
        RAISE cancel.
    ENDTRY.

    IF lv_hash <> ls_aprv-req_sha256.
      MESSAGE |Request { request } mudou depois da aprovação. Gere nova evidência e peça nova aprovação.| TYPE 'I'.
      RAISE cancel.
    ENDIF.
  ENDMETHOD.

  METHOD if_ex_cts_request_check~check_before_creation.
  ENDMETHOD.

  METHOD if_ex_cts_request_check~check_before_release_slin.
  ENDMETHOD.

  METHOD if_ex_cts_request_check~check_before_changing_owner.
  ENDMETHOD.

  METHOD if_ex_cts_request_check~check_before_add_objects.
  ENDMETHOD.

ENDCLASS.
