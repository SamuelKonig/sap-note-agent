"! Impressão digital do conteúdo de uma request (objetos e chaves).
"! Usada na aprovação (snapshot) e na liberação (comparação): se a request
"! mudar depois de aprovada, o hash muda e a aprovação deixa de valer.
CLASS zcl_znote_request_hash DEFINITION
  PUBLIC FINAL CREATE PUBLIC.

  PUBLIC SECTION.
    "! @parameter iv_trkorr | Request principal (as tarefas são incluídas)
    "! @parameter rv_hash   | SHA-256 em hexadecimal
    CLASS-METHODS calcular
      IMPORTING iv_trkorr      TYPE trkorr
      RETURNING VALUE(rv_hash) TYPE zde_note_sha256
      RAISING   cx_abap_message_digest.
ENDCLASS.


CLASS zcl_znote_request_hash IMPLEMENTATION.

  METHOD calcular.
    " Request + tarefas
    SELECT trkorr FROM e070
      WHERE trkorr = @iv_trkorr OR strkorr = @iv_trkorr
      INTO TABLE @DATA(lt_req).

    IF lt_req IS INITIAL.
      RETURN.
    ENDIF.

    SELECT pgmid, object, obj_name FROM e071
      FOR ALL ENTRIES IN @lt_req
      WHERE trkorr = @lt_req-trkorr
      INTO TABLE @DATA(lt_obj).

    SELECT pgmid, object, objname, tabkey FROM e071k
      FOR ALL ENTRIES IN @lt_req
      WHERE trkorr = @lt_req-trkorr
      INTO TABLE @DATA(lt_key).

    " Ordena e remove duplicatas para que a ordem de gravação não mude o hash
    SORT lt_obj BY pgmid object obj_name.
    DELETE ADJACENT DUPLICATES FROM lt_obj COMPARING ALL FIELDS.
    SORT lt_key BY pgmid object objname tabkey.
    DELETE ADJACENT DUPLICATES FROM lt_key COMPARING ALL FIELDS.

    DATA(lv_texto) = ``.
    LOOP AT lt_obj INTO DATA(ls_obj).
      lv_texto = |{ lv_texto }O\|{ ls_obj-pgmid }\|{ ls_obj-object }\|{ ls_obj-obj_name }\n|.
    ENDLOOP.
    LOOP AT lt_key INTO DATA(ls_key).
      lv_texto = |{ lv_texto }K\|{ ls_key-pgmid }\|{ ls_key-object }\|{ ls_key-objname }\|{ ls_key-tabkey }\n|.
    ENDLOOP.

    cl_abap_message_digest=>calculate_hash_for_char(
      EXPORTING if_algorithm = 'SHA256'
                if_data      = lv_texto
      IMPORTING ef_hashstring = DATA(lv_hex) ).

    rv_hash = to_lower( lv_hex ).
  ENDMETHOD.

ENDCLASS.
