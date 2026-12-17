BEGIN;

CREATE TABLE IF NOT EXISTS public.rh_presenca (
    funcionario_discord_id text PRIMARY KEY
        REFERENCES public.rh_funcionarios(discord_id) ON DELETE CASCADE,
    ultimo_sinal_em timestamptz NOT NULL,
    expira_em timestamptz NOT NULL
);

ALTER TABLE public.rh_presenca ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.rh_presenca FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.rh_presenca TO service_role;

CREATE OR REPLACE FUNCTION public.hp_rh_presenca_sinal(
    p_func text,
    p_sessao_expira timestamptz
)
RETURNS boolean
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE
    v_agora timestamptz := clock_timestamp();
BEGIN
    IF p_sessao_expira IS NULL OR p_sessao_expira <= v_agora
       OR p_sessao_expira > v_agora + interval '2 hours'
       OR NOT EXISTS (
           SELECT 1 FROM public.rh_funcionarios f
           WHERE f.discord_id = p_func AND f.situacao IN ('ativo', 'ausente')
       )
    THEN RETURN false; END IF;

    INSERT INTO public.rh_presenca AS p
        (funcionario_discord_id, ultimo_sinal_em, expira_em)
    VALUES (p_func, v_agora, least(p_sessao_expira, v_agora + interval '2 minutes'))
    ON CONFLICT (funcionario_discord_id) DO UPDATE
        SET ultimo_sinal_em = greatest(p.ultimo_sinal_em, EXCLUDED.ultimo_sinal_em),
            expira_em = greatest(p.expira_em, EXCLUDED.expira_em)
        WHERE p.ultimo_sinal_em <= EXCLUDED.ultimo_sinal_em - interval '20 seconds'
           OR p.expira_em <= EXCLUDED.ultimo_sinal_em;

    RETURN true;
END;
$$;

CREATE OR REPLACE FUNCTION public.hp_rh_presenca_quadro(p_solicitante text)
RETURNS jsonb
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE
    v_agora timestamptz := clock_timestamp();
    v_lista jsonb;
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.rh_funcionarios f
        WHERE f.discord_id = p_solicitante AND f.situacao IN ('ativo', 'ausente')
          AND f.cargo_codigo IN ('diretor', 'diretora', 'medico_administrativo')
    ) THEN RAISE EXCEPTION 'Consulta exclusiva do RH e da direcao'; END IF;

    SELECT coalesce(jsonb_agg(jsonb_build_object(
        'nome', f.nome, 'id_cidade', f.id_cidade, 'cargo_codigo', f.cargo_codigo
    ) ORDER BY f.nome, f.id_cidade), '[]'::jsonb)
    INTO v_lista
    FROM public.rh_presenca p
    JOIN public.rh_funcionarios f ON f.discord_id = p.funcionario_discord_id
    WHERE p.expira_em > v_agora AND f.situacao IN ('ativo', 'ausente');

    RETURN jsonb_build_object('online', jsonb_array_length(v_lista), 'funcionarios', v_lista);
END;
$$;

REVOKE ALL ON FUNCTION public.hp_rh_presenca_sinal(text,timestamptz),
    public.hp_rh_presenca_quadro(text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.hp_rh_presenca_sinal(text,timestamptz),
    public.hp_rh_presenca_quadro(text) TO service_role;

COMMIT;
