BEGIN;

ALTER TABLE public.rh_solicitacoes_cursos
  ADD COLUMN IF NOT EXISTS discord_canal_separado boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS discord_certificado_mensagem_id text,
  ADD COLUMN IF NOT EXISTS discord_certificado_publicado_em timestamptz,
  ADD COLUMN IF NOT EXISTS discord_certificado_envio_token uuid,
  ADD COLUMN IF NOT EXISTS discord_certificado_envio_em timestamptz,
  ADD COLUMN IF NOT EXISTS discord_certificado_entrega_incerta boolean NOT NULL DEFAULT false;

CREATE OR REPLACE FUNCTION public.hp_rh_certificado_claim(
  p_id uuid, p_instrutor text, p_token uuid
)
RETURNS SETOF public.rh_solicitacoes_cursos
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE r public.rh_solicitacoes_cursos;
BEGIN
  SELECT * INTO r
    FROM public.rh_solicitacoes_cursos
    WHERE id = p_id
      AND instrutor_discord_id = p_instrutor
    FOR UPDATE;

  IF NOT FOUND OR NOT r.discord_canal_separado
    OR r.situacao <> 'aprovado'
    OR r.certificado_emitido_em IS NULL
    OR r.certificado_fonte IS NULL
    OR r.discord_certificado_mensagem_id IS NOT NULL
    OR r.discord_certificado_publicado_em IS NOT NULL
    OR r.discord_certificado_entrega_incerta
    OR p_token IS NULL
  THEN RETURN; END IF;

  IF r.discord_certificado_envio_token IS NOT NULL THEN
    IF r.discord_certificado_envio_em IS NULL OR
       r.discord_certificado_envio_em > clock_timestamp() - interval '5 minutes'
    THEN RETURN; END IF;

    UPDATE public.rh_solicitacoes_cursos
      SET discord_certificado_entrega_incerta = true,
          discord_certificado_envio_token = NULL,
          discord_certificado_envio_em = NULL
      WHERE id = p_id;
    RETURN;
  END IF;

  RETURN QUERY UPDATE public.rh_solicitacoes_cursos
    SET discord_certificado_envio_token = p_token,
        discord_certificado_envio_em = clock_timestamp()
    WHERE id = p_id RETURNING *;
END;
$$;

CREATE OR REPLACE FUNCTION public.hp_rh_certificado_entrega(
  p_id uuid, p_instrutor text, p_token uuid,
  p_msg text, p_incerto boolean
)
RETURNS SETOF public.rh_solicitacoes_cursos
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
BEGIN
  IF p_msg IS NOT NULL AND p_msg !~ '^[0-9]{17,20}$' THEN
    RAISE EXCEPTION 'Mensagem invalida';
  END IF;

  RETURN QUERY UPDATE public.rh_solicitacoes_cursos
    SET discord_certificado_mensagem_id = p_msg,
        discord_certificado_publicado_em = CASE
          WHEN p_msg IS NOT NULL THEN clock_timestamp()
          ELSE NULL END,
        discord_certificado_entrega_incerta =
          (coalesce(p_incerto, true) AND p_msg IS NULL),
        discord_certificado_envio_token = NULL,
        discord_certificado_envio_em = NULL
    WHERE id = p_id
      AND instrutor_discord_id = p_instrutor
      AND discord_canal_separado
      AND discord_certificado_envio_token = p_token
      AND discord_certificado_mensagem_id IS NULL
    RETURNING *;
END;
$$;

REVOKE ALL ON FUNCTION
  public.hp_rh_certificado_claim(uuid,text,uuid),
  public.hp_rh_certificado_entrega(uuid,text,uuid,text,boolean)
FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION
  public.hp_rh_certificado_claim(uuid,text,uuid),
  public.hp_rh_certificado_entrega(uuid,text,uuid,text,boolean)
TO service_role;

COMMIT;
