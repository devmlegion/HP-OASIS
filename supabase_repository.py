"""Server-only Supabase adapter for the HP-OASIS roleplay records.
A verified Discord identity must be supplied by the authenticated server route.
No key or direct database request belongs in the browser.
"""
import os
import json
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from datetime import date
from uuid import UUID
import re

class RepositoryError(Exception):
    pass

class CourseScheduleConflict(RepositoryError):
    """A known scheduling refusal; the request was not accepted."""

class SurgicalSaleRejection(RepositoryError):
    pass

class SecondCopySaleRejection(RepositoryError):
    """A definitive transaction rejection; refresh receipts before attempting again."""

class CatalogConflict(RepositoryError):
    """A known SQL rejection, not an uncertain network outcome."""

class SupabaseRepository:
    def __init__(self, url=None, key=None, opener=urlopen):
        self.url=(url or os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")
        self.key=key or os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""
        self.opener=opener
        parts=urlsplit(self.url)
        if parts.scheme!="https" or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment or parts.path:
            raise RepositoryError("URL do Supabase não configurada.")
        if not self.key or self.key.startswith("sb_publishable_"): raise RepositoryError("Chave privada do Supabase não configurada.")
        # Legacy service_role uses a JWT; the newer secret key uses apikey only.
        if not self.key.startswith("sb_secret_") and self.key.count(".")!=2: raise RepositoryError("Tipo de chave privada não reconhecido.")

    def _request(self, resource, params=None, payload=None, prefer=None):
        headers={"apikey":self.key,"Accept":"application/json"}
        if not self.key.startswith("sb_secret_"):headers["Authorization"]="Bearer "+self.key
        if prefer:headers["Prefer"]=prefer
        data=None
        if payload is not None:
            data=json.dumps(payload,ensure_ascii=False).encode()
            headers["Content-Type"]="application/json"
        url=self.url+"/rest/v1/"+resource
        if params:url+="?"+urlencode(params)
        req=Request(url,data=data,headers=headers,method="POST" if data is not None else "GET")
        try:
            with self.opener(req,timeout=15) as response:return json.loads(response.read())
        except HTTPError as exc:
            if exc.code==403:
                try:detail=json.loads(exc.read(8192))
                except (ValueError,OSError,AttributeError):detail={}
                if isinstance(detail,dict) and detail.get("code")=="42501" and str(detail.get("message","")).startswith("HP_DISPONIBILIDADE:"):
                    raise PermissionError("Serviço temporariamente bloqueado pela Direção.") from None
            if resource in ("rpc/hp_rh_solicitar_curso","rpc/hp_rh_analisar_curso","rpc/hp_rh_responder_curso") and exc.code==400:
                try:
                    detail=json.loads(exc.read(8192))
                    msg=detail.get("message","")
                    if detail.get("code")=="P0001" and re.fullmatch(r"(?:Instrutor com curso neste intervalo|Horário indisponível para o curso)\. Próximo horário disponível: \d{2}/\d{2}/\d{4} \d{2}:\d{2} \(Brasília\)\.",msg):
                        raise CourseScheduleConflict(msg) from None
                except (ValueError,OSError,AttributeError):pass
            if resource=="rpc/hp_atendimento_pendentes_v1" and exc.code==400:
                try:
                    detail=json.loads(exc.read(8192))
                    if detail.get("code")=="P0001" and detail.get("message") in ("Atendimento protegido ou nao autorizado","Atendimento retomado recentemente","Informe o motivo"):
                        raise RepositoryError(detail["message"]) from None
                except (ValueError,OSError,AttributeError):pass
            if resource in ("rpc/hp_repasse_venda_configurada","rpc/hp_repasse_venda","rpc/hp_admin_alterar_financeiro","rpc/hp_repasse_venda_cirurgia_v1","rpc/hp_repasse_venda_segundas_vias_v1") and exc.code==400:
                try:
                    detail=json.loads(exc.read(8192))
                    if detail.get("code")=="P0001" and detail.get("message","").startswith("HP_SEGUNDA_VIA:"):
                        raise SecondCopySaleRejection("Pendências de segunda via alteradas. Confira e registre novamente.") from None
                    if detail.get("code")=="P0001" and detail.get("message","").startswith("HP_CIRURGIA: "):
                        msg={
                          "HP_CIRURGIA: Laudo ausente, inapto ou utilizado":"Laudo ausente, inapto ou já utilizado. Solicite nova avaliação.",
                          "HP_CIRURGIA: Cargo nao autorizado":"Operação exclusiva da Cirurgia e Direção.",
                          "HP_CIRURGIA: Dados invalidos":"Confira os dados do procedimento.",
                          "HP_CIRURGIA: Consulta psicologica obrigatoria ou cargo nao autorizado":"Consulta psicológica obrigatória ou cargo não autorizado.",
                          "HP_CIRURGIA: Registro cirurgico autorizado obrigatorio":"Confirme a autorização cirúrgica."
                        }.get(detail["message"])
                        if msg: raise SurgicalSaleRejection(msg) from None
                    if detail.get("code")=="P0001" and detail.get("message") in (
                        "Precos ou percentual alterados; atualize o pedido",
                        "Configuracao alterada; atualize o painel",
                        "Painel desatualizado; recarregue antes de registrar"):
                        raise CatalogConflict("Preços ou percentual alterados. Atualize o pedido ou painel antes de continuar.") from None
                except (ValueError, OSError, AttributeError):
                    pass
            if resource in ("rpc/hp_registrar_tipagem_sanguinea_v1","rpc/hp_salvar_vacinacao_v2","rpc/hp_salvar_vacinacao_protocolo_v1","rpc/hp_salvar_gestacao_protocolo_v1") and exc.code==400:
                messages={
                    "Tipagem sanguinea conflitante; consulte a Direcao":"Tipagem sanguínea conflitante; consulte a Direção.",
                    "Data de nascimento divergente da tipagem registrada":"Data de nascimento divergente da tipagem registrada.",
                    "Informe o resultado do teste alergico":"Informe o resultado do teste alérgico.",
                    "Paciente com cadastros duplicados; consulte a Direcao":"Paciente com cadastros duplicados; consulte a Direção.",
                    "Utilize o ID ja cadastrado ou o ID sem zeros iniciais":"Utilize o ID já cadastrado ou o ID sem zeros iniciais.",
                    "Tipagem sanguinea ainda nao registrada":"Realize e registre o exame de sangue antes de salvar a carteira.",
                    "Tipo sanguineo divergente do exame registrado":"Tipo sanguíneo divergente do exame registrado.",
                    "Dados da tipagem invalidos":"Dados da tipagem inválidos.",
                    "Dados da carteira invalidos":"Dados da carteira inválidos.",
                    "Dados anteriores da crianca protegidos":"Dados anteriores da criança protegidos.",
                    "Dados anteriores da gestante protegidos":"Dados anteriores da gestante protegidos.",
                    "Previsao do parto ja registrada e protegida":"Previsão do parto já registrada e protegida.",
                    "Vacina ja registrada e protegida":"Vacina já registrada e protegida.",
                    "Consulta anterior protegida":"Consulta anterior protegida.",
                    "Exame anterior protegido":"Exame anterior protegido.",
                    "Atendimento ja utilizado. Inicie nova consulta":"Atendimento já utilizado. Inicie nova consulta.",
                    "Cadastro divergente ou duplicado. Consulte a Direcao":"Cadastro divergente ou duplicado. Consulte a Direção.",
                }
                try:
                    detail=json.loads(exc.read(8192))
                    if detail.get("code")=="P0001" and detail.get("message") in messages:
                        raise RepositoryError(messages[detail["message"]]) from None
                except (ValueError,OSError,AttributeError):pass
            if resource=="rpc/hp_prontuario_registrar_emissao" and exc.code in (400,409):
                try:
                    detail=json.loads(exc.read(8192))
                    if detail.get("message")=="Laudo de nascimento ja emitido. Solicite segunda via" or (
                        detail.get("code")=="23505" and "hp_birth_original_paciente_uq_v1" in detail.get("message","")
                    ):
                        raise RepositoryError("Laudo de Nascimento já emitido. Solicite segunda via.") from None
                except (ValueError,OSError,AttributeError):pass
            if resource in ("rpc/hp_psicologia_iniciar_v2","rpc/hp_psicologia_estado_v2","rpc/hp_atendimento_iniciar","rpc/hp_atendimento_emitir","rpc/hp_atendimento_finalizar") and exc.code==400:
                messages={
                    "Laudo dentro do prazo de validade":"Laudo dentro do prazo de validade. Aguarde o término do prazo para nova avaliação.",
                    "Laudo de adocao ja emitido. Solicite segunda via":"Laudo de adoção já emitido. Solicite a segunda via.",
                    "Laudo original ja emitido. Selecione somente consulta para reavaliacao":"Laudo original já emitido. Selecione somente consulta para reavaliação.",
                    "Laudo original ja emitido":"Laudo original já emitido. Não é permitido gerar outro.",
                    "Reavaliacao nao gera novo laudo":"Reavaliação não gera novo laudo.",
                    "Laudo original nao localizado":"Laudo original não localizado. Selecione a primeira avaliação e o laudo.",
                    "Estabelecimento anterior divergente":"Estabelecimento anterior divergente do histórico.",
                    "Selecione mudanca de estabelecimento":"Selecione Mudança de estabelecimento.",
                    "Informe estabelecimentos diferentes":"Informe estabelecimentos diferentes.",
                    "Informe o estabelecimento":"Informe o estabelecimento.",
                    "Informe o estabelecimento antes da emissao":"Informe o estabelecimento no protocolo antes da emissão.",
                    "Paciente ja possui atendimento deste tipo em andamento":"Paciente já possui atendimento deste tipo em andamento.",
                    "Atendimento ja concluido. Localize o atendimento original ou consulte a Direcao":"Atendimento já concluído. Localize o atendimento original ou consulte a Direção.",
                    "Atendimentos pendentes duplicados. Consulte a Direcao":"Atendimentos pendentes duplicados. Consulte a Direção.",
                }
                try:
                    detail=json.loads(exc.read(8192))
                    if detail.get("code")=="P0001" and detail.get("message") in messages:
                        raise RepositoryError(messages[detail["message"]]) from None
                except (ValueError,OSError,AttributeError):pass
            raise RepositoryError("Não foi possível acessar o histórico no Supabase.") from None
        except (OSError,ValueError):
            # Never expose credentials, URL, or private database error details.
            raise RepositoryError("Não foi possível acessar o histórico no Supabase.") from None

    @staticmethod
    def _id(value):
        value=str(value or "").strip()
        if not value or len(value)>80:raise ValueError("Informe um ID válido.")
        return value

    @staticmethod
    def _doctor(identity):
        # The caller must derive these fields from the authenticated Discord session.
        if not isinstance(identity,dict) or not identity.get("discord_id") or not identity.get("name"):
            raise ValueError("Profissional não autenticado.")
        return {"p_medico_nome":str(identity["name"]),"p_medico_discord_id":str(identity["discord_id"])}

    def vaccination(self,id_crianca):
        id_crianca=self._id(id_crianca)
        rows=self._request("pacientes",{"id_crianca":"eq."+id_crianca,"select":"*","limit":1})
        if not rows:return None
        patient=rows[0]
        vaccinations=self._request("vacinacoes",{"id_crianca":"eq."+id_crianca,"select":"numero_vacina,data_aplicacao,observacoes,medico_nome,atualizado_em","order":"numero_vacina.asc"})
        fields={"id_crianca":patient["id_crianca"],"nome_crianca":patient["nome_crianca"],"nascimento_crianca":patient["data_nascimento"],"sexo_crianca":patient["sexo"],"responsavel":patient["responsavel_legal"],"id_responsavel":patient["id_responsavel"],"parentesco":patient["parentesco"],"telefone_responsavel":patient["telefone_responsavel"]}
        fields.update(tipo_sanguineo=patient.get("tipo_sanguineo") or "",alergias=patient.get("alergias") or "",tipagem_id=patient.get("tipagem_id"))
        for record in vaccinations:
            i=record["numero_vacina"]-1
            if not 0<=i<13:continue
            fields[f"vacina_data_{i}"]=record["data_aplicacao"]
            fields[f"vacina_obs_{i}"]=record.get("observacoes") or ""
            fields[f"vacina_medico_{i}"]=record["medico_nome"]
            fields[f"vacina_rev_{i}"]=record.get("atualizado_em","")
        return fields

    def pregnancy(self,id_gestante):
        id_gestante=self._id(id_gestante)
        patients=self._request("gestantes",{"id_gestante":"eq."+id_gestante,"select":"*","limit":1})
        if not patients:return None
        patient=patients[0]
        records=self._request("gestacoes",{"id_gestante":"eq."+id_gestante,"status":"eq.ativa","select":"id,previsao_parto","limit":1})
        fields={"nome":patient["nome_gestante"],"id":id_gestante,"telefone":patient["telefone"]}
        if not records:
            return {"fields":fields,"gestacao_id":None}
        gestation=records[0];key=gestation["id"]
        fields["previsao_parto"]=gestation["previsao_parto"]
        fields["gestacao_id"]=str(key)
        visits=self._request("gestacao_consultas",{"id_gestacao":"eq."+str(key),"select":"numero_consulta,data_consulta,idade_gestacional,atualizado_em","order":"numero_consulta.asc"})
        exams=self._request("gestacao_exames",{"id_gestacao":"eq."+str(key),"select":"numero_exame,data_realizacao,resultado,atualizado_em","order":"numero_exame.asc"})
        for visit in visits:
            i=visit["numero_consulta"]-1
            if not 0<=i<9:continue
            fields[f"gest_consulta_data_{i}"]=visit["data_consulta"]
            fields[f"gest_consulta_idade_{i}"]=visit.get("idade_gestacional") or ""
            fields[f"gest_consulta_rev_{i}"]=visit.get("atualizado_em","")
        for exam in exams:
            i=exam["numero_exame"]-1
            if not 0<=i<7:continue
            fields[f"gest_exame_data_{i}"]=exam["data_realizacao"]
            fields[f"gest_exame_resultado_{i}"]=exam.get("resultado") or ""
            fields[f"gest_exame_rev_{i}"]=exam.get("atualizado_em","")
        return {"fields":fields,"gestacao_id":key}

    @staticmethod
    def _date(value):
        value=str(value or "").strip()
        if value:date.fromisoformat(value)
        return value

    def register_blood_type(self,values,identity):
        from clinical_documents import BLOOD_TYPES
        blood=values.get("tipo_sanguineo")
        if blood not in BLOOD_TYPES:raise ValueError("Selecione o tipo sanguíneo.")
        result=self._request("rpc/hp_registrar_tipagem_sanguinea_v1",payload={
            "p_paciente":self._id(values.get("id")),"p_nome":str(values.get("nome","")).strip(),
            "p_nascimento":self._date(values.get("nascimento")),"p_coleta":self._date(values.get("data_coleta")),
            "p_tipo":blood,**self._doctor(identity)})
        if not isinstance(result,dict) or result.get("tipo_sanguineo")!=blood or not result.get("id_paciente"):
            raise RepositoryError("Registro da tipagem não confirmado.")
        return result

    def save_vaccination(self,values,identity,protocol_id=None):
        # Use an atomic SQL function rather than independent writes: the record and
        # its audit entry must succeed or roll back together.
        keys=("id_crianca","nome_crianca","nascimento_crianca","sexo_crianca","responsavel","id_responsavel","parentesco","telefone_responsavel","tipo_sanguineo","alergias")
        patient={key:str(values.get(key,"")).strip() for key in keys}
        if any(not value for value in patient.values()):raise ValueError("Preencha todos os dados da criança e do responsável.")
        from clinical_documents import BLOOD_TYPES
        if patient["tipo_sanguineo"] not in BLOOD_TYPES or len(patient["alergias"])>60:raise ValueError("Informe a tipagem e o resultado do teste alérgico (até 60 caracteres).")
        self._id(patient["id_crianca"]);self._date(patient["nascimento_crianca"])
        rows=[]
        for i in range(13):
            applied=self._date(values.get(f"vacina_data_{i}"))
            if not applied:continue
            rows.append({"numero_vacina":i+1,"data_aplicacao":applied,"observacoes":str(values.get(f"vacina_obs_{i}",""))[:25],"expected_updated_at":values.get(f"vacina_rev_{i}") or None})
        rpc="rpc/hp_salvar_vacinacao_protocolo_v1" if protocol_id else "rpc/hp_salvar_vacinacao_v2"
        return self._request(rpc,payload={"p_paciente":patient,"p_vacinas":rows,**self._doctor(identity),**({"p_atendimento":protocol_id} if protocol_id else {})})

    def save_pregnancy(self,values,identity,protocol_id=None):
        patient={key:str(values.get(key,"")).strip() for key in ("id","nome","telefone","previsao_parto")}
        if any(not value for value in patient.values()):raise ValueError("Preencha os dados da gestante e a previsão do parto.")
        self._id(patient["id"]);self._date(patient["previsao_parto"])
        patient["gestacao_id"]=values.get("gestacao_id") or None
        visits=[];exams=[]
        for i in range(9):
            applied=self._date(values.get(f"gest_consulta_data_{i}"))
            if applied:visits.append({"numero_consulta":i+1,"data_consulta":applied,"idade_gestacional":str(values.get(f"gest_consulta_idade_{i}","")),"expected_updated_at":values.get(f"gest_consulta_rev_{i}") or None})
        for i in range(7):
            applied=self._date(values.get(f"gest_exame_data_{i}"))
            if applied:exams.append({"numero_exame":i+1,"data_realizacao":applied,"resultado":str(values.get(f"gest_exame_resultado_{i}","")),"expected_updated_at":values.get(f"gest_exame_rev_{i}") or None})
        rpc="rpc/hp_salvar_gestacao_protocolo_v1" if protocol_id else "rpc/hp_salvar_gestacao"
        return self._request(rpc,payload={"p_gestante":patient,"p_consultas":visits,"p_exames":exams,**self._doctor(identity),**({"p_atendimento":protocol_id} if protocol_id else {})})


    # Immutable emission snapshots, limited to the four reprintable document types.
    @staticmethod
    def _document_type(kind):
        if kind not in ("adoption","birth","apprentice","vaccination"):
            raise ValueError("Documento sem segunda via disponível.")
        return kind

    @staticmethod
    def _eq_text(value):
        # A top-level equality filter takes the literal value. _request URL-encodes it.
        return "eq."+value

    def save_emitted_document(self,record):
        self._document_type(record["tipo_documento"])
        self._id(record["id_paciente"])
        rows=self._request("documentos_emitidos",{"select":"id"},payload=record,prefer="return=representation")
        if not isinstance(rows,list) or len(rows)!=1 or not rows[0].get("id"):
            raise RepositoryError("Não foi possível confirmar o registro da emissão original.")
        return rows[0]["id"]

    def search_emitted_documents(self,kind,patient_id,offset=0):
        kind=self._document_type(kind);patient_id=self._id(patient_id)
        if type(offset) is not int or not 0<=offset<=100000:raise ValueError("Página inválida.")
        rows=self._request("documentos_emitidos",{"tipo_documento":"eq."+kind,"id_paciente":self._eq_text(patient_id),"select":"id,nome_paciente,medico_nome,emitido_em","order":"emitido_em.desc,id.desc","limit":51,"offset":offset})
        return {"documents":rows[:50],"more":len(rows)>50}

    def get_emitted_document(self,kind,patient_id,document_id):
        kind=self._document_type(kind);patient_id=self._id(patient_id)
        try:document_id=str(UUID(str(document_id)))
        except (ValueError,TypeError,AttributeError):raise ValueError("Selecione um documento original válido.") from None
        rows=self._request("documentos_emitidos",{"id":"eq."+document_id,"tipo_documento":"eq."+kind,"id_paciente":self._eq_text(patient_id),"select":"*","limit":1})
        if not rows:return None
        row=rows[0]
        if row.get("id")!=document_id or row.get("tipo_documento")!=kind or row.get("id_paciente")!=patient_id:
            raise RepositoryError("Registro original inconsistente.")
        return row
