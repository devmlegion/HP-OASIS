-- HP-OASIS | FiveM RP
-- Instala duas funções de gravação atômica, sem alterar registros existentes.
BEGIN;

-- As tabelas existentes continuam iguais. O acesso passa pelo servidor.
REVOKE ALL ON TABLE public.pacientes, public.vacinacoes,
    public.historico_vacinacoes FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON TABLE public.pacientes, public.vacinacoes
    TO service_role;
GRANT SELECT, INSERT ON TABLE public.historico_vacinacoes TO service_role;

DO $$
DECLARE
    seq_name text;
BEGIN
    seq_name := pg_get_serial_sequence('public.historico_vacinacoes', 'id');
    IF seq_name IS NULL THEN
        IF NOT EXISTS (SELECT 1 FROM information_schema.columns
            WHERE table_schema='public' AND table_name='historico_vacinacoes'
              AND column_name='id' AND (is_identity='YES' OR column_default IS NOT NULL)) THEN
            RAISE EXCEPTION 'historico_vacinacoes.id precisa de valor automático. Nenhuma alteração aplicada.';
        END IF;
    ELSE
        EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE %s TO service_role', seq_name);
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION public.hp_salvar_vacinacao(
    p_paciente jsonb, p_vacinas jsonb, p_medico_nome text, p_medico_discord_id text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    child_id text := btrim(p_paciente->>'id_crianca');
    item jsonb;
    old_row public.vacinacoes%ROWTYPE;
    new_row public.vacinacoes%ROWTYPE;
    existed boolean;
    dose integer;
    applied date;
    note text;
    expected timestamptz;
    changed integer := 0;
BEGIN
    IF child_id IS NULL OR child_id = '' OR length(child_id) > 80
       OR coalesce(btrim(p_medico_nome),'') = ''
       OR coalesce(btrim(p_medico_discord_id),'') = ''
       OR jsonb_typeof(p_vacinas) IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'Dados da carteira ou profissional inválidos.';
    END IF;
    IF jsonb_array_length(p_vacinas) > 13 THEN
        RAISE EXCEPTION 'Quantidade de vacinas inválida.';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('hp-vacina:' || child_id, 0));

    INSERT INTO public.pacientes AS p
        (id_crianca, nome_crianca, data_nascimento, sexo,
         responsavel_legal, id_responsavel, parentesco, telefone_responsavel, criado_em, atualizado_em)
    VALUES (child_id, p_paciente->>'nome_crianca',
        (p_paciente->>'nascimento_crianca')::date, p_paciente->>'sexo_crianca',
        p_paciente->>'responsavel', p_paciente->>'id_responsavel',
        p_paciente->>'parentesco', p_paciente->>'telefone_responsavel', clock_timestamp(), clock_timestamp())
    ON CONFLICT (id_crianca) DO UPDATE SET
        nome_crianca = EXCLUDED.nome_crianca,
        data_nascimento = EXCLUDED.data_nascimento, sexo = EXCLUDED.sexo,
        responsavel_legal = EXCLUDED.responsavel_legal,
        id_responsavel = EXCLUDED.id_responsavel, parentesco = EXCLUDED.parentesco,
        telefone_responsavel = EXCLUDED.telefone_responsavel,
        atualizado_em = clock_timestamp()
    WHERE ROW(p.nome_crianca,p.data_nascimento,p.sexo,p.responsavel_legal,
              p.id_responsavel,p.parentesco,p.telefone_responsavel)
          IS DISTINCT FROM
          ROW(EXCLUDED.nome_crianca,EXCLUDED.data_nascimento,EXCLUDED.sexo,
              EXCLUDED.responsavel_legal,EXCLUDED.id_responsavel,
              EXCLUDED.parentesco,EXCLUDED.telefone_responsavel);

    FOR item IN SELECT value FROM jsonb_array_elements(p_vacinas) LOOP
        dose := (item->>'numero_vacina')::integer;
        applied := (item->>'data_aplicacao')::date;
        note := left(coalesce(item->>'observacoes',''),25);
        expected := nullif(item->>'expected_updated_at','')::timestamptz;
        IF dose NOT BETWEEN 1 AND 13 OR dose IS NULL OR applied IS NULL THEN
            RAISE EXCEPTION 'Vacina ou data inválida.';
        END IF;

        SELECT * INTO old_row FROM public.vacinacoes
            WHERE id_crianca=child_id AND numero_vacina=dose FOR UPDATE;
        existed := FOUND;
        IF existed AND old_row.data_aplicacao=applied
             AND coalesce(old_row.observacoes,'')=note THEN
            CONTINUE; -- Não troca o médico nem cria histórico se nada mudou.
        END IF;
        IF (existed AND old_row.atualizado_em IS DISTINCT FROM expected)
            OR (NOT existed AND expected IS NOT NULL) THEN
            RAISE EXCEPTION 'Carteira desatualizada. Recarregue o ID antes de alterar.';
        END IF;

        INSERT INTO public.vacinacoes
          (id_crianca,numero_vacina,data_aplicacao,observacoes,
           medico_nome,medico_discord_id,criado_em,atualizado_em)
        VALUES(child_id,dose,applied,note,p_medico_nome,p_medico_discord_id,clock_timestamp(),clock_timestamp())
        ON CONFLICT (id_crianca,numero_vacina) DO UPDATE SET
            data_aplicacao=EXCLUDED.data_aplicacao,
            observacoes=EXCLUDED.observacoes,
            medico_nome=EXCLUDED.medico_nome,
            medico_discord_id=EXCLUDED.medico_discord_id,
            atualizado_em=clock_timestamp()
        RETURNING * INTO new_row;

        INSERT INTO public.historico_vacinacoes
          (id_crianca,numero_vacina,acao,dados_anteriores,dados_novos,
           medico_nome,medico_discord_id,registrado_em)
        VALUES(child_id,dose,CASE WHEN existed THEN 'UPDATE' ELSE 'INSERT' END,
            CASE WHEN existed THEN to_jsonb(old_row) ELSE NULL END,
            to_jsonb(new_row),p_medico_nome,p_medico_discord_id,clock_timestamp());
        changed := changed + 1;
    END LOOP;
    RETURN jsonb_build_object('id_crianca',child_id,'vacinas_alteradas',changed);
END;
$$;

CREATE OR REPLACE FUNCTION public.hp_salvar_gestacao(
    p_gestante jsonb, p_consultas jsonb, p_exames jsonb,
    p_medico_nome text, p_medico_discord_id text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    patient_id text := btrim(p_gestante->>'id');
    g_id bigint;
    item jsonb;
    row_number integer;
    applied date;
    expected timestamptz;
    supplied_id bigint;
    old_visit public.gestacao_consultas%ROWTYPE;
    old_exam public.gestacao_exames%ROWTYPE;
    existed boolean;
    changed_visits integer := 0;
    changed_exams integer := 0;
BEGIN
    IF patient_id IS NULL OR patient_id = '' OR length(patient_id)>80
        OR coalesce(btrim(p_medico_nome),'')=''
        OR coalesce(btrim(p_medico_discord_id),'')=''
        OR jsonb_typeof(p_consultas) IS DISTINCT FROM 'array'
        OR jsonb_typeof(p_exames) IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'Dados da gestação ou profissional inválidos.';
    END IF;
    IF jsonb_array_length(p_consultas)>9 OR jsonb_array_length(p_exames)>7 THEN
        RAISE EXCEPTION 'Quantidade de consultas ou exames inválida.';
    END IF;
    supplied_id := nullif(p_gestante->>'gestacao_id','')::bigint;
    PERFORM pg_advisory_xact_lock(hashtextextended('hp-gestacao:' || patient_id,0));
    SELECT id INTO g_id FROM public.gestacoes
        WHERE id_gestante=patient_id AND status='ativa' FOR UPDATE;
    IF g_id IS DISTINCT FROM supplied_id THEN
        RAISE EXCEPTION 'Carteirinha desatualizada. Busque o ID da gestante novamente.';
    END IF;

    INSERT INTO public.gestantes AS g (id_gestante,nome_gestante,telefone)
        VALUES(patient_id,p_gestante->>'nome',p_gestante->>'telefone')
    ON CONFLICT(id_gestante) DO UPDATE SET
        nome_gestante=EXCLUDED.nome_gestante,telefone=EXCLUDED.telefone,
        atualizado_em=clock_timestamp()
    WHERE ROW(g.nome_gestante,g.telefone)
          IS DISTINCT FROM ROW(EXCLUDED.nome_gestante,EXCLUDED.telefone);

    IF g_id IS NULL THEN
        INSERT INTO public.gestacoes (id_gestante,previsao_parto)
            VALUES(patient_id,(p_gestante->>'previsao_parto')::date)
            RETURNING id INTO g_id;
    ELSE
        UPDATE public.gestacoes SET
            previsao_parto=(p_gestante->>'previsao_parto')::date,
            atualizado_em=clock_timestamp()
        WHERE id=g_id AND previsao_parto IS DISTINCT FROM
            (p_gestante->>'previsao_parto')::date;
    END IF;

    FOR item IN SELECT value FROM jsonb_array_elements(p_consultas) LOOP
        row_number := (item->>'numero_consulta')::integer;
        applied := (item->>'data_consulta')::date;
        expected := nullif(item->>'expected_updated_at','')::timestamptz;
        IF row_number IS NULL OR row_number NOT BETWEEN 1 AND 9 OR applied IS NULL THEN
            RAISE EXCEPTION 'Consulta ou data inválida.';
        END IF;
        SELECT * INTO old_visit FROM public.gestacao_consultas
            WHERE id_gestacao=g_id AND numero_consulta=row_number FOR UPDATE;
        existed := FOUND;
        IF existed AND old_visit.data_consulta=applied AND
            coalesce(old_visit.idade_gestacional,'')=coalesce(item->>'idade_gestacional','') THEN
            CONTINUE;
        END IF;
        IF (existed AND old_visit.atualizado_em IS DISTINCT FROM expected)
            OR (NOT existed AND expected IS NOT NULL) THEN
            RAISE EXCEPTION 'Consulta desatualizada. Recarregue a carteirinha.';
        END IF;
        INSERT INTO public.gestacao_consultas
          (id_gestacao,numero_consulta,data_consulta,idade_gestacional,
           medico_nome,medico_discord_id)
        VALUES(g_id,row_number,applied,item->>'idade_gestacional',
            p_medico_nome,p_medico_discord_id)
        ON CONFLICT(id_gestacao,numero_consulta) DO UPDATE SET
            data_consulta=EXCLUDED.data_consulta,
            idade_gestacional=EXCLUDED.idade_gestacional,
            medico_nome=EXCLUDED.medico_nome,medico_discord_id=EXCLUDED.medico_discord_id,
            atualizado_em=clock_timestamp();
        changed_visits := changed_visits+1;
    END LOOP;

    FOR item IN SELECT value FROM jsonb_array_elements(p_exames) LOOP
        row_number := (item->>'numero_exame')::integer;
        applied := (item->>'data_realizacao')::date;
        expected := nullif(item->>'expected_updated_at','')::timestamptz;
        IF row_number IS NULL OR row_number NOT BETWEEN 1 AND 7 OR applied IS NULL THEN
            RAISE EXCEPTION 'Exame ou data inválida.';
        END IF;
        SELECT * INTO old_exam FROM public.gestacao_exames
            WHERE id_gestacao=g_id AND numero_exame=row_number FOR UPDATE;
        existed := FOUND;
        IF existed AND old_exam.data_realizacao=applied AND
            coalesce(old_exam.resultado,'')=coalesce(item->>'resultado','') THEN
            CONTINUE;
        END IF;
        IF (existed AND old_exam.atualizado_em IS DISTINCT FROM expected)
            OR (NOT existed AND expected IS NOT NULL) THEN
            RAISE EXCEPTION 'Exame desatualizado. Recarregue a carteirinha.';
        END IF;
        INSERT INTO public.gestacao_exames
          (id_gestacao,numero_exame,data_realizacao,resultado,
           medico_nome,medico_discord_id)
        VALUES(g_id,row_number,applied,item->>'resultado',
            p_medico_nome,p_medico_discord_id)
        ON CONFLICT(id_gestacao,numero_exame) DO UPDATE SET
            data_realizacao=EXCLUDED.data_realizacao,resultado=EXCLUDED.resultado,
            medico_nome=EXCLUDED.medico_nome,medico_discord_id=EXCLUDED.medico_discord_id,
            atualizado_em=clock_timestamp();
        changed_exams := changed_exams+1;
    END LOOP;
    RETURN jsonb_build_object('id_gestacao',g_id,'consultas_alteradas',
        changed_visits,'exames_alterados',changed_exams);
END;
$$;

REVOKE ALL ON FUNCTION public.hp_salvar_vacinacao(jsonb,jsonb,text,text)
    FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.hp_salvar_gestacao(jsonb,jsonb,jsonb,text,text)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.hp_salvar_vacinacao(jsonb,jsonb,text,text)
    TO service_role;
GRANT EXECUTE ON FUNCTION public.hp_salvar_gestacao(jsonb,jsonb,jsonb,text,text)
    TO service_role;

COMMIT;
