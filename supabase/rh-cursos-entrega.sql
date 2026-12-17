BEGIN;

ALTER TABLE public.rh_solicitacoes_cursos
  ADD COLUMN IF NOT EXISTS discord_envio_token uuid,
  ADD COLUMN IF NOT EXISTS discord_envio_em timestamptz,
  ADD COLUMN IF NOT EXISTS discord_entrega_incerta boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS certificado_fonte text;

-- Invalidate the published snapshot only when course business data changes.
CREATE OR REPLACE FUNCTION public.hp_rh_curso_atualizar_publicacao()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
BEGIN
  IF ROW(NEW.situacao, NEW.agendado_em, NEW.proposto_em,
         NEW.instrutor_discord_id, NEW.instrutor_nome, NEW.observacao,
         NEW.certificado_emitido_em, NEW.certificado_fonte)
     IS DISTINCT FROM
     ROW(OLD.situacao, OLD.agendado_em, OLD.proposto_em,
         OLD.instrutor_discord_id, OLD.instrutor_nome, OLD.observacao,
         OLD.certificado_emitido_em, OLD.certificado_fonte)
  THEN
    NEW.discord_publicado_em := NULL;
    NEW.discord_mensagem_id := OLD.discord_mensagem_id;
    NEW.atualizado_em := clock_timestamp();
  END IF;
  RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS hp_rh_curso_publicacao ON public.rh_solicitacoes_cursos;
CREATE TRIGGER hp_rh_curso_publicacao
BEFORE UPDATE OF situacao, agendado_em, proposto_em, instrutor_discord_id,
  instrutor_nome, observacao, certificado_emitido_em, certificado_fonte
ON public.rh_solicitacoes_cursos FOR EACH ROW
EXECUTE FUNCTION public.hp_rh_curso_atualizar_publicacao();
REVOKE ALL ON FUNCTION public.hp_rh_curso_atualizar_publicacao()
FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.hp_rh_curso_atualizar_publicacao() TO service_role;

CREATE OR REPLACE FUNCTION public.hp_rh_curso_claim(
  p_id uuid, p_func text, p_token uuid
)
RETURNS SETOF public.rh_solicitacoes_cursos
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE r public.rh_solicitacoes_cursos;
BEGIN
  SELECT * INTO r FROM public.rh_solicitacoes_cursos
  WHERE id = p_id AND funcionario_discord_id = p_func FOR UPDATE;
  IF NOT FOUND OR r.discord_publicado_em IS NOT NULL
    OR r.discord_entrega_incerta THEN RETURN; END IF;
  IF r.discord_envio_token IS NOT NULL THEN
    IF r.discord_envio_em IS NULL OR
       r.discord_envio_em > clock_timestamp() - interval '5 minutes'
    THEN RETURN; END IF;
    IF r.discord_mensagem_id IS NULL THEN
      UPDATE public.rh_solicitacoes_cursos SET discord_entrega_incerta = true,
        discord_envio_token = NULL, discord_envio_em = NULL WHERE id = p_id;
      RETURN;
    END IF;
  END IF;
  RETURN QUERY UPDATE public.rh_solicitacoes_cursos
    SET discord_envio_token = p_token, discord_envio_em = clock_timestamp()
    WHERE id = p_id RETURNING *;
END;
$$;

CREATE OR REPLACE FUNCTION public.hp_rh_curso_entrega(
  p_id uuid, p_func text, p_token uuid, p_revisao timestamptz,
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

REVOKE ALL ON FUNCTION public.hp_rh_curso_claim(uuid,text,uuid),
  public.hp_rh_curso_entrega(uuid,text,uuid,timestamptz,text,boolean)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.hp_rh_curso_claim(uuid,text,uuid),
  public.hp_rh_curso_entrega(uuid,text,uuid,timestamptz,text,boolean)
  TO service_role;

CREATE OR REPLACE FUNCTION public.hp_rh_curso_certificado(
  p_id uuid, p_instrutor text, p_cursos text[], p_fonte text
)
RETURNS SETOF public.rh_solicitacoes_cursos
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE r public.rh_solicitacoes_cursos;
BEGIN
  SELECT * INTO r FROM public.rh_solicitacoes_cursos
    WHERE id = p_id FOR UPDATE;
  IF NOT FOUND OR r.situacao <> 'aprovado'
     OR r.instrutor_discord_id IS DISTINCT FROM p_instrutor
     OR NOT coalesce(r.curso_codigo = ANY(p_cursos), false)
  THEN RAISE EXCEPTION 'Certificado nao autorizado'; END IF;
  IF NOT coalesce(
    (r.curso_codigo = 'aeromedico' AND p_fonte IN ('WindSong','Mrs Saint Delafield','Mea Culpa'))
    OR (r.curso_codigo = 'socorrista' AND p_fonte IN ('Allison','Oooh Baby','Qwigley')), false)
  THEN RAISE EXCEPTION 'Fonte nao autorizada'; END IF;
  IF r.certificado_fonte IS NOT NULL AND r.certificado_fonte <> p_fonte
  THEN RAISE EXCEPTION 'Fonte ja definida na emissao original'; END IF;
  IF r.certificado_emitido_em IS NOT NULL AND r.certificado_fonte IS NOT NULL
  THEN RETURN NEXT r; RETURN; END IF;
  RETURN QUERY UPDATE public.rh_solicitacoes_cursos
    SET certificado_emitido_em = coalesce(certificado_emitido_em, clock_timestamp()),
        certificado_fonte = p_fonte, discord_publicado_em = NULL,
        atualizado_em = clock_timestamp()
    WHERE id = p_id RETURNING *;
END;
$$;

REVOKE ALL ON FUNCTION public.hp_rh_curso_certificado(uuid,text,text[],text)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.hp_rh_curso_certificado(uuid,text,text[],text)
  TO service_role;
COMMIT;
