BEGIN;

ALTER TABLE public.rh_ausencias
  ADD COLUMN IF NOT EXISTS discord_envio_token uuid,
  ADD COLUMN IF NOT EXISTS discord_envio_em timestamptz,
  ADD COLUMN IF NOT EXISTS discord_entrega_incerta boolean NOT NULL DEFAULT false;

CREATE OR REPLACE FUNCTION public.hp_rh_ausencia_claim(
  p_id uuid, p_func text, p_token uuid
)
RETURNS SETOF public.rh_ausencias
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE r public.rh_ausencias;
BEGIN
  SELECT * INTO r FROM public.rh_ausencias
  WHERE id = p_id AND funcionario_discord_id = p_func FOR UPDATE;
  IF NOT FOUND OR r.discord_publicado_em IS NOT NULL
    OR r.discord_entrega_incerta THEN RETURN; END IF;
  IF r.discord_envio_token IS NOT NULL THEN
    IF r.discord_envio_em IS NULL OR
       r.discord_envio_em > clock_timestamp() - interval '5 minutes'
    THEN RETURN; END IF;
    IF r.discord_mensagem_id IS NULL THEN
      UPDATE public.rh_ausencias SET discord_entrega_incerta = true,
        discord_envio_token = NULL, discord_envio_em = NULL WHERE id = p_id;
      RETURN;
    END IF;
  END IF;
  RETURN QUERY UPDATE public.rh_ausencias
    SET discord_envio_token = p_token, discord_envio_em = clock_timestamp()
    WHERE id = p_id RETURNING *;
END;
$$;

CREATE OR REPLACE FUNCTION public.hp_rh_ausencia_entrega(
  p_id uuid, p_func text, p_token uuid, p_revisao timestamptz,
  p_msg text, p_incerto boolean
)
RETURNS SETOF public.rh_ausencias
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
BEGIN
  IF p_msg IS NOT NULL AND p_msg !~ '^[0-9]{17,20}$' THEN
    RAISE EXCEPTION 'Mensagem invalida';
  END IF;
  RETURN QUERY UPDATE public.rh_ausencias
    SET discord_mensagem_id = coalesce(p_msg, discord_mensagem_id),
      discord_publicado_em = CASE
        WHEN p_msg IS NOT NULL AND atualizado_em = p_revisao
          THEN clock_timestamp() ELSE NULL END,
      discord_entrega_incerta = (p_incerto AND discord_mensagem_id IS NULL AND p_msg IS NULL),
      discord_envio_token = NULL, discord_envio_em = NULL
    WHERE id = p_id AND funcionario_discord_id = p_func
      AND discord_envio_token = p_token
      AND (p_msg IS NULL OR discord_mensagem_id IS NULL OR discord_mensagem_id = p_msg)
    RETURNING *;
END;
$$;

REVOKE ALL ON FUNCTION public.hp_rh_ausencia_claim(uuid,text,uuid),
  public.hp_rh_ausencia_entrega(uuid,text,uuid,timestamptz,text,boolean)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.hp_rh_ausencia_claim(uuid,text,uuid),
  public.hp_rh_ausencia_entrega(uuid,text,uuid,timestamptz,text,boolean)
  TO service_role;
COMMIT;
