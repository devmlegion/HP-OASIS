const data = [
  { category: "Itens de Cura", icon: "bandage", items: [
    ["Bandagem", 410], ["Atadura", 530], ["Kit Médico", 1170]
  ]},
  { category: "Medicamentos", icon: "pill", items: [
    ["Sinkaulmy", 470], ["Analgésico", 585], ["Ritmoneury", 530], ["Antialérgico", 585]
  ]},
  { category: "Itens Médicos", displayName: "Equipamentos Médicos", icon: "firstAidKit", items: [
    ["Relógio HP", 7500],
    /* HP_ADMIN_ITEMS_BEGIN */
    ["Teste de Gravidez", 500, "NÃO VENDER"],
    ["Balão Azul", 1000, "NÃO VENDER"], ["Balão Rosa", 1000, "NÃO VENDER"]
    /* HP_ADMIN_ITEMS_END */
  ]},
  /* HP_ADMIN_BEGIN */
  { category: "Exames Clínicos", icon: "microscope", access: "Apenas médicos", items: [
    ["Exame de Sangue", 5000], ["Exame de Urina", 5000], ["Teste Alérgico", 10000],
    ["Amniocentese", 15000], ["Toxoplasmose", 15000], ["Teste de DNA", 50000]
  ]},
  { category: "Consultas Médicas", icon: "stethoscope", access: "Apenas médicos", groups: [
    { title: "Psicologia", icon: "brain", items: [
      ["Consulta ( Psicólogo )", 10000], ["Laudo Psicológico – Porte de Armas", 30000],
      ["Laudo Psicológico – Adoção", 40000], ["Laudo Psicológico – Jovem Aprendiz", 10000]
      /* HP_SURGERY_BEGIN */
      , ["Laudo Psicológico – Avaliação Pré-Cirúrgica", 20000]
      /* HP_SURGERY_END */
    ]},
    { title: "Obstetrícia", icon: "pregnant", items: [
      ["Consulta ( Obstetra )", 10000], ["Pré-Natal", 5000], ["Teste Beta HCG ( gravidez )", 10000],
      ["Parto Normal", 50000], ["Parto Cesárea", 40000], ["Parto Fora do Hospital", 65000]
    ]},
    { title: "Pediatria", icon: "baby", items: [
      ["Consulta ( Pediatra )", 10000], ["Carteira de Vacinação", 10000], ["Vacina (cada)", 1500]
    ]}
    /* HP_SURGERY_BEGIN */
    , { title: "Cirurgia", icon: "scalpel", items: [
      ["Mudança de Gênero", 100000], ["Crescimento", 100000], ["Plástica Facial", 100000]
    ]}
    /* HP_SURGERY_END */
  ]},
  { category: "Documentos HP", displayName: "Documentos HP-SUL", icon: "fileText", access: "Apenas administração e Direção", items: [
    ["2ª Via Laudo de Nascimento", 30000],
    ["2ª Via Laudo Psicológico – Jovem Aprendiz", 40000],
    ["2ª Via Laudo Psicológico – Adoção", 60000],
    ["2ª Via Carteira de Vacinação", 40000]
  ]}
  /* HP_ADMIN_END */
];

let hpClinicalPending=0;
let hpAvailability=new Set(),hpAvailabilityLoaded=false,hpAvailabilityBusy=false,hpAvailabilityAdminBusy=false,hpAvailabilitySequence=0;
let hpDocumentPerms={};
let hpAwardCurrent=null,hpAwardCanManage=false,hpAwardRequest=null;
function hpAwardName(d){
  const name=String(d?.nome||"").trim(),id=String(d?.id_cidade||"").trim();
  return id&&!name.endsWith("| "+id)?name+" | "+id:name;
}
function hpAwardMonth(d){
  const value=new Date(d.mes_referencia+"T12:00:00-03:00");
  return new Intl.DateTimeFormat("pt-BR",{month:"long",year:"numeric",timeZone:"America/Sao_Paulo"}).format(value);
}
function syncMonthlyAwardVisibility(){
  const el=document.getElementById("hpMonthlyAward");
  if(!el)return;
  el.hidden=!hpAwardCurrent||hpAwardCurrent.oculto||selectedCategoryIndex!==null;
  if(!el.hidden){
    const monthDate=new Date(hpAwardCurrent.mes_referencia+"T12:00:00-03:00");
    const monthLabel=new Intl.DateTimeFormat("pt-BR",{month:"long",timeZone:"America/Sao_Paulo"}).format(monthDate).toUpperCase();
    const shortMonth=new Intl.DateTimeFormat("pt-BR",{month:"short",timeZone:"America/Sao_Paulo"}).format(monthDate).replace(/\./g,"").toUpperCase();
    const year=hpAwardCurrent.mes_referencia.slice(0,4);
    document.getElementById("hpAwardMonth").textContent="DESTAQUE DO MÊS · "+monthLabel+" "+year;
    document.getElementById("hpAwardMonthCompact").textContent="DESTAQUE DO MÊS · "+shortMonth+"/"+year;
    document.getElementById("hpAwardName").textContent=hpAwardName(hpAwardCurrent);
  }
}
function applyMonthlyAward(d){
  const changed=hpAwardCanManage!==(d.gerenciar===true);
  hpAwardCanManage=d.gerenciar===true;hpAwardCurrent=d.destaque||null;
  syncMonthlyAwardVisibility();
  if(changed&&data[selectedCategoryIndex]?.administration)renderCatalog();
}
async function refreshMonthlyAward(){
  if(hpAwardRequest||document.hidden||location.pathname!=="/painel")return;
  hpAwardRequest=(async()=>{try{
    const d=await (await documentControlRequest({action:"monthly_award_get"})).json();applyMonthlyAward(d);
  }catch(e){/* Optional tribute never blocks the calculator or other services. */}})();
  try{await hpAwardRequest;}finally{hpAwardRequest=null;}
}
function monthlyAwardCard(){
  return hpAwardCanManage?'<button type="button" class="specialty-card" data-monthly-award><span class="specialty-card-icon">'+categoryIcon("trophy")+'</span><span class="specialty-card-copy"><strong>Destaque do mês</strong><small>Consultar histórico e visibilidade</small></span><span class="specialty-card-arrow">→</span></button>':"";
}
async function openMonthlyAwardAdmin(){
  if(!hpAwardCanManage)return;
  const overlay=documentControlModal("Destaque do mês","Exclusivo do Diretor",'<div data-award-admin-list></div><p role="status" data-award-admin-status></p>');
  const list=overlay.querySelector("[data-award-admin-list]"),status=overlay.querySelector("[data-award-admin-status]");
  let busy=false;
  async function load(payload){
    if(busy)return;busy=true;status.textContent="Consultando…";list.querySelectorAll("button").forEach(b=>b.disabled=true);
    try{
      const d=await (await documentControlRequest(payload)).json();if(documentControlOverlay!==overlay)return;
      if(!d.gerenciar)throw new Error("Acesso não autorizado.");
      applyMonthlyAward(d);
      const current=d.destaque;if(!current){list.textContent="Nenhum destaque mensal registrado.";return;}
      const row=document.createElement("section");row.className="finance-card";
      const title=document.createElement("strong");title.textContent=hpAwardName(current);
      const month=document.createElement("p");month.textContent=hpAwardMonth(current)+" · "+(current.oculto?"Oculto":"Visível");
      const b=document.createElement("button");b.type="button";b.className="patient-submit-btn";b.textContent=current.oculto?"Restaurar homenagem":"Ocultar homenagem";
      b.addEventListener("click",()=>{
        if(busy)return;b.disabled=true;
        const confirm=document.createElement("div");confirm.className="patient-form-actions";
        const cancel=document.createElement("button"),ok=document.createElement("button");
        cancel.type=ok.type="button";cancel.className="patient-cancel-btn";ok.className="patient-submit-btn";
        cancel.textContent="Voltar";ok.textContent=current.oculto?"Confirmar restauração":"Confirmar ocultação";
        cancel.addEventListener("click",()=>{confirm.remove();b.disabled=false;});
        ok.addEventListener("click",()=>load({action:"monthly_award_visibility",month:current.mes_referencia,hidden:!current.oculto}));
        confirm.append(cancel,ok);row.append(confirm);
      });
      row.append(title,month,b);list.replaceChildren(row);
      const heading=document.createElement("h3");heading.textContent="Histórico";list.append(heading);
      (d.historico||[]).forEach(h=>{const item=document.createElement("div");item.className="finance-card";item.textContent=hpAwardMonth(h)+" · "+hpAwardName(h);list.append(item);});
      status.textContent="";
    }catch(e){if(documentControlOverlay===overlay)status.textContent=e.message;}
    finally{busy=false;if(documentControlOverlay===overlay)list.querySelectorAll("button").forEach(b=>b.disabled=false);}
  }
  await load({action:"monthly_award_history"});
}

const hpCourses = typeof HP_COURSES === "undefined" ? [] : HP_COURSES;
const hpCourseDirection=typeof HP_RH_DIRECTION!=="undefined"?HP_RH_DIRECTION:typeof HP_SIGNATURE_ROLES!=="undefined"&&HP_SIGNATURE_ROLES.some(r=>["director","directress"].includes(r));
if (hpCourses.length||hpCourseDirection) data.push({category:"Formação e Certificação",icon:"graduationCap",access:hpCourses.length?"APENAS INSTRUTORES":"DIREÇÃO",courses:hpCourses,specialties:[],items:[]});
data.push({category:"Recursos Humanos",icon:"users",rh:true,items:[]});
const hpFinancialAccess = typeof HP_ACCESS_LEVEL !== "undefined" && ["admin","pharmacy"].includes(HP_ACCESS_LEVEL);
const hpDirectionAccess = hpFinancialAccess && HP_ACCESS_LEVEL==="admin" && typeof HP_SIGNATURE_ROLES!=="undefined" && HP_SIGNATURE_ROLES.some(r=>["director","directress"].includes(r));
if(hpDirectionAccess) data.push({category:"Painel Administrativo",icon:"settings",administration:true,access:"APENAS DIREÇÃO",items:[]});
const quantities = {};
const hpCopyItems = {"birth":"2ª Via Laudo de Nascimento","apprentice":"2ª Via Laudo Psicológico – Jovem Aprendiz","adoption":"2ª Via Laudo Psicológico – Adoção","vaccination":"2ª Via Carteira de Vacinação"};
const hpCopyNames=new Set(Object.values(hpCopyItems));
let hpCopyPending=[],hpCopyPendingLoaded=false,hpCopyPendingRequest=null;
async function refreshCopyPendings(){
  if(hpDocumentPerms.segunda_via_documentos!==true||!hpFinancialAccess)return;
  if(hpCopyPendingRequest)return hpCopyPendingRequest;
  hpCopyPendingRequest=(async()=>{
    try{
      const r=await financialRequest({action:"second_copy_pending"});
      if(!Array.isArray(r.rows)||r.rows.some(x=>!hpCopyNames.has(x.nome)||typeof x.documento_id!=="string")||new Set(r.rows.map(x=>x.documento_id)).size!==r.rows.length)throw new Error("Pendências inválidas");
      if(catalogLocked()||hpDocumentPerms.segunda_via_documentos!==true)return;
      const changed=JSON.stringify(hpCopyPending)!==JSON.stringify(r.rows);
      hpCopyPending=r.rows;hpCopyPendingLoaded=true;if(changed)render();
    }catch(e){hpCopyPendingLoaded=false;}
  })();
  try{await hpCopyPendingRequest;}finally{hpCopyPendingRequest=null;}
}
let catalogSnapshot=null, catalogLoading=false, catalogFailure="", saleUncertain=false;
let catalogRate=hpFinancialAccess?null:30;
const catalogReady=()=>!hpFinancialAccess||catalogSnapshot!==null;
const cents=v=>Math.round(Number(v)*100);
const orderHasItems=()=>hpCopyPending.length>0||Object.values(quantities).some(q=>q>0);
const catalogLocked=()=>financeSaleBusy||saleUncertain;
async function financialRequest(payload){
  const r=await fetch("/api/repasse",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
  const d=await r.json().catch(()=>null);
  if(!r.ok||!d){const e=new Error(d?.message||"Não foi possível concluir. Tente novamente.");e.code=d?.code;e.http=r.status;throw e;}
  return d;
}
function syncCatalogNotice(){
  const notice=document.querySelector(".institutional-notice span:last-child");
  if(notice&&hpFinancialAccess)notice.textContent=catalogReady()?"Novo REPASSE de "+catalogRate+"% ao Painel.":catalogFailure||"Consultando preços e percentual de repasse…";
  if(discountInput){discountInput.value=catalogRate===null?"":String(catalogRate);discountInput.setAttribute("aria-label",catalogRate===null?"Percentual indisponível":"Percentual do repasse: "+catalogRate+" por cento");}
}
function applyCatalogSnapshot(d){
  // A slow background response must never roll back newer confirmed prices.
  if(catalogSnapshot&&Number.isSafeInteger(d?.versao)&&d.versao<catalogSnapshot.versao)return;
  const items=allItems();
  if(!Number.isSafeInteger(d?.versao)||d.versao<1||!Number.isInteger(d.percentual_repasse)||d.percentual_repasse<1||d.percentual_repasse>99||!Array.isArray(d.itens)||d.itens.length!==items.length)throw new Error("Catálogo inconsistente. Informe a direção.");
  const prices=new Map(d.itens.map(i=>[i.nome,i]));
  if(prices.size!==items.length||items.some(i=>{const p=prices.get(i.name);return !p||!/^\d{1,10}\.\d{2}$/.test(p.preco)||Number(p.preco)<=0||p.categoria!==i.category||(p.grupo||null)!==i.group;}))throw new Error("Catálogo inconsistente. Informe a direção.");
  for(const category of data)for(const group of category.groups||[category])for(const row of group.items||[])row[1]=Number(prices.get(row[0]).preco);
  catalogSnapshot=d;catalogRate=d.percentual_repasse;catalogFailure="";
}
async function refreshCatalog(force=false){
  if(!hpFinancialAccess||catalogLoading||catalogLocked()||(!force&&catalogSnapshot&&orderHasItems()))return false;
  const oldVersion=catalogSnapshot?.versao,oldFailure=catalogFailure;
  catalogLoading=true;
  try{const d=await financialRequest({action:"catalog"});if(catalogLocked()||(!force&&catalogSnapshot&&orderHasItems()))return false;applyCatalogSnapshot(d);return true;}
  catch(e){catalogSnapshot=null;catalogRate=null;catalogFailure="Catálogo indisponível. Tente atualizar.";return false;}
  finally{catalogLoading=false;syncCatalogNotice();if(force||oldVersion!==catalogSnapshot?.versao||oldFailure!==catalogFailure)render();}
}
function catalogRetryMarkup(){return '<div class="catalog-retry" role="status">'+escapeHTML(catalogFailure||"Consultando catálogo…")+' <button type="button" class="finance-button" data-action="catalog-retry" '+(catalogLoading?"disabled":"")+'>Atualizar preços</button></div>';}

let financeSaleBusy = false;
const catalog = document.getElementById("catalog");
const categorySidebar = document.getElementById("categorySidebar");
const categoryWorkspace = document.getElementById("categoryWorkspace");
const totalElement = document.getElementById("total");
const summaryOverlay = document.getElementById("summaryOverlay");
const discountInput = document.getElementById("discountPercent");
const themeToggle = document.getElementById("themeToggle");

let selectedCategoryIndex = null;
let selectedSpecialtyIndex = null;
let rhPermissionsRequest=null;
let hpCourseNotices=null, hpNoticeVersion=0, hpNoticeApplied=0;
let hpAdmissionPending=0,hpAdmissionApplied=0,hpProgressionPending=0,hpProgressionApplied=0;
let hpNoticeWatermark=null, hpNoticeToastTimer=null, hpPendingToast=null;
const hpNoticeWatermarkIds=new Set();
const HP_NOTICE_TITLES={
  curso_solicitado:"Nova solicitação de curso",curso_agendado:"Curso confirmado",
  curso_reagendamento_proposto:"Novo horário proposto",curso_reagendamento_aceito:"Novo horário aceito",
  curso_reagendamento_recusado:"Novo horário recusado",curso_cancelado:"Solicitação cancelada",
  curso_recusado:"Solicitação recusada",curso_aprovado:"Curso aprovado",curso_reprovado:"Curso reprovado",
  curso_certificado_emitido:"Certificado emitido",
  especializacao_estagio_solicitado:"Estágio supervisionado solicitado",
  especializacao_supervisor_designado:"Você foi designado como supervisor",
  especializacao_estagio_aceito:"Acompanhamento supervisionado aceito",
  especializacao_laudo_enviado:"Laudo supervisionado enviado",
  especializacao_prova_disponivel:"Prova teórica disponível",
  especializacao_resultado_teorico:"Resultado da prova teórica"
};

function rhNoticeAuthorRole(n){
  if(n.cancelamento_exoneracao===true)return "RH";
  if(["especializacao_prova_disponivel","especializacao_resultado_teorico"].includes(n.tipo))return "Sistema";
  if(n.formacao_id)return "Responsável";
  if(["curso_solicitado","curso_reagendamento_aceito","curso_reagendamento_recusado","curso_cancelado","especializacao_estagio_solicitado"].includes(n.tipo))return "Aluno";
  if(n.tipo==="especializacao_supervisor_designado")return "Direção";
  if(["especializacao_estagio_aceito","especializacao_laudo_enviado"].includes(n.tipo))return "Supervisor";
  if(specializationIcons[n.curso_codigo]&&["curso_aprovado","curso_reprovado","curso_certificado_emitido"].includes(n.tipo))return "Direção";
  return "Instrutor";
}
function rhNoticeTitle(n, fallback="Notificação"){
  if(n?.cancelamento_exoneracao===true)return "Curso cancelado por exoneração";
  if(n?.tipo==="especializacao_resultado_teorico")return n.acertos_teoricos>=6?"Prova teórica aprovada":"Prova teórica abaixo da média";
  if(n?.tipo==="curso_aprovado"&&n.destino==="direcao"&&n.exige_acao===true)
    return "Certificado pendente de emissão";
  return HP_NOTICE_TITLES[n?.tipo]||fallback;
}

const money = value => Number(value).toLocaleString("pt-BR", {
  style: "currency", currency: "BRL", minimumFractionDigits: 2
});

const escapeHTML = value => String(value).replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[c]);

// Notification badges are separate from category rendering and financial orders.
function rhNoticeCount(kind){
  if(kind==="admission")return hpAdmissionPending+hpProgressionPending;
  if(!hpCourseNotices)return kind==="total"?hpAdmissionPending+hpProgressionPending:0;
  if(kind==="staff_formacao")return hpCourseNotices.formacao_staff;
  if(kind==="staff_especializacao")return hpCourseNotices.especializacao_staff;
  return kind==="courses"?hpCourseNotices.total:kind==="student"?hpCourseNotices.aluno:kind==="staff"?hpCourseNotices.instrutor+hpCourseNotices.direcao:hpCourseNotices.aluno+hpAdmissionPending+hpProgressionPending;
}
function rhNoticeBadge(kind){
  const count=rhNoticeCount(kind);
  return `<span class="rh-notice-badge" data-rh-notice-count="${kind}" ${count?"":"hidden"} aria-label="${count} notificações">${count>99?"99+":count||""}</span>`;
}
function rhUpdateNoticeBadges(){
  document.querySelectorAll("[data-rh-notice-count]").forEach(el=>{
    const count=rhNoticeCount(el.dataset.rhNoticeCount);
    el.hidden=!count;el.textContent=count>99?"99+":count||"";
    el.setAttribute("aria-label",count+" notificações");
  });
}
function rhApplyProgressionCount(value,version){
  if(!Number.isInteger(value)||value<0||version<hpProgressionApplied)return;
  hpProgressionApplied=version;hpProgressionPending=value;rhUpdateNoticeBadges();
}
function rhApplyAdmissionCount(value,version){
  if(version<hpAdmissionApplied||!Number.isSafeInteger(value)||value<0)return;
  hpAdmissionApplied=version;hpAdmissionPending=value;rhUpdateNoticeBadges();
}
function rhShowNoticeToast(){
  if(document.hidden||!hpPendingToast||!hpCourseNotices?.total)return;
  const n=hpPendingToast;hpPendingToast=null;
  let toast=document.querySelector("#rh-notice-toast");
  if(!toast){
    toast=document.createElement("aside");toast.id="rh-notice-toast";toast.className="rh-notice-toast";
    toast.innerHTML='<span class="rh-notice-toast-icon" aria-hidden="true">🔔</span><div class="rh-notice-toast-copy"><strong></strong><p role="status" aria-live="polite"></p><button type="button" data-rh-toast-open>Ver notificações</button></div><button type="button" class="rh-notice-toast-close" aria-label="Dispensar alerta">×</button>';
    toast.querySelector(".rh-notice-toast-close").addEventListener("click",()=>{toast.hidden=true;});
    toast.querySelector("[data-rh-toast-open]").addEventListener("click",()=>{
      if(document.body.classList.contains("modal-open")&&document.querySelector(".rh-course-overlay")?.hidden){
        toast.querySelector("p").textContent="Feche a janela atual para consultar os avisos.";return;
      }
      document.dispatchEvent(new CustomEvent("hp-rh-notifications-open",{detail:{destination:toast.dataset.destination,group:toast.dataset.group}}));toast.hidden=true;
    });
    document.body.append(toast);
  }
  toast.dataset.destination=n.destino||"aluno";
  toast.dataset.group=n.group||"formacao";
  toast.querySelector("strong").textContent=n.title;
  toast.querySelector("p").textContent=n.message;
  toast.hidden=false;clearTimeout(hpNoticeToastTimer);
  hpNoticeToastTimer=setTimeout(()=>{toast.hidden=true;},10000);
}
function rhApplyNoticeSummary(data,version){
  if(!data||version<hpNoticeApplied||!Array.isArray(data.notificacoes)||!["total","aluno","instrutor","direcao","formacao_staff","especializacao_staff"].every(k=>Number.isSafeInteger(data[k])&&data[k]>=0)||data.formacao_staff+data.especializacao_staff!==data.instrutor+data.direcao||data.total!==data.aluno+data.instrutor+data.direcao)return;
  hpNoticeApplied=version;
  const first=hpCourseNotices===null;
  const rows=data.notificacoes,latest=Math.max(0,...rows.map(r=>Date.parse(r.registrado_em)||0));
  const fresh=first?rows:rows.filter(r=>{
    const date=Date.parse(r.registrado_em)||0;
    return date>hpNoticeWatermark||(date===hpNoticeWatermark&&!hpNoticeWatermarkIds.has(r.id));
  });
  if(latest>(hpNoticeWatermark||0))hpNoticeWatermarkIds.clear();
  hpCourseNotices=data;hpNoticeWatermark=Math.max(hpNoticeWatermark||0,latest);
  rows.forEach(r=>{if((Date.parse(r.registrado_em)||0)===hpNoticeWatermark)hpNoticeWatermarkIds.add(r.id);});
  rhUpdateNoticeBadges();
  const staffFresh=fresh.filter(r=>r.destino!=="aluno");
  if(staffFresh.length){
    const n=staffFresh[0];
    hpPendingToast={destino:n?.destino,group:specializationIcons[n?.curso_codigo]?"especializacao":"formacao",title:first?"Notificações de cursos":staffFresh.length===1?rhNoticeTitle(n,"Nova notificação"):"Novas notificações de cursos",
      message:first?(data.instrutor+data.direcao)+" notificação(ões) aguardando sua atenção.":staffFresh.length===1?(n.curso+" · "+n.funcionario_nome):staffFresh.length+" novas notificações."};
  }else if(!data.total){hpPendingToast=null;const toast=document.querySelector("#rh-notice-toast");if(toast)toast.hidden=true;}
  rhShowNoticeToast();
  void hpStudentNoticeSync(data,version);
  document.dispatchEvent(new CustomEvent("hp-rh-notifications-updated"));
}
async function rhNoticeRequest(payload){
  const response=await fetch("/api/rh/presence",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
  const d=await response.json().catch(()=>({}));if(!response.ok)throw new Error(d.message||"Não foi possível consultar as notificações.");return d;
}
async function rhRefreshNotices(){
  const version=++hpNoticeVersion;
  try{const d=await rhNoticeRequest({action:"notifications_list",offset:0});rhApplyNoticeSummary(d,version);return true;}catch(_){return false;}
}


// Student action reminders are separate from staff toasts and never acknowledge an action.
const HP_STUDENT_REMIND_MS=15*60*1000;
let hpStudentRows=[],hpStudentReadyVersion=0,hpStudentNoticeEpoch=0,hpStudentOverlay=null,hpStudentCurrent=null,hpStudentAckBusy=false,hpStudentOpener=null;
const hpStudentSnoozes=new Map();
const hpStudentDate=value=>value?new Date(value).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo",dateStyle:"short",timeStyle:"short"}):"";
function hpStudentNoticeCopy(n){
  const specialization=!!specializationIcons[n.curso_codigo];
  const text={
    curso_agendado:specialization?"Sua solicitação foi confirmada. Acompanhe as etapas da especialização.":"Sua formação foi confirmada. Confira o horário e as orientações.",
    curso_reagendamento_proposto:"Você precisa aceitar ou recusar o novo horário para dar continuidade à solicitação.",
    curso_recusado:"Sua solicitação foi recusada. Consulte os detalhes.",
    curso_aprovado:specialization?"Sua especialização foi aprovada. Acompanhe a emissão do certificado.":"Sua formação foi aprovada. Acompanhe a emissão do certificado.",
    curso_reprovado:"Consulte o resultado e as orientações da sua solicitação.",
    curso_certificado_emitido:"Seu certificado foi emitido. Consulte sua formação.",
    especializacao_prova_disponivel:"A prova teórica está disponível. Acesse sua solicitação para realizá-la.",
    especializacao_resultado_teorico:"Próxima etapa: solicitar estágio supervisionado. O resultado definitivo depende das etapas restantes.",
    especializacao_supervisor_designado:"Um supervisor foi designado. Aguarde o aceite do acompanhamento.",
    especializacao_estagio_aceito:"O supervisor aceitou o acompanhamento. Consulte sua solicitação para acompanhar o estágio.",
    especializacao_laudo_enviado:"A avaliação prática foi encaminhada à Direção. Aguarde a decisão final."
  };
  return text[n.tipo]||"Consulte sua solicitação para acompanhar o andamento.";
}
function hpStudentSelectNotice(rows,snoozes,now){
  return rows.filter(n=>(snoozes.get(n.id)||0)<=now&&(!n.exige_acao||!blockedCourse(n.curso_codigo)))
    .sort((a,b)=>Number(b.exige_acao)-Number(a.exige_acao)||Date.parse(b.registrado_em)-Date.parse(a.registrado_em)||b.id.localeCompare(a.id))[0]||null;
}
async function hpStudentNoticeSync(data,version){
  const epoch=++hpStudentNoticeEpoch;
  let rows=data.notificacoes.filter(n=>n.destino==="aluno");
  try{
    // Heartbeat returns only one page; page the student's own inbox when needed.
    if(rows.length!==data.aluno){
      rows=[];let offset=0;
      for(;;){
        const d=await rhNoticeRequest({action:"notifications_list",destination:"student",offset});
        if(epoch!==hpStudentNoticeEpoch)return;
        if(!Array.isArray(d.notificacoes)||d.notificacoes.some(n=>n.destino!=="aluno"))return;
        rows.push(...d.notificacoes);
        if(!d.mais)break;
        if(!Number.isSafeInteger(d.proximo_offset)||d.proximo_offset<=offset)return;
        offset=d.proximo_offset;
      }
    }
    if(epoch!==hpStudentNoticeEpoch)return;
    hpStudentRows=[...new Map(rows.map(n=>[n.id,n])).values()];hpStudentReadyVersion=version;
    for(const id of hpStudentSnoozes.keys())if(!hpStudentRows.some(n=>n.id===id))hpStudentSnoozes.delete(id);
    if(hpStudentCurrent&&!hpStudentRows.some(n=>n.id===hpStudentCurrent.id)&&!hpStudentAckBusy)hpStudentClose(false);
    hpStudentNoticeTick();
  }catch(_){/* Retry on the next successful summary; never dismiss based on a failed query. */}
}
function hpStudentCanShow(){
  return location.pathname==="/painel"&&!document.hidden&&hpAvailabilityLoaded&&!orderHasItems()&&!catalogLocked()
    &&!document.body.classList.contains("modal-open")&&!document.querySelector(".finance-overlay:not([hidden]), .patient-overlay.visible, .summary-overlay.visible");
}
function hpStudentClose(snooze=true,restore=true){
  if(!hpStudentCurrent||hpStudentAckBusy)return;
  if(snooze)hpStudentSnoozes.set(hpStudentCurrent.id,Date.now()+HP_STUDENT_REMIND_MS);
  hpStudentCurrent=null;hpStudentOverlay.hidden=true;document.body.classList.remove("modal-open");
  if(restore)hpStudentOpener?.focus();hpStudentOpener=null;
}
function hpStudentNoticeTick(){
  if(hpStudentCurrent||!hpStudentCanShow()||hpStudentReadyVersion!==hpNoticeApplied)return;
  const n=hpStudentSelectNotice(hpStudentRows,hpStudentSnoozes,Date.now());if(!n)return;
  if(!hpStudentOverlay){
    hpStudentOverlay=document.createElement("div");hpStudentOverlay.className="finance-overlay hp-student-notice";hpStudentOverlay.hidden=true;
    hpStudentOverlay.innerHTML='<section class="finance-modal hp-student-notice-modal" role="dialog" aria-modal="true" aria-labelledby="hp-student-notice-title"><header class="hp-student-notice-head"><span class="specialty-card-icon" aria-hidden="true"></span><span data-student-notice-kind></span><button type="button" class="summary-close" data-student-notice="later" aria-label="Lembrar mais tarde">×</button></header><div class="finance-body hp-student-notice-body"><h2 id="hp-student-notice-title"></h2><p data-student-course></p><div data-student-score hidden></div><div class="hp-student-meta" data-student-meta></div><p data-student-copy></p><p class="finance-status" data-student-status role="status"></p><div class="hp-student-notice-actions"><button type="button" class="finance-button" data-student-notice="later">Lembrar mais tarde</button><button type="button" class="finance-button primary" data-student-notice="open">Ver solicitação</button><button type="button" class="finance-button" data-student-notice="ack">Ciente</button></div></div></section>';
    hpStudentOverlay.querySelector(".specialty-card-icon").innerHTML=categoryIcon("graduationCap");
    hpStudentOverlay.addEventListener("click",async e=>{
      const b=e.target.closest("[data-student-notice]");if(!b||hpStudentAckBusy||!hpStudentCurrent)return;
      const current=hpStudentCurrent,action=b.dataset.studentNotice;
      if(action==="later"){hpStudentClose();return;}
      if(action==="open"){
        hpStudentClose(true,false);
        if(current.formacao_id)document.dispatchEvent(new CustomEvent("hp-rh-record-open",{detail:{id:null}}));
        else document.dispatchEvent(new CustomEvent("hp-rh-student-notice-target",{detail:{id:current.solicitacao_id,group:specializationIcons[current.curso_codigo]?"especializacao":"formacao"}}));
        return;
      }
      if(action!=="ack"||current.exige_acao)return;
      hpStudentAckBusy=true;hpStudentOverlay.querySelectorAll("button").forEach(x=>x.disabled=true);
      try{
        await rhNoticeRequest({action:"notifications_ack",id:current.id});
        hpStudentRows=hpStudentRows.filter(x=>x.id!==current.id);hpStudentAckBusy=false;hpStudentClose(false);
        await rhRefreshNotices();
      }catch(err){hpStudentOverlay.querySelector("[data-student-status]").textContent=err.message;}
      finally{hpStudentAckBusy=false;hpStudentOverlay.querySelectorAll("button").forEach(x=>x.disabled=false);}
    });
    document.addEventListener("keydown",e=>{
      if(!hpStudentCurrent)return;
      if(e.key==="Escape"){e.preventDefault();e.stopImmediatePropagation();hpStudentClose();return;}
      if(e.key==="Tab"){
        const controls=[...hpStudentOverlay.querySelectorAll("button:not([hidden]):not(:disabled)")];
        if(!controls.length){e.preventDefault();return;}
        if(!hpStudentOverlay.contains(document.activeElement)||(e.shiftKey&&document.activeElement===controls[0])||(!e.shiftKey&&document.activeElement===controls.at(-1))){e.preventDefault();(e.shiftKey?controls.at(-1):controls[0]).focus();}
      }
    },true);
    document.body.append(hpStudentOverlay);
  }
  const root=hpStudentOverlay,score=root.querySelector("[data-student-score]");
  root.querySelector("[data-student-notice-kind]").textContent=n.exige_acao?"Ação necessária":"Comunicado";
  root.querySelector("h2").textContent=rhNoticeTitle(n);
  root.querySelector("[data-student-course]").textContent=n.curso;
  score.hidden=n.tipo!=="especializacao_resultado_teorico";
  score.textContent=score.hidden?"":n.acertos_teoricos+" de 10";
  score.className=n.acertos_teoricos>=6?"finance-green":"finance-gold";
  root.querySelector("[data-student-meta]").textContent=["Registrado em: "+hpStudentDate(n.registrado_em),n.horario_em?"Horário: "+hpStudentDate(n.horario_em):"",n.autor_nome&&n.autor_nome!=="Sistema"?rhNoticeAuthorRole(n)+": "+n.autor_nome:""].filter(Boolean).join("\n");
  root.querySelector("[data-student-copy]").textContent=hpStudentNoticeCopy(n);
  root.querySelector("[data-student-status]").textContent="";
  root.querySelector('[data-student-notice="ack"]').hidden=n.exige_acao;
  const open=root.querySelector('[data-student-notice="open"]');open.textContent=n.formacao_id?"Ver ficha funcional":specializationIcons[n.curso_codigo]?"Acessar minha especialização":"Ver solicitação";
  root.querySelector(".hp-student-notice-actions").classList.toggle("has-info",!n.exige_acao);
  hpStudentCurrent=n;hpStudentOpener=document.activeElement;root.hidden=false;document.body.classList.add("modal-open");open.focus();
}

function allItems() {
  return data.flatMap(category => {
    const groups = category.groups || [{ items: category.items || [] }];
    return groups.flatMap(group => group.items.map(([name, price, tag]) => ({
      name, price, tag, category: category.category, group: group.title || null
    })));
  });
}

function categoryAvailabilityKey(category){return category?.courses?"cursos:todos":"categoria:"+category?.category;}
function blockedCategory(category){return hpAvailability.has(categoryAvailabilityKey(category));}
function blockedGroup(category,group){return blockedCategory(category)||hpAvailability.has("grupo:"+group.title);}
function blockedItem(name){
  const item=allItems().find(i=>i.name===name),code=catalogSnapshot?.itens?.find(i=>i.nome===name)?.codigo;
  return !!item&&(hpAvailability.has("categoria:"+item.category)||hpAvailability.has("grupo:"+item.group)||!!code&&hpAvailability.has("item:"+code));
}
function blockedCourse(code){
  return hpAvailability.has("cursos:todos")||hpAvailability.has("cursos:"+(["aeromedico","socorrista","gam"].includes(code)?"formacao":"especializacao"))||hpAvailability.has("curso:"+code);
}
function lockedCard(name,classes="service"){
  return `<article class="${classes} hp-availability-locked" aria-label="${escapeHTML(name)} · Temporariamente bloqueado"><span class="service-name">${escapeHTML(name)}</span><span class="hp-availability-lock">${categoryIcon("lock")}</span></article>`;
}
function applyAvailability(d){
  if(!Array.isArray(d?.bloqueados)||!d.bloqueados.every(k=>typeof k==="string"))throw new Error("Disponibilidade não confirmada.");
  const next=new Set(d.bloqueados),changed=!hpAvailabilityLoaded||next.size!==hpAvailability.size||[...next].some(k=>!hpAvailability.has(k));
  hpAvailability=next;hpAvailabilityLoaded=true;
  const removed=[];
  if(!catalogLocked())for(const item of allItems())if(!hpCopyNames.has(item.name)&&quantityOf(item.name)>0&&blockedItem(item.name)){quantities[item.name]=0;removed.push(item.name);}
  if(changed||removed.length)render();
  if(removed.length)alert("Serviços temporariamente bloqueados pela Direção e retirados do pedido: "+removed.join(", ")+".");
}
async function refreshAvailability(){
  if(hpAvailabilityBusy||hpAvailabilityAdminBusy||document.hidden)return;
  hpAvailabilityBusy=true;const seq=++hpAvailabilitySequence;
  try{const d=await (await documentControlRequest({action:"availability_list"})).json();if(seq===hpAvailabilitySequence)applyAvailability(d);}
  catch(e){/* Operations remain protected by the server; keep the last confirmed display. */}
  finally{hpAvailabilityBusy=false;}
}
function quantityOf(name) {
  return hpCopyNames.has(name)?hpCopyPending.filter(r=>r.nome===name).length:(quantities[name]||0);
}

function changeQuantity(name, amount) {
  if (hpCopyNames.has(name) || catalogLocked() || !catalogReady() || catalogLoading || !hpAvailabilityLoaded || blockedItem(name)) return;
  const next=Math.max(0,quantityOf(name)+amount);
  if(next>100000)return;
  const item=allItems().find(i=>i.name===name);
  if(!item||Math.round(getGrossTotal()*100)+cents(item.price)*(next-quantityOf(name))>99999999999999)return;
  quantities[name] = next;
  render();
}

function clearAll() {
  if (catalogLocked()) return;
  if(typeof clearClinicalOrder==="function")clearClinicalOrder();
  Object.keys(quantities).forEach(name => quantities[name] = 0);
  syncCatalogNotice();
  render();
}

function updateTotal() {
  const total = getGrossTotal();
  totalElement.textContent = catalogReady()?money(total):"—";
}

function categoryIcon(type) {
  const paths = {
    discord: '<path d="M8.3 5.6 7.8 4a15 15 0 0 0-4.1 1.5C1.4 9 1 12.6 1.7 16.3a18 18 0 0 0 5.1 2.6l1.1-1.8m7.8-11.5.5-1.6a15 15 0 0 1 4.1 1.5C22.6 9 23 12.6 22.3 16.3a18 18 0 0 1-5.1 2.6l-1.1-1.8M6.5 6.5a15 15 0 0 1 11 0M5.8 15.9a14 14 0 0 0 12.4 0"/><ellipse cx="8.4" cy="12.2" rx="1.45" ry="1.8" fill="currentColor" stroke="none"/><ellipse cx="15.6" cy="12.2" rx="1.45" ry="1.8" fill="currentColor" stroke="none"/>',
    firstAidKit: '<rect x="3" y="7" width="18" height="14" rx="2.5"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M12 11v6m-3-3h6"/>',
    medicine: '<path d="M12 3v19M10 3h4M15.5 5c-1.5-1.6-4.2-.7-4.5 1.2-.4 2.4 5.2 2.8 5.1 5.5-.1 2.5-7.4 2.7-7.4 5.2 0 1.3 1.5 2 3.3 2.5M15.5 5l1.1 1.2"/><circle cx="15.1" cy="5.2" r=".45" fill="currentColor" stroke="none"/>',
    dollar: '<path d="M12 2v20M17 6.2H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H7" transform="translate(0 -1)"/>',
    percent: '<path d="m5 19 14-14"/><circle cx="7.5" cy="7.5" r="2.5"/><circle cx="16.5" cy="16.5" r="2.5"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    trophy: '<path d="M8 3h8v7a4 4 0 0 1-8 0V3ZM8 5H4v2a4 4 0 0 0 4 4m8-6h4v2a4 4 0 0 1-4 4m-4 3v4m-4 3h8m-6-3h4v3"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/><circle cx="12" cy="12" r="8"/>',
    bandage: '<rect x="3" y="7" width="18" height="10" rx="2.5"/><path d="M7 7v10M17 7v10"/><rect x="9" y="9" width="6" height="6" rx=".7"/><path d="M10.5 10.5h.01M13.5 10.5h.01M10.5 13.5h.01M13.5 13.5h.01"/>',
    pill: '<path d="M10.5 20.5a5 5 0 0 1-7.07-7.07l7.07-7.07a5 5 0 0 1 7.07 7.07L10.5 20.5Z"/><path d="m8 10 6 6"/>',
    stethoscope: '<path d="M6 3v6a6 6 0 0 0 12 0V3M4 3h4M16 3h4M12 15v2a4 4 0 0 0 8 0v-1"/><circle cx="20" cy="14" r="1.5"/>',
    clipboard: '<rect x="5" y="4" width="14" height="18" rx="2"/><rect x="9" y="2" width="6" height="4" rx="1"/><path d="M9 11h6M9 15h6M9 19h3"/>',
    microscope: '<path d="m6 18 6-6M9 5l4-3 3 4-4 3zM13 9l3 3M5 21h14M8 18a6 6 0 0 0 11-3v-1M17 14h3"/>',
    brain: '<path d="M9 22v-5H5v-4l-2-1 3-5c1-4 5-5 9-5 5 0 8 4 8 9 0 4-3 6-5 7v4"/><path d="M13.6 6c-2-2-4.7 0-3.7 2-3 1-1.6 4 1 4-.8 3 3.3 3.5 4 1 2.5 2.5 5.5-.5 3.5-2.5 2.5-2.5 0-5-2.4-4-.5-2-2-1.7-2.4-.5zM13.6 6v7m-3.7-5c2-1 3 0 2 2m4.1-3.5c-1 1-1 2 2.4 4"/>',
    scalpel: '<path d="m4 21-2-3L14 6l3 3zM14 6l4-4q2-1 4 0l-5 7M5 18l8-8"/>',
    lock: '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V6a4 4 0 0 1 8 0v4M12 14v3"/>',
    search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
    pregnant: '<circle cx="13" cy="4.5" r="2"/><path d="M11 8c-2 2-2 5-1 7l-2 6M12 9c4 0 6 3 6 6 0 2-1 4-3 5M11 12c2 1 5 1 7 0M10 15c2 2 5 2 8 1M8 21h9"/>',
    scissors: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="m8.2 8.2 13.3 13.3M8.2 15.8 21.5 2.5M12 12h.01"/>',
    syringe: '<path d="m18 2 4 4M20 4l-4 4M14 6l4 4-8 8-4-4 8-8ZM8 16l-5 5M11 9l2 2M8 12l2 2"/>',
    baby: '<path d="M9 5a3 3 0 0 1 6 0M7 9a5 5 0 0 0-2 4v2a7 7 0 0 0 14 0v-2a5 5 0 0 0-2-4M9 14h.01M15 14h.01M10 18c1.2 1 2.8 1 4 0M7 9l-2-2M17 9l2-2"/>',
    graduationCap: '<path d="M2 10l10-5 10 5-10 5-10-5z"/><path d="M6 12v5c3.5 3 8.5 3 12 0v-5M22 10v7"/>',
    helicopter: '<path d="M4 4h16M12 4v5M8 9h6a6 6 0 0 1 6 6H9a5 5 0 0 1-5-5v-1h4ZM4 10 1 8v5l5 1M14 9v6M8 15l-1 4m9-4 1 4M5 19h14"/>',
    motorcycle: '<circle cx="4.5" cy="18" r="3"/><circle cx="19.5" cy="18" r="3"/><path d="M2 10h5.5l2 2 2.5-3.5h3.5l2 3.5H19l2 2M7.5 12l1.5 6h5l3.5-6M4.5 18l4-4M16 5h2.5M16 5l1.5 7 2 6M10 14h3v3h-3zM8 20h6"/>',
    ambulance: '<path d="M2 5h13v12H2zM15 9h4l3 4v4h-7M6 8v6M3 11h6M16 10v3h5"/><circle cx="6" cy="18" r="2"/><circle cx="18" cy="18" r="2"/>',
    idCard: '<rect x="2" y="5" width="20" height="14" rx="2"/><circle cx="8" cy="10" r="2"/><path d="M4.5 16a3.5 3.5 0 0 1 7 0M14 9h5M14 13h5M14 16h3"/>',
    users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/><circle cx="9" cy="7" r="4"/>',
    calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18M8 15h2m4 0h2"/>',
    fileText: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8"/>'
  };
  return `<svg class="category-icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${paths[type] || paths.stethoscope}</svg>`;
}

function categoryDisplayName(category){return category.displayName||category.category;}
function categoryNotice(category){return category.rh?rhNoticeBadge("total"):category.courses?rhNoticeBadge("staff"):"";}
function renderSidebar() {
  categorySidebar.innerHTML = data.map((category, index) => {
    if(blockedCategory(category))return lockedCard(categoryDisplayName(category),"category-nav-item");
    return `<button type="button" class="category-nav-item ${index === selectedCategoryIndex ? "active" : ""}"
      data-category-index="${index}" aria-current="${index === selectedCategoryIndex ? "page" : "false"}">
      <span class="category-nav-icon">${categoryIcon(category.icon)}</span>
      <span class="category-nav-copy"><span class="category-nav-name">${escapeHTML(categoryDisplayName(category))}</span>
      ${category.administration||category.rh||category.access?`<span class="category-nav-meta">${escapeHTML(category.administration?(hpDirectionAccess?"Preços, repasses e provas":"Provas teóricas"):category.rh?"Serviços funcionais":category.access)}</span>`:""}</span>
      ${categoryNotice(category)}<span class="category-nav-arrow" aria-hidden="true">›</span>
    </button>`;
  }).join("");
}

function renderItem([name, price, tag]) {
  if(!catalogReady())return "";
  if(blockedItem(name))return lockedCard(name);
  const quantity = quantityOf(name);
  const safeName = escapeHTML(name);
  return `<article class="service central-item ${quantity > 0 ? "selected" : ""}">
    <div class="service-name">${safeName}${tag ? ` <span class="service-tag">${escapeHTML(tag)}</span>` : ""}</div>
    <div class="service-price">${money(price)} <span>/ unidade</span></div>
    <div class="quantity-control" aria-label="Quantidade de ${safeName}">
      ${quantity === 0 ? "" : `<button type="button" data-action="decrease" data-name="${safeName}" aria-label="Diminuir ${safeName}">−</button><span class="quantity" aria-live="polite">${quantity}</span>`}
      <button type="button" data-action="increase" data-name="${safeName}" aria-label="Adicionar ${safeName}">+</button>
    </div>
    <div class="service-subtotal"><span>Subtotal: </span><strong>${money(price * quantity)}</strong></div>
  </article>`;
}

function centralServiceHead(){return '<div class="central-service-head" aria-hidden="true"><span>Produto</span><span>Unitário</span><span>Quantidade</span><span>Subtotal</span></div>';}
function renderWorkspaceContent() {
  const category = data[selectedCategoryIndex];
  if (!category) return;
  if(blockedCategory(category)){categoryWorkspace.innerHTML=lockedCard(categoryDisplayName(category));return;}
  if(category.administration){
    categoryWorkspace.innerHTML='<div class="workspace-heading"><div><h1>'+categoryIcon(category.icon)+'Painel Administrativo</h1><small class="category-access">APENAS DIREÇÃO</small></div></div><div class="specialty-grid">'+administrativeCards()+'</div>';rhLoadPermissions();return;
  }
  if(!category.rh&&!category.courses&&!category.prontuarios&&!catalogReady()){categoryWorkspace.innerHTML=catalogRetryMarkup();return;}
  if (category.rh) {
    categoryWorkspace.innerHTML=`<div class="workspace-heading"><div><h1>${categoryIcon(category.icon)}Recursos Humanos</h1></div></div><div class="specialty-grid">${rhHomeCards()}</div>`;
    rhLoadPermissions();
    return;
  }
  if (category.courses) {
    categoryWorkspace.innerHTML = `<div class="workspace-heading"><div><h1>${categoryIcon(category.icon)}${escapeHTML(categoryDisplayName(category))}</h1><small class="category-access">${escapeHTML(category.access)}</small></div></div>${trainingGroupsMarkup(category)}`;
    rhLoadPermissions();
    return;
  }
  if(category.category==="Documentos HP"){
    categoryWorkspace.innerHTML='<div class="workspace-heading"><div><h1>'+categoryIcon(category.icon)+escapeHTML(categoryDisplayName(category))+'</h1><small class="category-access">'+escapeHTML(category.access)+'</small></div></div>'+secondCopyCards(category);
    rhLoadPermissions();return;
  }
  if(category.prontuarios){
    categoryWorkspace.innerHTML=`<div class="workspace-heading"><div><h1>${categoryIcon(category.icon)}${escapeHTML(categoryDisplayName(category))}</h1><small class="category-access">${escapeHTML(category.access)}</small></div></div><div class="specialty-grid">${prontuarioCard()}</div>`;
    rhLoadPermissions();return;
  }

  if (category.groups && selectedSpecialtyIndex === null) {
    categoryWorkspace.innerHTML = `
      <div class="workspace-heading">
        <div>
          <h1>${categoryIcon(category.icon)}${escapeHTML(categoryDisplayName(category))}</h1>
          <small class="category-access">${escapeHTML(category.access||"")}</small></div>
      </div>
      <div class="specialty-grid">${category.groups.map((group, index) => blockedGroup(category,group)?lockedCard(group.title,"specialty-card"):`
        <button type="button" class="specialty-card" data-specialty-index="${index}">
          <span class="specialty-card-icon">${categoryIcon(group.icon)}</span>
          <span class="specialty-card-copy"><strong>${escapeHTML(group.title)}</strong></span>
          <span class="specialty-card-arrow" aria-hidden="true">→</span>
        </button>`).join("")}</div>`;
    return;
  }

  if (category.groups) {
    const group = category.groups[selectedSpecialtyIndex];
    if (!group) {
      selectedSpecialtyIndex = null;
      renderWorkspaceContent();
      return;
    }
    if(blockedGroup(category,group)){selectedSpecialtyIndex=null;renderWorkspaceContent();return;}
    categoryWorkspace.innerHTML = `
      <div class="workspace-heading">
        <div><button type="button" class="workspace-back" data-action="back-specialties">← Todas as especialidades</button>
          <span class="workspace-eyebrow">${escapeHTML(categoryDisplayName(category))}</span>
          <h1>${categoryIcon(group.icon)}${escapeHTML(group.title)}</h1>
          </div>
      </div>
      <div class="services-grid">${surgeryAuthorizationButton(group)}${centralServiceHead()}${group.items.map(renderItem).join("")}</div>`;
    if(group.title==="Cirurgia")rhLoadPermissions();
    return;
  }

  categoryWorkspace.innerHTML = `
    <div class="workspace-heading">
      <div>
        <h1>${categoryIcon(category.icon)}${escapeHTML(categoryDisplayName(category))}</h1>
        ${category.access ? `<small class="category-access">${escapeHTML(category.access)}</small>` : ""}</div>
    </div>
    <div class="services-grid">${centralServiceHead()}${(category.items || []).map(renderItem).join("")}</div>`;
}

// Central Operacional: one responsive navigation, independent from authorization and order state.
function renderWorkspace(){
  renderWorkspaceContent();
  if(selectedCategoryIndex===null)return;
  const back=document.createElement("div");
  back.className="central-back-row";
  back.innerHTML='<button type="button" class="workspace-back" data-action="back-categories">← Todas as categorias</button>'+categoryNotice(data[selectedCategoryIndex]);
  categoryWorkspace.prepend(back);
}
function renderCatalog() {
  syncMonthlyAwardVisibility();
  const home=selectedCategoryIndex===null||!data[selectedCategoryIndex];
  categorySidebar.hidden=!home;
  categoryWorkspace.hidden=home;
  if(home){selectedCategoryIndex=null;selectedSpecialtyIndex=null;renderSidebar();categoryWorkspace.replaceChildren();}
  else {categorySidebar.replaceChildren();renderWorkspace();}
}

function updateSummary() {
  const items = allItems().filter(item => quantityOf(item.name) > 0);
  if (typeof updatePatientAction === "function") updatePatientAction(items);

  const list = document.getElementById("summaryList");
  if (!items.length) {
    list.innerHTML = '<div class="summary-empty">Nenhum produto selecionado.</div>';
  } else {
    list.innerHTML = data.map(category => {
      const chosen = items.filter(item => item.category === category.category);
      if (!chosen.length) return "";
      return `<div class="summary-category">
        <div class="summary-category-title">${escapeHTML(categoryDisplayName(category))}</div>
        ${chosen.map(item => {
          const quantity = quantityOf(item.name);
          return `<div class="summary-item">
            <div><div class="summary-item-name">${escapeHTML(item.name)}</div>
            <div class="summary-item-quantity">${item.group ? `${escapeHTML(item.group)} · ` : ""}${quantity} × ${money(item.price)}</div></div>
            <div class="summary-item-price">${money(quantity * item.price)}</div>
          </div>`;
        }).join("")}
      </div>`;
    }).join("");
  }
  updateSummaryTotals();
}

function getGrossTotal() {
  return allItems().reduce((sum, item) => sum + cents(item.price) * quantityOf(item.name), 0)/100;
}

function updateSummaryTotals() {
  if(!catalogReady()){for(const id of ["summarySubtotal","summaryDiscountValue","summaryTotal"])document.getElementById(id).textContent="—";syncCatalogNotice();return;}
  const subtotal = getGrossTotal();
  const percent = catalogRate||0;
  const repasse = Number((BigInt(cents(subtotal))*BigInt(percent)+50n)/100n)/100;
  const finalTotal = subtotal - repasse;
  syncCatalogNotice();
  document.getElementById("summarySubtotal").textContent = money(subtotal);
  document.getElementById("summaryDiscountValue").textContent = `− ${money(repasse)}`;
  document.getElementById("summaryTotal").textContent = money(finalTotal);
}


// Signature labels are presentation-only; keep the original font identifiers.
function signatureDisplayName(font) {
  const names = {
    "WindSong": "Dr. Daniel Black",
    "WindSong-Regular": "Dr. Daniel Black",
    "Oooh Baby": "Dra. Stella Legit",
    "Mrs Saint Delafield": "Dra. Zika Yamashiro",
    "MrsSaintDelafield-Regular": "Dra. Zika Yamashiro",
    "Allison": "Dra. Ally Legit",
    "Allison-Regular": "Dra. Ally Legit"
  };

  return names[font] || font;
}

/* HP_ADMIN_BEGIN */
const patientOverlay = document.getElementById("patientOverlay");
let activePatientDocument = null;
let patientHistoryState = null;
let patientHistoryLoading = false;
let historyRequestId = 0;
let generatedPatientFiles = [];
let patientDeliveryBusy=false,patientGenerationBusy=false;
let patientEmissionId = 0;

const vaccinationRows = [
  ["BCG", "Única"], ["Hepatite B", "1ª Dose"], ["Pentavalente", "1ª Dose"],
  ["VIP (Poliomielite)", "1ª Dose"], ["Pneumocócica 10V", "1ª Dose"], ["Rotavírus", "1ª Dose"],
  ["Pentavalente", "2ª Dose"], ["VIP (Poliomielite)", "2ª Dose"], ["Pneumocócica 10V", "2ª Dose"],
  ["Rotavírus", "2ª Dose"], ["Pentavalente", "3ª Dose"], ["VIP (Poliomielite)", "3ª Dose"], ["Tríplice Viral", "1ª Dose"]
];

const clinicalBaseFields = [["Nome do paciente","nome"],["ID do paciente","id"],["Data de nascimento","nascimento","date"],["Data da coleta","data_coleta","date"]];
const patientDocumentDefinitions = {
  blood:{title:"Exame de Sangue",kind:"clinical",fields:[...clinicalBaseFields,
      ["Tipo sanguíneo","tipo_sanguineo","select",["A +","A -","B +","B -","AB +","AB -","O +","O -"]],
      ["Série Vermelha","serie_vermelha","select",["NORMAL","ALTERADO"]],
      ["Série Branca","serie_branca","select",["NORMAL","ALTERADO"]],
      ["Série Plaquetária","serie_plaquetaria","select",["NORMAL","ALTERADO"]]]},
  urine:{title:"Exame de Urina",kind:"clinical",fields:[...clinicalBaseFields,["Resultado","resultado","select",["POSITIVO","NEGATIVO"]]]},
  amniocentesis:{title:"Amniocentese",kind:"clinical",fields:[["Nome da gestante","nome"],["ID da gestante","id"],["Nome do pai","nome_pai"],["ID do pai","id_pai"],["Idade gestacional (ex.: 16 semanas)","idade_gestacional"],["Data da coleta","data_coleta","date"],["Sexo fetal","sexo_fetal","select",["Feminino","Masculino"]],["Resultado","resultado","select",["NORMAL","ALTERADO"]]],extraFields:[["Alteração (cromossomo)","alteracao","select",["13","18","21","Sexuais"]],["Observações / Conclusão","observacoes","textarea",125]]},
  toxoplasmosis:{title:"Toxoplasmose",kind:"clinical",fields:[...clinicalBaseFields,["Material biológico","material","text",null,{value:"Soro"}],["Resultado","resultado","select",["SUSCETÍVEL","IMUNIDADE PREGRESSA","INFECÇÃO AGUDA/RECENTE"]]]},
  dna:{title:"Teste de DNA",kind:"clinical",fields:[["Nome do suposto pai","nome_pai"],["ID do suposto pai","id_pai"],["Nome da mãe","nome_mae"],["ID da mãe","id_mae"],["Nome da criança","nome"],["ID da criança","id"],["Data de nascimento","nascimento","date"],["Material biológico","material","text",null,{value:"Swab bucal"}],["Data da coleta","data_coleta","date"],["Resultado","resultado","select",["POSITIVO","NEGATIVO"]]]},
  adoption: {
    title: "Laudo Psicológico – Adoção", template: "psicologia-adocao.jpg", validity: null, kind: "psychology",
    fields: [
      ["Nome da Mãe", "nome_mae"], ["ID da Mãe", "id_mae"], ["Telefone da Mãe", "telefone_mae", "tel"], ["Idade da Mãe", "idade_mae", "number"],
      ["Nome do Pai", "nome_pai", "text", null, { required: false }], ["ID do Pai", "id_pai", "text", null, { required: false }], ["Telefone do Pai", "telefone_pai", "tel", null, { required: false }], ["Idade do Pai", "idade_pai", "number", null, { required: false }],
      ["Nome do(a) Filho(a)", "nome_filho"], ["ID do(a) Filho(a)", "id_filho"], ["Sexo do(a) Filho(a)", "sexo_filho", "select", ["Masculino", "Feminino"]], ["Data de nascimento do(a) Filho(a)", "nascimento_filho", "date"], ["Endereço / Residência", "endereco"]
    ], extraFields: [["Parecer", "parecer", "select", ["APTOS", "INAPTOS"]], ["Observações", "observacoes", "textarea", 50, { readonly: true, value: "Laudo inserido nos Documentos/Prontuários do HPSUL" }]]
  },
  weapons: {
    title: "Laudo Psicológico – Porte de Armas", template: "psicologia-porte-armas.jpg", validity: 15, kind: "psychology",
    fields: [["Nome do paciente", "nome"], ["ID do paciente", "id"], ["Data de nascimento", "nascimento", "date"], ["Sexo", "sexo", "select", ["Masculino", "Feminino"]], ["Idade", "idade", "number"], ["Telefone", "telefone", "tel"], ["Endereço", "endereco"]],
    extraFields: [["Parecer", "parecer", "select", ["APTO", "INAPTO"]], ["Observações", "observacoes", "textarea", 50, { readonly: true, value: "Laudo inserido nos Documentos/Prontuários do HPSUL" }]]
  },
  pre_cirurgica: {
    title: "Laudo Psicológico – Avaliação Pré-Cirúrgica", validity: null, kind: "psychology",
    fields: [["Nome do paciente","nome"],["ID do paciente","id"],["Data de nascimento","nascimento","date"],["Sexo","sexo","select",["Masculino","Feminino"]],["Idade","idade","number"],["Telefone","telefone","tel"],["Procedimento solicitado","procedimento","select",["Mudança de Gênero","Crescimento","Plástica Facial"]]],
    extraFields: [["Parecer","parecer","select",["APTO","INAPTO"]],["Observações","observacoes","textarea",50,{readonly:true,value:"Laudo inserido nos Documentos/Prontuários do HPSUL"}]]
  },
  apprentice: {
    title: "Laudo Psicológico – Jovem Aprendiz", template: "psicologia-jovem-aprendiz.jpg", validity: 15, kind: "psychology",
    fields: [["Nome completo", "nome"], ["Data de nascimento", "nascimento", "date"], ["Sexo", "sexo", "select", ["Masculino", "Feminino"]], ["ID", "id"], ["Responsável legal", "responsavel"], ["ID do responsável", "id_responsavel"], ["Telefone do responsável", "telefone_responsavel", "tel"]],
    extraFields: [["Parecer", "parecer", "select", ["APTO", "INAPTO"]], ["Observações", "observacoes", "textarea", 50, { readonly: true, value: "Laudo inserido nos Documentos/Prontuários do HPSUL" }]]
  },
  birth: {
    title: "Laudo de Nascimento", template: "obstetricia-nascimento.png", validity: null, kind: "birth",
    fields: [["Nome do recém-nascido", "nome_bebe"], ["ID", "id_bebe"], ["Data de nascimento", "data_nascimento", "date"], ["Hora de nascimento", "hora_nascimento", "time"], ["Peso", "peso"], ["Sexo", "sexo", "select", ["Feminino", "Masculino"]], ["Nome da mãe", "nome_mae"], ["ID da mãe", "id_mae"], ["Telefone da mãe", "telefone_mae", "tel"], ["Local do parto", "local_parto", "select", ["No Hospital", "Em casa"]]],
    autoParto: true
  },
  pregnancyTest: {
    title: "Teste de Gravidez — Beta HCG", kind: "pregnancyTest", validity: null,
    fields: [["Nome da paciente", "nome"], ["ID da paciente", "id"], ["Telefone", "telefone", "tel"], ["Data do exame", "data_exame", "date"], ["Tipo de teste", "tipo_teste", "text", null, { value: "Beta-HCG Sanguíneo", readonly: true }], ["Resultado", "resultado", "select", ["POSITIVO", "NEGATIVO"]]],
    extraFields: [["Observações", "observacoes", "textarea", 50]]
  },
  prenatal: {
    title: "Pré-Natal — Ultrassonografia", kind: "prenatal", validity: null,
    fields: [["Nome da paciente", "nome"], ["ID da paciente", "id"], ["Telefone", "telefone", "tel"], ["Data do exame", "data_exame", "date"], ["Ultrassonografia", "ultrassom", "select", ["Sem ultrassonografia", "3 meses", "6 meses"]], ["Gerar ou atualizar a Carteirinha da Gestante?", "carteirinha_gestante", "select", ["Não", "Sim"]]]
  },
  vaccination: {
    title: "Carteira de Vacinação Infantil", template: "pediatria-carteira-vacina.png", validity: null, kind: "vaccination",
    fields: [["Nome da criança", "nome_crianca"], ["ID da criança", "id_crianca"], ["Data de nascimento", "nascimento_crianca", "date"], ["Sexo", "sexo_crianca", "select", ["Feminino", "Masculino"]], ["Responsável legal", "responsavel"], ["ID do responsável", "id_responsavel"], ["Parentesco", "parentesco"], ["Telefone do responsável", "telefone_responsavel", "tel"], ["Tipo sanguíneo","tipo_sanguineo","select",["A +","A -","B +","B -","AB +","AB -","O +","O -"]], ["Alergias (ou Nenhuma)","alergias","text",60]]
  }
};

function getSelectedPatientDocuments(items = allItems().filter(item => quantityOf(item.name) > 0)) {
  const names = new Set(items.map(item => item.name.toLowerCase()));
  const has = name => names.has(name.toLowerCase());
  const out = [];
  const add = (key,second=false,sourceName="") => out.push({key,definition:patientDocumentDefinitions[key],second,sourceName});
  for(const [key,label] of [["blood","Exame de Sangue"],["urine","Exame de Urina"],["amniocentesis","Amniocentese"],["toxoplasmosis","Toxoplasmose"],["dna","Teste de DNA"]]) if(has(label))add(key);
  const psychConsult=has("Consulta ( Psicólogo )");
  if (psychConsult) {
    if (has("Laudo Psicológico – Adoção")) add("adoption");
    if (has("Laudo Psicológico – Porte de Armas")) add("weapons");
    if (has("Laudo Psicológico – Jovem Aprendiz")) add("apprentice");
    if (has("Laudo Psicológico – Avaliação Pré-Cirúrgica")) add("pre_cirurgica");
  }
  if (has("Consulta ( Pediatra )") && has("Carteira de Vacinação")) add("vaccination");
  if (has("Consulta ( Obstetra )") && has("Teste Beta HCG ( gravidez )")) {add("pregnancyTest");out.at(-1).protocolCode=has("Pré-Natal")?"prenatal":"obstetricia";}
  if (has("Consulta ( Obstetra )") && has("Pré-Natal")) add("prenatal");
  for (const type of ["Parto Normal","Parto Cesárea","Parto Fora do Hospital"]) if (has(type)) add("birth",false,type);
  return out;
}
function getSelectedPatientDocument(items) {
  const docs=getSelectedPatientDocuments(items);
  return docs.length===1 ? docs[0] : null;
}

const clinicalCompleted=new Map(),clinicalDrafts=new Map(),clinicalIssued=new Set();
const psychologyDocuments=["adoption","weapons","apprentice"];
function clearClinicalOrder(){clinicalCompleted.clear();clinicalDrafts.clear();clinicalIssued.clear();}
function selectedClinicalCodes(items=allItems().filter(item=>quantityOf(item.name)>0)){
  const names=new Set(items.map(x=>x.name)),codes=[];
  if(names.has("Consulta ( Psicólogo )")){
    const selected=[["Laudo Psicológico – Adoção","adoption"],["Laudo Psicológico – Porte de Armas","weapons"],["Laudo Psicológico – Jovem Aprendiz","apprentice"],["Laudo Psicológico – Avaliação Pré-Cirúrgica","pre_cirurgica"]].filter(([name])=>names.has(name)).map(([,code])=>code);
    codes.push(...(selected.length?selected:["psicologia"]));
  }
  if(names.has("Consulta ( Obstetra )")&&!names.has("Pré-Natal"))codes.push("obstetricia");
  if(names.has("Consulta ( Obstetra )")&&names.has("Pré-Natal"))codes.push("prenatal");
  if(names.has("Consulta ( Pediatra )"))codes.push("pediatria");
  return codes;
}
function requiredClinicalCode(doc){return doc.second?null:doc.protocolCode||({vaccination:"pediatria",pregnancyTest:"obstetricia",adoption:"adoption",weapons:"weapons",apprentice:"apprentice",pre_cirurgica:"pre_cirurgica",prenatal:"prenatal"}[doc.key]||null);}
function availablePatientDocuments(items){return getSelectedPatientDocuments(items).filter(doc=>{
  const code=requiredClinicalCode(doc),session=clinicalCompleted.get(code);
  return !code||(!clinicalIssued.has(code)&&!!session&&(!session.modalidade||session.modalidade==="emissao"));
});}
function syncClinicalButton(items){
  const codes=selectedClinicalCodes(items);
  for(const code of clinicalCompleted.keys())if(!codes.includes(code))clinicalCompleted.delete(code);
  const button=document.getElementById("clinicalProtocolButton"),status=document.getElementById("clinicalProtocolStatus");
  if(!button||!status)return;
  button.hidden=status.hidden=!codes.length;
  if(!codes.length)return;
  const done=codes.filter(c=>clinicalCompleted.has(c)).length;
  button.textContent="Protocolo de Atendimento Clínico";
  status.textContent=done===codes.length?"Atendimento clínico concluído.":"Atendimentos concluídos: "+done+"/"+codes.length;
}
async function openClinicalProtocols(){
  const codes=selectedClinicalCodes();
  if(!codes.length)return;
  await rhLoadPermissions();
  const allowed=hpDocumentPerms.protocolos_atendimento||[];
  const overlay=documentControlModal("Protocolo de Atendimento Clínico","Selecione o atendimento correspondente.",'<div class="patient-fields" data-clinical-list></div>');
  const list=overlay.querySelector("[data-clinical-list]");
  for(const code of codes){
    const button=document.createElement("button");
    button.type="button";button.className="patient-cancel-btn";button.textContent=clinicalProtocolNames[code]+(clinicalCompleted.has(code)?" · Concluído":"");
    button.disabled=!allowed.includes(code)||clinicalCompleted.has(code);button.addEventListener("click",()=>startClinicalProtocol(code));list.append(button);
    if(code==="psicologia"&&!clinicalCompleted.has(code)){
      for(const kind of ["weapons","apprentice"])if(allowed.includes(kind)){
        const recheck=document.createElement("button");recheck.type="button";recheck.className="patient-cancel-btn";
        recheck.textContent="Reavaliação – "+(kind==="weapons"?"Porte de Armas":"Jovem Aprendiz");
        recheck.onclick=()=>startClinicalProtocol(kind,true);list.append(recheck);
      }
    }
  }
}
function startClinicalProtocol(code,reevaluation=false){
  const overlay=documentControlModal("Protocolo de Atendimento Clínico",reevaluation?"Reavaliação – "+(code==="weapons"?"Porte de Armas":"Jovem Aprendiz"):clinicalProtocolNames[code],'<form class="patient-fields"><div class="patient-field"><label>Nome do paciente<input name="nome" required maxlength="150"></label></div><div class="patient-field"><label>ID do paciente<input name="id" required maxlength="80"></label></div><button class="patient-submit-btn" type="submit">Iniciar consulta</button><button type="button" class="patient-cancel-btn" data-recover>Localizar atendimento concluído</button></form><div class="hp-clinical-recovery-alert" data-clinical-alert hidden role="status"><strong>Atendimento anterior localizado</strong><p data-clinical-alert-text></p></div><div data-clinical-recovered></div><p data-clinical-establishment hidden></p><p role="status"></p>');
  const form=overlay.querySelector("form"),status=overlay.querySelector("p[role=status]"),establishmentInfo=overlay.querySelector("[data-clinical-establishment]");
  form.noValidate=true; // A busca precede a exigência de campos exclusivos de uma nova consulta.
  const psych=psychologyDocuments.includes(code),draftKey=reevaluation?"reevaluation:"+code:code;
  let previousEstablishment=null;
  if(code==="apprentice"){
    const before=form.querySelector("button");
    if(reevaluation){
      const reason=document.createElement("div");reason.className="patient-field";
      reason.innerHTML='<label>Motivo<select name="modalidade"><option value="reavaliacao">Reavaliação periódica</option><option value="mudanca_estabelecimento">Mudança de estabelecimento</option></select></label>';
      form.insertBefore(reason,before);
    }
    const current=document.createElement("div");current.className="patient-field";
    current.innerHTML='<label>Estabelecimento atual<input name="estabelecimento" maxlength="150" required></label>';
    form.insertBefore(current,before);
    if(reevaluation)form.elements.modalidade.addEventListener("change",()=>{
      if(form.elements.modalidade.value==="mudanca_estabelecimento"&&form.elements.estabelecimento.value===previousEstablishment)form.elements.estabelecimento.value="";
    });
  }
  async function lookupPsychology(){
    const city=form.elements.id.value.trim();
    const result=await (await documentControlRequest({action:"psychology_status",codigo:code,id_paciente:city})).json();
    if(documentControlOverlay!==overlay||city!==form.elements.id.value.trim())throw new Error("Confirme novamente o ID.");
    if(reevaluation&&code==="apprentice"){
      previousEstablishment=result.estabelecimento||null;
      establishmentInfo.hidden=!result.original_emitido_em;
      establishmentInfo.textContent=result.original_emitido_em?"Estabelecimento anterior: "+(previousEstablishment||"Não informado no atendimento original"):"";
      if(previousEstablishment&&!form.elements.estabelecimento.value&&form.elements.modalidade.value==="reavaliacao")form.elements.estabelecimento.value=previousEstablishment;
    }
    if(result.original_emitido_em){
      if(!reevaluation)resetRecovery();
      const until=result.valido_ate?new Date(result.valido_ate).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"}):"";
      status.textContent=code==="adoption"?"Laudo de adoção já emitido. Solicite segunda via.":result.vigente?"Laudo vigente até "+until+".":"Laudo original localizado. Reavaliação permitida.";
    }else status.textContent=reevaluation?"Nenhum laudo original localizado.":"Primeira emissão.";
    return result;
  }
  if(psych){
    form.elements.id.addEventListener("input",()=>{status.textContent="";if(reevaluation&&code==="apprentice"){previousEstablishment=null;establishmentInfo.hidden=true;establishmentInfo.textContent="";form.elements.estabelecimento.value="";}});
    form.elements.id.addEventListener("blur",()=>{if(form.elements.id.value.trim())lookupPsychology().catch(e=>{if(documentControlOverlay===overlay)status.textContent=e.message;});});
  }
  const existing=clinicalDrafts.get(draftKey);
  if(existing){form.elements.nome.value=existing.nome_paciente;form.elements.id.value=existing.id_paciente;
    if(code==="apprentice"){form.elements.estabelecimento.value=existing.estabelecimento||"";if(reevaluation){form.elements.modalidade.value=existing.modalidade;form.elements.modalidade.dispatchEvent(new Event("change"));}}
  }
  if(code==="adoption")status.textContent="Informe o nome e ID da criança, conforme o documento original.";
  else if(code==="apprentice")status.textContent="Informe o nome e ID do jovem.";
  const recover=form.querySelector("[data-recover]"),recovered=overlay.querySelector("[data-clinical-recovered]");
  const recoveryAlert=overlay.querySelector("[data-clinical-alert]"),recoveryText=overlay.querySelector("[data-clinical-alert-text]"),startButton=form.querySelector("[type=submit]");
  const registry=["pediatria","obstetricia","prenatal","pre_cirurgica"].includes(code);
  const followup=registry&&code!=="pre_cirurgica";
  const surgeryHistory=code==="pre_cirurgica"?document.createElement("div"):null;
  if(surgeryHistory)form.after(surgeryHistory);
  const needsDocument=()=>getSelectedPatientDocuments().some(doc=>requiredClinicalCode(doc)===code);
  let recoveryCity=null,recoveryVersion=0;
  function resetRecovery(){
    recoveryVersion++;recoveryCity=null;recoveryAlert.hidden=true;recovered.replaceChildren();
    startButton.textContent="Iniciar consulta";
  }
  form.elements.id.addEventListener("input",resetRecovery);
  let profile=null,pendingLookup=null,lookupCity=null;
  async function lookup(){
    const city=form.elements.id.value.trim();
    if(!city)return;
    if(profile?.id_paciente===city)return;
    if(pendingLookup&&lookupCity===city)return pendingLookup;
    lookupCity=city;
    const work=(async()=>{
      const result=await (await documentControlRequest({action:"protocol_patient",codigo:code,id_paciente:city})).json();
      if(documentControlOverlay!==overlay||city!==form.elements.id.value.trim())throw new Error("Confirme novamente o ID.");
      profile=result;
      form.elements.id.value=result.id_paciente;
      form.elements.nome.readOnly=!!result.nome_paciente;
      if(result.nome_paciente)form.elements.nome.value=result.nome_paciente;
      status.textContent=result.nome_paciente?"Cadastro encontrado. Identificação protegida.":"Novo cadastro. Informe o nome do paciente.";
      if(surgeryHistory)surgeryHistory.innerHTML=surgeryHistoryMarkup(result.historico);
    })();
    pendingLookup=work;
    try{await work;}finally{if(pendingLookup===work){pendingLookup=null;lookupCity=null;}}
  }
  if(registry){
    form.elements.id.addEventListener("input",()=>{
      const protectedName=form.elements.nome.readOnly;
      profile=null;form.elements.nome.readOnly=false;
      if(surgeryHistory)surgeryHistory.replaceChildren();
      if(protectedName)form.elements.nome.value="";
      status.textContent="";
    });
    form.elements.id.addEventListener("blur",()=>lookup().catch(e=>{if(documentControlOverlay===overlay)status.textContent=e.message;}));
  }
  recover.hidden=(reevaluation&&code!=="apprentice")||!["adoption","weapons","apprentice","pre_cirurgica","prenatal","pediatria","obstetricia"].includes(code);
  async function findCompleted(){
    const city=form.elements.id.value.trim(),version=++recoveryVersion;
    if(!city)throw new Error("Informe o ID do paciente.");
    recoveryAlert.hidden=true;recovered.replaceChildren();recover.disabled=true;status.textContent="Consultando atendimentos…";
    try{
      const result=await (await documentControlRequest({action:"protocol_recover",codigo:code,id_paciente:city})).json();
      if(documentControlOverlay!==overlay||city!==form.elements.id.value.trim()||version!==recoveryVersion)throw new Error("Confirme novamente o ID.");
      const rows=Array.isArray(result.rows)?result.rows:null;
      if(!rows)throw new Error("Não foi possível consultar os atendimentos.");
      recoveryCity=rows.length?city:null;
      recoveryAlert.hidden=!rows.length;
      startButton.textContent=followup&&rows.length?"Iniciar nova consulta":"Iniciar consulta";
      const canLink=needsDocument();
      if(rows.length){
        recoveryText.textContent=canLink?"Existe um atendimento concluído disponível para vincular ao documento.": "Existe um atendimento anterior concluído. Para um novo acompanhamento, confirme a nova consulta.";
        status.textContent=canLink?"Selecione o atendimento que deseja vincular ao documento.":"Atendimento anterior localizado.";
      }else status.textContent="Nenhum atendimento concluído localizado.";
      rows.forEach(row=>{
        const btn=document.createElement("button");btn.type="button";btn.className="patient-cancel-btn";
        btn.textContent=row.nome_paciente+" · "+new Date(row.finalizado_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"});
        btn.disabled=!canLink;
        btn.onclick=()=>{if(!needsDocument()||!selectedClinicalCodes().includes(code)||city!==form.elements.id.value.trim()||version!==recoveryVersion)return;clinicalCompleted.set(code,row);updateSummary();closeDocumentControl();};recovered.append(btn);
      });
      return rows.length;
    }finally{recover.disabled=false;}
  }
  recover.addEventListener("click",async()=>{
    if(startButton.disabled||recover.disabled)return;
    startButton.disabled=true;recover.disabled=true;
    try{
      if(registry)await lookup();
      if(psych){
        const state=await lookupPsychology();
        if(reevaluation){
          if(state.original_emitido_em){
            const last=state.ultima_avaliacao_em||state.original_emitido_em;
            status.textContent="Última avaliação registrada: "+new Date(last).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"})+(state.vigente?" · Laudo vigente.":" · Prazo de validade encerrado.");
          }
          return;
        }
        if(state.original_emitido_em)throw new Error(code==="adoption"?"Laudo de adoção já emitido. Solicite segunda via.":state.vigente?"Laudo dentro do prazo de validade.":"Laudo original já emitido. Selecione somente consulta para reavaliação.");
      }
      await findCompleted();
    }catch(e){if(documentControlOverlay===overlay)status.textContent=e.message;}
    finally{startButton.disabled=false;recover.disabled=false;}
  });
  form.addEventListener("submit",async e=>{
    e.preventDefault();const b=startButton;if(b.disabled||recover.disabled)return;
    if(!form.elements.id.reportValidity())return;
    if(!registry&&!form.elements.nome.reportValidity())return;
    b.disabled=true;recover.disabled=true;
    try{
      if(registry&&(!profile||profile.id_paciente!==form.elements.id.value.trim()))await lookup();
      if(!form.elements.nome.reportValidity())return;
      let request={action:"protocol_start",codigo:code,id_paciente:form.elements.id.value,nome_paciente:form.elements.nome.value};
      if(psych){
        const state=await lookupPsychology();
        const mode=reevaluation?(form.elements.modalidade?.value||"reavaliacao"):"emissao";
        if(!reevaluation&&state.original_emitido_em)throw new Error(code==="adoption"?"Laudo de adoção já emitido. Solicite segunda via.":state.vigente?"Laudo dentro do prazo de validade.":"Laudo original já emitido. Selecione somente consulta para reavaliação.");
        if(reevaluation&&!state.original_emitido_em)throw new Error("Laudo original não localizado.");
        if(reevaluation&&state.vigente&&mode!=="mudanca_estabelecimento")throw new Error("Laudo dentro do prazo de validade.");
        request={...request,action:"psychology_start",modalidade:mode,estabelecimento:code==="apprentice"?form.elements.estabelecimento.value.trim():null,anterior:null};
      }
      if(!reevaluation&&!recover.hidden){
        const samePrevious=followup&&recoveryCity===form.elements.id.value.trim()&&!recoveryAlert.hidden;
        const found=await findCompleted();
        if(found&&(!samePrevious||!followup))return;
        if(found&&!confirm("Existe atendimento concluído para este paciente. Confirma que se trata de um novo acompanhamento?"))return;
      }
      // Recuperar um atendimento não exige os campos de uma nova consulta.
      if(!form.reportValidity())return;
      if(documentControlOverlay!==overlay||request.id_paciente.trim()!==form.elements.id.value.trim())return;
      request.nome_paciente=form.elements.nome.value;
      if(code==="apprentice")request.estabelecimento=form.elements.estabelecimento.value.trim();
      const result=await (await documentControlRequest(request)).json();
      if(documentControlOverlay!==overlay)return;
      const old=clinicalDrafts.get(draftKey);
      if(old?.id===result.id){result.draft=old.draft;result.draftLaudo=old.draftLaudo;}
      clinicalDrafts.set(draftKey,result);showClinicalProtocol(result);
    }catch(e){if(documentControlOverlay===overlay)status.textContent=e.message;}
    finally{b.disabled=false;recover.disabled=false;}
  });
}
function showClinicalProtocol(session){
  const overlay=documentControlModal("Protocolo de Atendimento Clínico",["reavaliacao","mudanca_estabelecimento"].includes(session.modalidade)?"Reavaliação – "+(session.codigo==="weapons"?"Porte de Armas":"Jovem Aprendiz"):clinicalProtocolNames[session.codigo],'<div class="hp-clinical-patient"></div><form data-clinical-form><div class="hp-clinical-questions"></div><div class="patient-field"><label>Laudo<textarea name="laudo" maxlength="4000" required rows="5" placeholder="Parecer, observações e perguntas complementares"></textarea></label></div><div class="patient-form-actions"><button type="button" class="patient-cancel-btn" data-back>Voltar</button><button type="submit" class="patient-submit-btn">Finalizar Consulta</button></div></form><p role="status"></p>');
  overlay.querySelector(".hp-clinical-patient").textContent=session.nome_paciente+" | "+session.id_paciente;
  if(session.codigo==="pre_cirurgica")overlay.querySelector(".hp-clinical-patient").insertAdjacentHTML("afterend",surgeryHistoryMarkup(session.cirurgias_anteriores));
  const form=overlay.querySelector("form"),list=overlay.querySelector(".hp-clinical-questions"),status=overlay.querySelector("[role=status]");
  let lastTouch=0;
  form.addEventListener("input",()=>{
    if(Date.now()-lastTouch<60000)return;
    lastTouch=Date.now();
    void documentControlRequest({action:"protocol_activity",id:session.id}).then(r=>r.json()).then(d=>{if(!d.ok)lastTouch=0;}).catch(()=>{lastTouch=0;});
  });
  session.draft=session.draft||Array(session.questoes.length).fill("");
  session.questoes.forEach((q,i)=>{
    const field=document.createElement("div");field.className="patient-field hp-clinical-question";
    field.innerHTML='<label for="clinicalAnswer'+i+'">'+(i+1)+'. '+escapeHTML(q.pergunta)+'</label>'+(q.esperada?'<p class="hp-puzzle-answer"><strong>Resposta esperada:</strong> '+escapeHTML(q.esperada)+'</p>':'')+'<textarea id="clinicalAnswer'+i+'" required maxlength="300" rows="2" placeholder="Resposta do paciente"></textarea>';
    if(session.codigo==="pre_cirurgica"&&i===0){
      const control=document.createElement("select");control.id="clinicalAnswer0";control.required=true;
      control.add(new Option("Selecione o procedimento",""));
      for(const value of ["Mudança de Gênero","Crescimento","Plástica Facial"])control.add(new Option(value,value));
      field.querySelector("textarea").replaceWith(control);
    }
    const input=field.querySelector("textarea,select");input.value=session.draft[i]||"";input.addEventListener("input",()=>session.draft[i]=input.value);list.append(field);
  });
  form.elements.laudo.value=session.draftLaudo||"";
  form.elements.laudo.addEventListener("input",()=>session.draftLaudo=form.elements.laudo.value);
  form.querySelector("[data-back]").addEventListener("click",openClinicalProtocols);
  form.addEventListener("submit",async e=>{
    e.preventDefault();const b=form.querySelector("[type=submit]");if(b.disabled||!form.reportValidity())return;
    if(!session.draft.every(x=>x.trim())||!form.elements.laudo.value.trim()){status.textContent="Preencha as "+session.questoes.length+" respostas e o laudo.";return;}
    if(!confirm("Finalizar a consulta? O protocolo e o laudo serão arquivados e não poderão ser alterados."))return;
    b.disabled=true;
    try{
      const result=await (await documentControlRequest({action:"protocol_finish",id:session.id,respostas:session.draft,laudo:form.elements.laudo.value})).json();
      if(!result.finalizado_em)throw new Error("Finalização não confirmada.");
      const reeval=["reavaliacao","mudanca_estabelecimento"].includes(result.modalidade);
      const orderCode=reeval?"psicologia":session.codigo;
      if(selectedClinicalCodes().includes(orderCode))clinicalCompleted.set(orderCode,result);
      clinicalDrafts.delete(reeval?"reevaluation:"+session.codigo:session.codigo);updateSummary();
      if(documentControlOverlay===overlay){form.hidden=true;status.textContent=reeval?"Reavaliação arquivada. Novo prazo de 15 dias iniciado, sem emissão de novo laudo.":"Consulta clínica arquivada. "+(availablePatientDocuments().length?"Inserir dados do paciente está disponível.":"Consulta concluída.");}
    }catch(e){if(documentControlOverlay===overlay)status.textContent=e.message;}finally{b.disabled=false;}
  });
}
function applyClinicalPatient(form,definition,session){
  if(!session)return;
  const [name,id]=definition.key==="adoption"?["nome_filho","id_filho"]:definition.key==="vaccination"?["nome_crianca","id_crianca"]:["nome","id"];
  for(const [k,v] of [[name,session.nome_paciente],[id,session.id_cadastro||session.id_paciente]]){
    const field=form.elements[k];if(field){field.value=v;field.readOnly=true;}
  }
  if(definition.key==="pre_cirurgica"&&form.elements.procedimento){
    const field=form.elements.procedimento;field.value=session.procedimento||"";
    field.disabled=true;field.dataset.hpLocked="1";
  }
  const laudo=document.getElementById("hpInternalLaudo"),atendimento=document.getElementById("hpInternalObs");
  if(laudo){laudo.value=session.laudo;laudo.readOnly=true;}
  if(atendimento){atendimento.value=session.atendimento;atendimento.readOnly=true;}
}

function updatePatientAction(items) {
  const button = document.getElementById("insertPatientData");
  const hint = document.getElementById("patientActionHint");
  syncClinicalButton(items);
  const candidates = availablePatientDocuments(items);
  const selected = candidates.length===1 ? candidates[0] : null;
  button.disabled = candidates.length===0;
  button.title = selected ? `Preencher: ${selected.definition.title}` : candidates.length ? "Escolher um documento selecionado" : "Selecione o serviço ou documento correspondente.";
  button.style.opacity = candidates.length ? "1" : ".55";
  const names=new Set(items.map(x=>x.name));
  const missing=(names.has("Laudo Psicológico – Avaliação Pré-Cirúrgica")&&!names.has("Consulta ( Psicólogo )"))?"Selecione também Consulta ( Psicólogo ).":(names.has("Carteira de Vacinação")&&!names.has("Consulta ( Pediatra )"))?"Selecione também Consulta ( Pediatra ).":((names.has("Teste Beta HCG ( gravidez )")||names.has("Pré-Natal"))&&!names.has("Consulta ( Obstetra )"))?"Selecione também Consulta ( Obstetra ).":"";
  hint.textContent = missing || (selected ? `Documento identificado: ${selected.definition.title}${selected.second ? " (segunda via)" : ""}.` : candidates.length ? "Mais de um documento selecionado. Escolha qual deseja emitir." : "Selecione uma consulta, documento ou serviço para inserir os dados do paciente.");
}

function patientFieldMarkup([label, name, type = "text", optionsOrLimit, settings = {}]) {
  const id = `patient-${name}`;
  const required = settings.required === false || type === "textarea" ? "" : "required";
  const val = settings.value || "";
  if (type === "select") return `<div class="patient-field"><label for="${id}">${label}</label><select id="${id}" name="${name}" ${required}><option value="">Selecione</option>${optionsOrLimit.map(option => `<option value="${escapeHTML(option)}">${escapeHTML(name === "medico_fonte" ? signatureDisplayName(option) : option)}</option>`).join("")}</select></div>`;
  if (type === "textarea") return `<div class="patient-field patient-field-wide" style="grid-column:1/-1"><label for="${id}">${label}${settings.readonly ? "" : ` (máximo ${optionsOrLimit} caracteres)`}</label><textarea id="${id}" name="${name}" maxlength="${optionsOrLimit}" rows="3" ${settings.readonly ? "readonly" : ""} style="width:100%;min-height:78px;border:1px solid var(--border);border-radius:8px;background:var(--bg);color:var(--text);padding:9px 11px;font:inherit;font-size:13px">${escapeHTML(val)}</textarea></div>`;
  return `<div class="patient-field"><label for="${id}">${label}</label><input id="${id}" name="${name}" type="${type}" ${type === "number" ? 'min="0" max="120"' : ""} ${type === "text" && Number.isInteger(optionsOrLimit) ? `maxlength="${optionsOrLimit}"` : ""} ${settings.readonly ? "readonly" : ""} ${val ? `value="${escapeHTML(val)}"` : ""} ${required}></div>`;
}

const pregnancyVisits = ["Teste de Gravidez / Beta-HCG", "1ª Consulta Pré-Natal", "Consulta de Rotina", "Ultrassom (3 Meses)", "Consulta Trimestral", "Consulta Morfológica (6 Meses)", "Pré-Parto", "Parto", "Pós-Parto"];
const pregnancyExams = ["Teste de Gravidez / Beta-HCG", "Exame de Sangue Completo", "Doppler Fetal", "Ultrassom Morfológico (3 meses)", "Ecografia", "Ultrassom Morfológico (6 meses)", "Exames Pré-Parto"];

function pregnancyCardMarkup() {
  const date = (key, label) => patientFieldMarkup([label, key, "date", null, {required: false}]);
  const text = (key, label) => patientFieldMarkup([label, key, "text", null, {required: false}]);
  const visits = pregnancyVisits.map((visit, i) => `<div style="grid-column:1/-1"><strong>${visit}</strong></div>${date("gest_consulta_data_"+i, "Data")}${text("gest_consulta_idade_"+i, "Idade gestacional")}`).join("");
  const exams = pregnancyExams.map((exam, i) => `<div style="grid-column:1/-1"><strong>${exam}</strong></div>${date("gest_exame_data_"+i, "Data")}${i===0 ? patientFieldMarkup(["Resultado","gest_exame_resultado_"+i,"select",["POSITIVO","NEGATIVO"],{required:false}]) : text("gest_exame_resultado_"+i,"Resultado")}`).join("");
  return `<section id="pregnancyCardFields" hidden style="grid-column:1/-1"><h3>Carteirinha da Gestante</h3><div class="patient-field"><button type="button" id="loadPregnancyRecord" class="patient-cancel-btn">Buscar histórico pelo ID informado</button><small id="pregnancyStatus">Consulte a gestação ativa antes de atualizar a carteirinha.</small></div><div class="patient-fields">${patientFieldMarkup(["Previsão do parto","previsao_parto","date"])}<div style="grid-column:1/-1"><strong>Cronograma de consultas</strong></div>${visits}<div style="grid-column:1/-1"><strong>Exames e procedimentos</strong></div>${exams}</div></section>`;
}

async function requestHistory(kind, payload) {
  const response = await fetch(`/api/records/${kind}`, {
    method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(payload)
  });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) throw new Error(data?.message || "Não foi possível acessar o histórico.");
  return data;
}

function historyStatus(kind, message) {
  const el = document.getElementById(kind === "vaccination" ? "vaccinationStatus" : "pregnancyStatus");
  if (el) el.textContent = message;
}

function applyHistoryFields(form, fields, protect=false) {
  Object.entries(fields || {}).forEach(([name,value]) => {
    const input = form.elements.namedItem(name);
    if (input) {
      input.value = value ?? "";
      if(protect && (String(value??"").trim()!=="" || /^(vacina_obs_|gest_consulta_idade_|gest_exame_resultado_)/.test(name))){
        input.dataset.hpLocked="1";
        if(input.tagName==="SELECT")input.disabled=true;else input.readOnly=true;
      }
    }
  });
}

async function loadPatientHistory(kind) {
  const form = document.getElementById("patientForm");
  const idInput = form.elements.namedItem(kind === "vaccination" ? "id_crianca" : "id");
  const id = idInput.value.trim();
  if (!id) { historyStatus(kind, "Informe o ID para buscar."); idInput.focus(); return; }
  if (patientHistoryLoading) return;
  const requestId = ++historyRequestId;
  const previous = patientHistoryState;
  const button = document.getElementById(kind === "vaccination" ? "loadVaccinationRecord" : "loadPregnancyRecord");
  patientHistoryLoading = true; button.disabled = true;
  const submitButton=form.querySelector(".patient-submit-btn"); submitButton.disabled=true;
  historyStatus(kind, "Buscando histórico…");
  if (previous && previous.id !== id) {
    const names = kind === "vaccination" ? patientDocumentDefinitions.vaccination.fields.map(x=>x[1]) : ["nome","telefone","previsao_parto"];
    for (const input of form.elements) {
      if (input !== idInput && (names.includes(input.name) || /^(vacina_|gest_consulta_|gest_exame_)/.test(input.name))) input.value="";
    }
    patientHistoryState=null;
  }
  try {
    const data = await requestHistory(kind,{action:"load",id});
    if (requestId !== historyRequestId || idInput.value.trim() !== id || !activePatientDocument) return;
    applyHistoryFields(form,data.fields,true);
    patientHistoryState={kind,id,fields:data.fields || {},found:data.found,gestacao_id:data.gestacao_id || null};
    historyStatus(kind,data.found ? "Histórico recuperado. Os registros existentes serão preservados." : "Nenhum cadastro encontrado. Preencha os dados para criar um novo.");
  } catch (error) {
    if (requestId === historyRequestId) {patientHistoryState=null;historyStatus(kind,error.message);}
  } finally {
    if (requestId === historyRequestId) { patientHistoryLoading=false;button.disabled=false;submitButton.disabled=false; }
  }
}

async function savePatientHistory(kind, values) {
  const id=String(values[kind==="vaccination" ? "id_crianca" : "id"] || "").trim();
  if (!patientHistoryState || patientHistoryState.kind!==kind || patientHistoryState.id!==id)
    throw new Error("Busque primeiro o histórico pelo ID para evitar duplicidade.");
  const revisionFields=Object.fromEntries(Object.entries(patientHistoryState.fields).filter(([key]) => /_rev_\d+$/.test(key)));
  const submission={...values,...revisionFields};
  if(kind==="pregnancy")submission.gestacao_id=patientHistoryState.gestacao_id || "";
  return await requestHistory(kind,{action:"save",values:submission,atendimento_id:clinicalCompleted.get(kind==="pregnancy"?"prenatal":"pediatria")?.id});
}

// Second copies only search and reproduce an immutable original emission.
function openSecondCopyFields() {
  const form=document.getElementById("patientForm");
  const submit=form.querySelector(".patient-submit-btn");
  document.getElementById("patientFormSubtitle").textContent="Informe o ID do paciente para localizar o documento original. Os dados não podem ser alterados.";
  document.getElementById("patientFields").innerHTML=`<div class="patient-field"><input type="text" id="patient-id_paciente" name="id_paciente" aria-label="ID do paciente" style="height:41px;box-sizing:border-box" required></div>`+
    `<div class="patient-field"><button type="button" id="searchOriginalDocument" class="patient-cancel-btn" style="height:41px;box-sizing:border-box">Buscar documento</button></div>
     <div class="patient-field" style="grid-column:1/-1"><small id="originalDocumentStatus" role="status">Informe o ID para buscar.</small></div>
     <div class="patient-field" id="originalDocumentChoices" style="grid-column:1/-1;display:none" hidden><label for="originalDocumentId">Documento original</label><select id="originalDocumentId" name="document_id" required disabled><option value="">Selecione</option></select><button type="button" id="moreOriginalDocuments" class="patient-cancel-btn" hidden>Buscar mais documentos</button></div>`;
  form.reset();submit.textContent="Gerar 2ª Via";submit.disabled=true;
  const input=form.elements.namedItem("id_paciente");
  const select=form.elements.namedItem("document_id");
  const search=document.getElementById("searchOriginalDocument");
  input.addEventListener("input",()=>{
    historyRequestId++;patientHistoryState=null;patientHistoryLoading=false;
    clearGeneratedPatientFiles();submit.disabled=true;submit.textContent="Gerar 2ª Via";
    search.disabled=false;select.disabled=true;select.replaceChildren(new Option("Selecione",""));
    document.getElementById("originalDocumentChoices").hidden=true;document.getElementById("originalDocumentChoices").style.display="none";
    document.getElementById("moreOriginalDocuments").hidden=true;
    document.getElementById("originalDocumentStatus").textContent="Informe o ID para buscar.";
  });
  select.addEventListener("change",()=>{clearGeneratedPatientFiles();submit.disabled=!select.value;submit.textContent="Gerar 2ª Via";});
  search.addEventListener("click",()=>loadOriginalDocuments());
  document.getElementById("moreOriginalDocuments").addEventListener("click",()=>loadOriginalDocuments(true));
  patientOverlay.classList.add("visible");patientOverlay.setAttribute("aria-hidden","false");document.body.classList.add("modal-open");
  input.focus();
}

async function loadOriginalDocuments(more=false) {
  if (!activePatientDocument?.second || patientHistoryLoading) return;
  const form=document.getElementById("patientForm");
  const input=form.elements.namedItem("id_paciente");
  const select=form.elements.namedItem("document_id");
  const id=input.value.trim();
  const status=document.getElementById("originalDocumentStatus");
  if (!id) {status.textContent="Informe o ID do paciente.";input.focus();return;}
  const previous=more && patientHistoryState?.id===id ? patientHistoryState.documents : [];
  const requestId=++historyRequestId;
  const key=activePatientDocument.key;
  const submit=form.querySelector(".patient-submit-btn");
  const search=document.getElementById("searchOriginalDocument");
  const moreButton=document.getElementById("moreOriginalDocuments");
  clearGeneratedPatientFiles();patientHistoryLoading=true;patientHistoryState=null;
  submit.disabled=true;submit.textContent="Gerar 2ª Via";search.disabled=true;select.disabled=true;moreButton.hidden=true;
  document.getElementById("originalDocumentChoices").hidden=true;document.getElementById("originalDocumentChoices").style.display="none";
  select.replaceChildren(new Option("Selecione",""));status.textContent="Buscando documento original…";
  try {
    const response=await fetch("/api/documents/generate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({key,second:true,action:"search",id_paciente:id,offset:previous.length})});
    const result=await response.json().catch(()=>null);
    if (!response.ok || !Array.isArray(result?.documents)) throw new Error(result?.message || "Não foi possível buscar o documento original.");
    if (requestId!==historyRequestId || input.value.trim()!==id || activePatientDocument?.key!==key || !activePatientDocument?.second) return;
    const documents=[...previous,...result.documents];
    patientHistoryState={kind:"second",id,key,documents};
    if (!documents.length) {status.textContent="Não existe registro deste documento para o ID informado.";return;}
    for (const doc of documents) {
      const date=new Date(doc.emitido_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"});
      select.add(new Option(`${doc.nome_paciente} — ${date} — ${doc.medico_nome}`,doc.id));
    }
    if (documents.length===1) select.value=documents[0].id;
    document.getElementById("originalDocumentChoices").hidden=false;document.getElementById("originalDocumentChoices").style.display="flex";
    select.disabled=false;submit.disabled=!select.value;moreButton.hidden=!result.more;
    status.textContent=documents.length===1?"Documento localizado. Você pode gerar a segunda via.":"Selecione o documento original pela data de emissão.";
  } catch(error) {
    if (requestId===historyRequestId) status.textContent=error.message;
  } finally {
    if (requestId===historyRequestId) {patientHistoryLoading=false;search.disabled=false;}
  }
}

function openPatientForm(selected = null) {
  const candidates=availablePatientDocuments();
  if (!selected && candidates.length>1) {
    clearGeneratedPatientFiles();
    document.getElementById("patientFormTitle").textContent="Inserir Dados do Paciente";
    document.getElementById("patientFormSubtitle").textContent="Selecione o documento que deseja emitir.";
    const area=document.getElementById("patientFields");
    area.innerHTML="";
    for(const doc of candidates) {
      const button=document.createElement("button");
      button.type="button";button.className="patient-cancel-btn";
      button.textContent=doc.definition.title+(doc.second?" — 2ª VIA":"")+(doc.sourceName?" — "+doc.sourceName:"");
      button.style.gridColumn="1/-1";
      button.addEventListener("click",()=>openPatientForm(doc));
      area.appendChild(button);
    }
    document.querySelector("#patientForm .patient-submit-btn").hidden=true;
    patientOverlay.classList.add("visible");patientOverlay.setAttribute("aria-hidden","false");document.body.classList.add("modal-open");
    return;
  }
  selected=selected || candidates[0];
  if (!selected) { alert("Conclua o protocolo obrigatório ou selecione um documento independente."); return; }
  if(requiredClinicalCode(selected)&&!clinicalCompleted.has(requiredClinicalCode(selected))){alert("Conclua o protocolo obrigatório.");return;}
  if(selected.second&&!hpDocumentPerms.segunda_via_documentos){alert("Segunda via exclusiva do Médico Administrativo e da Direção.");return;}
  clearGeneratedPatientFiles();
  activePatientDocument = { ...selected.definition, key: selected.key, second: selected.second, sourceName:selected.sourceName,protocolCode:selected.protocolCode };
  document.querySelector("#patientForm .patient-submit-btn").hidden=false;
  patientHistoryState = null; patientHistoryLoading = false; historyRequestId++;
  document.getElementById("patientFormTitle").textContent = activePatientDocument.title + (activePatientDocument.second ? " — 2ª VIA" : "");
  if (activePatientDocument.second) {openSecondCopyFields();return;}
  document.querySelector("#patientForm .patient-submit-btn").disabled=false;
  document.getElementById("patientFormSubtitle").textContent = activePatientDocument.kind === "vaccination" ? "Informe o ID para recuperar uma carteira existente ou cadastrar uma nova." : "Preencha os dados para gerar o documento em PDF.";
  let fields = activePatientDocument.fields.map(patientFieldMarkup).join("");
  if (activePatientDocument.extraFields) fields += activePatientDocument.extraFields.map(patientFieldMarkup).join("");
  if (activePatientDocument.kind === "birth") {
    const selectedParto = allItems().find(item => quantityOf(item.name) > 0 && ["Parto Normal", "Parto Cesárea", "Parto Fora do Hospital"].includes(item.name));
    const parto = activePatientDocument.sourceName || (selectedParto ? selectedParto.name : "");
    fields += activePatientDocument.second
      ? patientFieldMarkup(["Tipo do parto", "tipo_parto", "select", ["Parto Normal", "Parto Cesárea", "Parto Fora do Hospital"]])
      : patientFieldMarkup(["Tipo do parto", "tipo_parto", "text", null, { value: parto, readonly: true }]);
  }
  if (activePatientDocument.kind === "vaccination") {
    fields += `<div class="patient-field patient-field-wide" style="grid-column:1/-1"><label>Buscar carteira pelo ID da criança informado acima</label><button type="button" id="loadVaccinationRecord" class="patient-cancel-btn">Buscar histórico</button><small id="vaccinationStatus">Consulte o cadastro antes de preencher ou atualizar as vacinas.</small></div>`;
    fields += `<div class="patient-field patient-field-wide" style="grid-column:1/-1"><strong>Registro das vacinas</strong></div>`;
    fields += vaccinationRows.map(([vaccine, dose], index) => `<div class="patient-field patient-field-wide" style="grid-column:1/-1;display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:8px;align-items:end"><label>${vaccine} — ${dose}</label><input aria-label="Data ${vaccine} ${dose}" name="vacina_data_${index}" type="date"><input aria-label="Observação ${vaccine} ${dose}" name="vacina_obs_${index}" type="text" maxlength="25" placeholder="Observação (25 caracteres)"><input aria-label="Médico/Enfermeiro responsável ${vaccine} ${dose}" name="vacina_medico_${index}" type="text" placeholder="Profissional responsável" readonly></div>`).join("");
  }
  if (activePatientDocument.kind === "prenatal") fields += pregnancyCardMarkup();
  fields += patientFieldMarkup(["Nome do profissional responsável","medico_nome"]);
  fields += patientFieldMarkup(["Fonte da assinatura","medico_fonte","select",typeof HP_SIGNATURE_OPTIONS === "undefined" ? ["Manuscrita","Manuscrita forte","Cursiva"] : HP_SIGNATURE_OPTIONS]);
  const validity = activePatientDocument.validity ? `<div class="patient-validity">Validade: 15 dias após a emissão. Data e validade serão calculadas automaticamente.</div>` : "";
  const clinicalSession=clinicalCompleted.get(requiredClinicalCode(activePatientDocument));
  if(clinicalSession){
    fields+='<details open class="patient-field patient-field-wide hp-clinical-archive" style="grid-column:1/-1"><summary>Atendimento clínico arquivado</summary><label>Laudo</label><textarea id="hpInternalLaudo" readonly rows="4"></textarea><label>Atendimento Clínico</label><textarea id="hpInternalObs" readonly rows="8"></textarea></details>';
  }else if(["adoption","weapons","apprentice","birth"].includes(activePatientDocument.key)&&(activePatientDocument.key!=="birth"||hpDocumentPerms.prontuarios_registro?.includes("birth"))){
    fields+=`<details class="patient-field patient-field-wide" id="hpInternalReport" style="grid-column:1/-1"><summary>Inserir laudo no prontuário (obrigatório)</summary><p>Registro interno e sigiloso. Será salvo na geração do documento; não aparece no PDF.</p><label for="hpInternalLaudo">Laudo</label><textarea id="hpInternalLaudo" maxlength="4000" rows="5"></textarea><label for="hpInternalObs">Observações internas (opcional)</label><textarea id="hpInternalObs" maxlength="2000" rows="3"></textarea></details>`;
  }
  document.getElementById("patientFields").innerHTML = fields + validity;
  document.querySelector("#patientForm .patient-submit-btn").textContent = "Gerar PDF";
  document.getElementById("patientForm").reset();
  applyClinicalPatient(document.getElementById("patientForm"),activePatientDocument,clinicalSession);
  const examDate = document.getElementById("patient-data_exame") || document.getElementById("patient-data_coleta");
  if (examDate) {
    if(activePatientDocument.kind==="clinical"){
      const parts=Object.fromEntries(new Intl.DateTimeFormat("en-CA",{timeZone:"America/Sao_Paulo",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date()).map(p=>[p.type,p.value]));
      examDate.value=`${parts.year}-${parts.month}-${parts.day}`;
    }else{
      const now = new Date();
      examDate.value = `${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,"0")}-${String(now.getDate()).padStart(2,"0")}`;
    }
  }
  if (activePatientDocument.key==="amniocentesis"){
    const result=document.getElementById("patient-resultado"),alteration=document.getElementById("patient-alteracao");
    const update=()=>{const show=result.value==="ALTERADO";alteration.disabled=!show;alteration.required=show;alteration.closest(".patient-field").hidden=!show;alteration.closest(".patient-field").style.display=show?"":"none";};
    result.addEventListener("change",update);update();
  }
  if (activePatientDocument.kind === "prenatal") {
    const choice = document.getElementById("patient-carteirinha_gestante");
    const section = document.getElementById("pregnancyCardFields");
    const update = () => {
      section.hidden = choice.value !== "Sim";
      section.querySelectorAll("input, select, textarea").forEach(input => input.disabled = section.hidden || (input.tagName==="SELECT"&&input.dataset.hpLocked==="1"));
    };
    choice.addEventListener("change", update);
    document.getElementById("loadPregnancyRecord").addEventListener("click", () => loadPatientHistory("pregnancy"));
    update();
    loadPatientHistory("pregnancy");
  }
  patientOverlay.classList.add("visible"); patientOverlay.setAttribute("aria-hidden", "false"); document.body.classList.add("modal-open");
  if(activePatientDocument.key==="pregnancyTest"&&clinicalSession){
    const f=document.getElementById("patientForm"),b=f.querySelector(".patient-submit-btn"),requestId=++historyRequestId;
    patientHistoryLoading=true;b.disabled=true;
    documentControlRequest({action:"protocol_patient",codigo:clinicalSession.codigo,id_paciente:clinicalSession.id_paciente})
      .then(r=>r.json()).then(data=>{if(historyRequestId===requestId&&data.telefone){f.elements.telefone.value=data.telefone;f.elements.telefone.readOnly=true;}})
      .catch(e=>{if(historyRequestId===requestId)alert(e.message);})
      .finally(()=>{if(historyRequestId===requestId){patientHistoryLoading=false;b.disabled=false;}});
  }
  if (activePatientDocument.kind === "vaccination") {
    document.getElementById("loadVaccinationRecord").addEventListener("click", () => loadPatientHistory("vaccination"));
    loadPatientHistory("vaccination");
  }
}

function closePatientForm(force=false) {
  if(patientDeliveryBusy||patientGenerationBusy)return;
  if(!force&&generatedPatientFiles.some(f=>!f.published)&&!confirm("Há documentos emitidos sem confirmação de publicação. Deseja fechar mesmo assim?"))return;
  clearGeneratedPatientFiles();
  patientOverlay.classList.remove("visible"); patientOverlay.setAttribute("aria-hidden", "true");
  document.getElementById("patientForm").reset(); document.getElementById("patientFields").innerHTML = "";
  activePatientDocument = null; patientHistoryState = null; patientHistoryLoading = false; historyRequestId++; document.querySelector("#patientForm .patient-submit-btn").textContent = "Gerar PDF"; document.querySelector("#patientForm .patient-submit-btn").disabled = false; document.querySelector("#patientForm .patient-submit-btn").hidden=false; document.body.classList.toggle("modal-open",summaryOverlay.classList.contains("visible"));
}

function formatDateBR(date) { return date.toLocaleDateString("pt-BR"); }
function dateFromInput(value) { return value ? formatDateBR(new Date(`${value}T12:00:00`)) : ""; }
function dataURLFromBlob(blob) {
  return new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(reader.result); reader.onerror = reject; reader.readAsDataURL(blob); });
}
function fitPDFText(pdf, text, x, y, maxWidth, fontSize = 11) {
  const value = String(text ?? "").trim(); if (!value) return;
  pdf.setFontSize(fontSize); let output = value;
  while (pdf.getTextWidth(output) > maxWidth && fontSize > 7) { fontSize -= .5; pdf.setFontSize(fontSize); }
  pdf.text(output, x, y);
}

function clearGeneratedPatientFiles() {
  patientEmissionId++;
  generatedPatientFiles.forEach(file => URL.revokeObjectURL(file.url));
  generatedPatientFiles = [];
  document.getElementById("patientPdfActions")?.remove();
  const button=document.querySelector("#patientForm .patient-submit-btn");if(button){button.type="submit";button.onclick=null;}
  const finish=document.querySelector("#patientForm [data-patient-finish]");if(finish){finish.hidden=true;finish.disabled=false;}
}

async function generatePatientPDF() {
  if (!activePatientDocument||patientDeliveryBusy||patientGenerationBusy) return;
  if(generatedPatientFiles.length){await advancePatientDelivery();return;}
  const form = document.getElementById("patientForm");
  if (patientHistoryLoading || !form.reportValidity()) return;
  let values = Object.fromEntries(new FormData(form).entries());
  for(const input of form.elements)if(input.dataset.hpLocked==="1"&&input.name&&(!input.closest("#pregnancyCardFields")||!input.closest("#pregnancyCardFields").hidden))values[input.name]=input.value;
  const definition = activePatientDocument;
  const protocolCode=requiredClinicalCode(definition),clinicalSession=clinicalCompleted.get(protocolCode);
  if(protocolCode&&!clinicalSession){alert("Conclua o protocolo obrigatório.");return;}
  if(protocolCode&&clinicalIssued.has(protocolCode)){alert("Laudo original já emitido.");return;}
  clearGeneratedPatientFiles();
  const emissionId = patientEmissionId;
  let prontuario=null;
  if(!clinicalSession&&!definition.second&&["adoption","weapons","apprentice","birth"].includes(definition.key)){
    const laudo=document.getElementById("hpInternalLaudo")?.value.trim()||"",observacoes=document.getElementById("hpInternalObs")?.value.trim()||"";
    if(!laudo){const area=document.getElementById("hpInternalReport");if(area)area.open=true;alert("Informe o laudo interno antes de gerar o documento.");document.getElementById("hpInternalLaudo")?.focus();return;}
    if(laudo)prontuario={laudo,observacoes};
  }
  if (definition.second && (patientHistoryState?.kind!=="second" || patientHistoryState.id!==values.id_paciente.trim() || patientHistoryState.key!==definition.key || !patientHistoryState.documents.some(doc=>doc.id===values.document_id))) {
    alert("Busque e selecione o documento original antes de gerar a segunda via.");return;
  }
  const button = form.querySelector(".patient-submit-btn");
  const priorText = button.textContent;
  const jobs = definition.key === "prenatal"
    ? [
        ...(["3 meses","6 meses"].includes(values.ultrassom) ? [{ key: values.ultrassom === "3 meses" ? "ultra3" : "ultra6", title: `Ultrassom - ${values.ultrassom}`, second: false }] : []),
        ...(values.carteirinha_gestante === "Sim" ? [{key: "gestante", title: "Carteirinha da Gestante", second: false}] : [])
      ]
    : [{key: definition.key, title: definition.title, second: definition.second}];
  if(!jobs.length){alert("Selecione a ultrassonografia ou a carteirinha da gestante.");return;}
  patientGenerationBusy=true;button.disabled = true; button.textContent = "Gerando PDF…";
  const prepared = [];
  try {
    const historyKind = definition.second ? null : definition.key==="vaccination" ? "vaccination" :
      (definition.key==="prenatal" && values.carteirinha_gestante==="Sim" ? "pregnancy" : null);
    if (historyKind) {
      button.textContent = "Salvando histórico…";
      const result = await savePatientHistory(historyKind,values);
      if (emissionId !== patientEmissionId) return;
      if (!result.fields) throw new Error("Não foi possível recuperar o histórico salvo.");
      const id=String(values[historyKind==="vaccination" ? "id_crianca" : "id"]).trim();
      values={...values,...result.fields};
      patientHistoryState={kind:historyKind,id,fields:result.fields,found:true,gestacao_id:result.gestacao_id || null};
      applyHistoryFields(form,result.fields,true);
      historyStatus(historyKind,"Histórico atualizado com sucesso.");
      button.textContent="Gerando PDF…";
    }
    for (const job of jobs) {
      const response = await fetch("/api/documents/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(job.second ? {key:job.key,second:true,id_paciente:values.id_paciente.trim(),document_id:values.document_id} : { key: job.key, second: false, values, ...(prontuario?{prontuario}:{}), ...(clinicalSession?{atendimento_id:clinicalSession.id}:{}) })
      });
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.message || "Não foi possível gerar o documento.");
      }
      const blob = await response.blob();
      if (blob.type !== "application/pdf") throw new Error("O servidor não retornou um PDF.");
      const filename = (job.title + (job.second ? " - 2 via" : "")).normalize("NFD").replace(/[\u0300-\u036f]/g,"").replace(/[^a-zA-Z0-9]+/g,"-").toLowerCase()+".pdf";
      const ticket=response.headers.get("X-HP-PDF-Ticket");
      prepared.push({ title: job.title, filename, blob, ticket, url: URL.createObjectURL(blob) });
    }
    if (emissionId !== patientEmissionId) {
      prepared.forEach(file => URL.revokeObjectURL(file.url)); return;
    }
    generatedPatientFiles = prepared;
    if((psychologyDocuments.includes(protocolCode)||protocolCode==="pre_cirurgica")&&!definition.second){clinicalIssued.add(protocolCode);updateSummary();}
    showPatientDeliveryStage();

  } catch (error) {
    if(emissionId===patientEmissionId&&prepared.length){generatedPatientFiles=prepared;showPatientDeliveryStage();}
    else prepared.forEach(file => URL.revokeObjectURL(file.url));
    if (emissionId === patientEmissionId) alert(error.message);
  } finally {
    patientGenerationBusy=false;
    if (emissionId === patientEmissionId) { if(generatedPatientFiles.length)showPatientDeliveryStage();else{button.disabled=clinicalIssued.has(protocolCode);button.textContent=button.disabled?"Laudo emitido":priorText;} }
  }
}
function showPatientDeliveryStage(){
  const form=document.getElementById("patientForm"),button=form.querySelector(".patient-submit-btn");
  const ready=generatedPatientFiles.every(f=>f.published||f.deferred);
  const deferred=generatedPatientFiles.some(f=>f.deferred);
  const updated=generatedPatientFiles.some(f=>f.updated);
  const existingCard=generatedPatientFiles.some(f=>f.alreadyAvailable);
  const uncertain=generatedPatientFiles.some(f=>f.uncertain);
  const next=generatedPatientFiles.find(f=>!f.published&&!f.deferred);
  form.querySelectorAll("#patientFields input,#patientFields select,#patientFields textarea,#patientFields button").forEach(el=>el.disabled=true);
  // No new generation or form resubmission after an emission.
  button.type="button";button.onclick=()=>void advancePatientDelivery();
  const finish=form.querySelector("[data-patient-finish]");
  finish.hidden=ready;finish.disabled=patientDeliveryBusy||patientGenerationBusy;
  button.textContent=ready?"Finalizar consulta":uncertain?"Envio não confirmado":generatedPatientFiles.length>1?"Enviar "+next.title+" ao Discord":"Enviar ao Discord";
  button.disabled=patientDeliveryBusy||patientGenerationBusy||uncertain||(!ready&&!next?.ticket);
  document.getElementById("patientPdfActions")?.remove();
  const area=document.createElement("div");area.id="patientPdfActions";area.className="hp-patient-delivery";
  const status=document.createElement("p");status.className="finance-muted";status.setAttribute("role","status");
  status.textContent=ready?(deferred?"PDF preservado. Entrega ao tópico aguardando conferência da Direção.":updated?"Carteira de vacinação atualizada no Discord.":existingCard?"Carteira de vacinação existente preservada; nenhum novo envio ao tópico.":"Publicado no Discord."):uncertain?"Confira a publicação com a Direção. O reenvio está bloqueado.":"Documento emitido.";
  area.append(status);
  if(!ready)for(const file of generatedPatientFiles){
    const link=document.createElement("a");link.className="hp-patient-download";link.href=file.url;link.download=file.filename;
    link.textContent=generatedPatientFiles.length>1?"Baixar "+file.title:"Baixar PDF";area.append(link);
  }
  form.querySelector(".patient-form-actions").before(area);
}
async function advancePatientDelivery(){
  if(patientDeliveryBusy||!generatedPatientFiles.length)return;
  if(generatedPatientFiles.every(f=>f.published||f.deferred)){closePatientForm(true);return;}
  const file=generatedPatientFiles.find(f=>!f.published&&!f.deferred);
  if(file.uncertain||!file.ticket)return;
  patientDeliveryBusy=true;
  document.querySelector("#patientForm [data-patient-finish]").disabled=true;
  const button=document.querySelector("#patientForm .patient-submit-btn");button.disabled=true;button.textContent="Enviando…";
  try{
    const response=await fetch("/api/documents/send",{method:"POST",headers:{"Content-Type":"application/pdf","X-HP-PDF-Ticket":file.ticket},body:file.blob});
    const result=await response.json().catch(()=>null);
    if(response.ok&&result?.ok){if(result.pending===true)file.deferred=true;else {file.published=true;file.updated=result.updated===true;file.alreadyAvailable=result.already_available===true;}}
    else{
      // An explicit rejection or access/availability refusal occurred before publication.
      if(!result?.retryable&&![400,401,403].includes(response.status))file.uncertain=true;
      alert(result?.message||"O envio não foi confirmado.");
    }
  }catch(e){file.uncertain=true;alert("O envio não foi confirmado. Confira o canal com a Direção.");}
  finally{patientDeliveryBusy=false;showPatientDeliveryStage();}
}
/* HP_ADMIN_END */
function openSummary() {
  if(!catalogReady()||catalogLoading)return;
  updateSummary();
  summaryOverlay.classList.add("visible");
  summaryOverlay.setAttribute("aria-hidden", "false");
  document.body.classList.add("modal-open");
}

function closeSummary() {
  summaryOverlay.classList.remove("visible");
  summaryOverlay.setAttribute("aria-hidden", "true");
  document.body.classList.remove("modal-open");
}

function applyTheme(theme) {
  const normalized = theme === "light" ? "light" : "dark";
  document.documentElement.dataset.theme = normalized;
  const nextTheme = normalized === "dark" ? "claro" : "escuro";
  themeToggle.setAttribute("aria-label", `Ativar tema ${nextTheme}`);
  themeToggle.setAttribute("title", `Ativar tema ${nextTheme}`);
  themeToggle.querySelector(".theme-label").textContent = normalized === "dark" ? "Tema claro" : "Tema escuro";
}

function toggleTheme() {
  const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  applyTheme(next);
  try { localStorage.setItem("hospitalSulTheme", next); } catch (error) { /* armazenamento indisponível */ }
}

function render() {
  renderCatalog();
  updateTotal();
  if (summaryOverlay.classList.contains("visible")) updateSummary();
  syncCatalogNotice();
}

// Histórico exclusivamente da aba e da sessão autenticada; nunca no banco.
const hpAssistantStoreKey="hpAssistantTemporaryV2";
let hpAssistantHistory=[],hpAssistantContext=null,hpAssistantDialog=null,hpAssistantBusy=false,hpAssistantEpoch=0;
const hpAssistantNamespace=typeof HP_ASSISTANT_SESSION==="string"?HP_ASSISTANT_SESSION:"";
function hpAssistantClear(){
  hpAssistantEpoch++;
  hpAssistantHistory=[];hpAssistantContext=null;hpAssistantBusy=false;
  try{sessionStorage.removeItem(hpAssistantStoreKey);}catch(_){}
  if(hpAssistantDialog?.open)hpAssistantDialog.close();
  hpAssistantDialog?.remove();hpAssistantDialog=null;
}
(function restoreHpAssistant(){
  try{
    const d=JSON.parse(sessionStorage.getItem(hpAssistantStoreKey)||"null");
    if(!hpDirectionAccess||!hpAssistantNamespace||d?.session!==hpAssistantNamespace){
      sessionStorage.removeItem(hpAssistantStoreKey);return;
    }
    if(Array.isArray(d.history))hpAssistantHistory=d.history.filter(m=>m&&typeof m.text==="string"&&m.text.length<=6000&&typeof m.user==="boolean");
    if(["courses","second_copy"].includes(d.context))hpAssistantContext=d.context;
  }catch(_){try{sessionStorage.removeItem(hpAssistantStoreKey);}catch(__){}}
})();
window.addEventListener("pagehide",()=>{if(hpAssistantDialog?.open)hpAssistantDialog.close();});
function hpAssistantPersist(){
  if(!hpAssistantNamespace)return;
  try{sessionStorage.setItem(hpAssistantStoreKey,JSON.stringify({session:hpAssistantNamespace,history:hpAssistantHistory,context:hpAssistantContext}));}catch(_){}
}
function hpAssistantPlain(value){
  const s=value.normalize("NFKC");
  return value.trim().length>0&&value.trim().length<=300&&
    !/(?:https?\s*:|www\s*\.|[\w-]+\.(?:com|net|org|br|io|app|gg|dev|site|gov|edu|xyz|me|co|info|online|link)\b|:\/\/|[\\@<>{}`\[\]]|\b(?:javascript|data|file|ftp|mailto)\s*:)/i.test(s)&&
    !/\S{45,}/u.test(s)&&/^[\p{Script=Latin}\p{M}0-9 \n\r\t.,;:!?()'"\-–—/%+$ºª°&•]+$/u.test(s);
}
async function hpAssistantRequest(payload){
  const response=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
  if(response.status===401||response.status===403){hpAssistantClear();throw new Error("Acesso ao assistente não autorizado.");}
  const result=await response.json().catch(()=>null);
  if(!response.ok||!result?.ok)throw new Error(result?.message||"Não foi possível consultar a informação.");
  return result;
}
function hpAssistantFooter(){
  const footer=document.createElement("footer");
  footer.className="hp-assistant-footer";
  footer.innerHTML='<svg role="img" aria-label="Hospital do Sul" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="17" rx="2"/><path d="M9 9h6m-3-3v6M8 21v-5h8v5"/></svg><span>Hospital do Sul • SIS-HPSUL</span><svg role="img" aria-label="Aeromédico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M3 5h18m-9 0v3M3 12l4 1h3m-7-1V9m0 3v3m7-7h5a5 5 0 0 1 5 5v2H9a3 3 0 0 1-3-3l4-4Zm-1 7v3m8-3v3M6 19h14"/></svg>';
  return footer;
}
function openHpAssistant(start="ask",returnFocus=null){
  if(start==="manage"){openHpAssistantManagement(returnFocus);return;}
  if(!hpDirectionAccess||document.body.classList.contains("modal-open")||
     document.querySelector(".finance-overlay:not([hidden]), .patient-overlay.visible, .summary-overlay.visible, dialog[open]"))return;
  const teaser=document.getElementById("hpAssistantTeaser");
  if(!teaser)return;
  const focusTarget=returnFocus||document.getElementById("hpAssistantTeaserOpen");
  const dialog=document.createElement("dialog");
  hpAssistantDialog=dialog;
  dialog.className="hp-assistant-teaser hp-assistant-chat";
  dialog.setAttribute("aria-labelledby","hpAssistantChatTitle");
  const header=teaser.querySelector("header").cloneNode(true);
  header.querySelector("h2").id="hpAssistantChatTitle";
  header.querySelector(".hp-assistant-heading p").textContent="Fase de testes • Direção";
  const close=header.querySelector("button");
  close.removeAttribute("id");close.setAttribute("aria-label","Minimizar assistente");close.title="Minimizar assistente";close.textContent="−";
  dialog.append(header);
  const main=document.createElement("div");
  main.className="hp-assistant-chat-body";
  main.innerHTML='<div class="hp-assistant-conversation" aria-live="polite" aria-relevant="additions" role="log"></div><p class="hp-assistant-chat-status" role="status"></p><form class="hp-assistant-question"><textarea aria-label="Digite sua mensagem" name="pergunta" maxlength="300" rows="2" placeholder="Digite sua mensagem..." required disabled></textarea><button type="submit" title="Enviar mensagem" aria-label="Enviar mensagem" disabled><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M22 2 7 17M22 2l-7 20-4-9-9-4 20-7Z"/></svg></button></form>';
  dialog.append(main,hpAssistantFooter());
  document.body.append(dialog);
  const conversation=main.querySelector(".hp-assistant-conversation"), form=main.querySelector("form"), input=form.elements.pergunta, send=form.querySelector("button"), status=main.querySelector("[role=status]");
  let closed=false,authorized=false;
  const greeting="Olá! Como posso ajudar você hoje?";
  function renderChat(){
    if(closed||!authorized)return;
    conversation.replaceChildren();
    for(const m of [{user:false,text:greeting},...hpAssistantHistory]){
      const p=document.createElement("p");
      p.className="hp-assistant-message"+(m.user?" hp-assistant-message-user":"");
      p.textContent=m.text;conversation.append(p);
    }
    conversation.scrollTop=conversation.scrollHeight;
    input.disabled=false;send.disabled=hpAssistantBusy;
    status.textContent=hpAssistantBusy?"Consultando a base oficial...":"";
  }
  dialog.addEventListener("hp-assistant-update",renderChat);
  function notifyChat(){
    hpAssistantDialog?.dispatchEvent(new Event("hp-assistant-update"));
  }
  function dismiss(){
    if(closed)return;
    closed=true;
    if(dialog.open)dialog.close();
    dialog.remove();
    if(hpAssistantDialog===dialog)hpAssistantDialog=null;
    if(!document.querySelector(".finance-overlay:not([hidden]), .patient-overlay.visible, .summary-overlay.visible, dialog[open]"))document.body.classList.remove("modal-open");
    focusTarget?.focus({preventScroll:true});
  }
  close.addEventListener("click",dismiss);
  dialog.addEventListener("cancel",e=>{e.preventDefault();dismiss();});
  dialog.addEventListener("keydown",e=>{if(e.key==="Escape")e.stopPropagation();});
  dialog.addEventListener("close",dismiss);
  input.addEventListener("keydown",e=>{
    if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){e.preventDefault();if(!hpAssistantBusy)form.requestSubmit();}
  });
  // No files or images may be dropped or pasted; text only.
  input.addEventListener("paste",e=>{
    if([...e.clipboardData.items].some(i=>i.kind==="file")||!hpAssistantPlain(e.clipboardData.getData("text/plain"))){e.preventDefault();status.textContent="Somente texto institucional, sem links ou anexos.";}
  });
  input.addEventListener("drop",e=>{e.preventDefault();status.textContent="Não são aceitos arquivos ou conteúdo arrastado.";});
  form.addEventListener("submit",async e=>{
    e.preventDefault();
    const q=input.value.trim();
    if(!authorized||hpAssistantBusy)return;
    if(!hpAssistantPlain(q)){status.textContent="Envie somente texto relacionado ao SIS-HPSUL, sem links, anexos ou códigos.";return;}
    hpAssistantBusy=true;input.value="";const epoch=hpAssistantEpoch;
    hpAssistantHistory.push({user:true,text:q});hpAssistantPersist();notifyChat();
    try{
      const d=await hpAssistantRequest({action:"assistant_ask",pergunta:q,contexto:hpAssistantContext});
      if(epoch!==hpAssistantEpoch)return;
      hpAssistantHistory.push({user:false,text:d.resposta});
      hpAssistantContext=["courses","second_copy"].includes(d.contexto)?d.contexto:null;
    }catch(error){if(epoch!==hpAssistantEpoch)return;hpAssistantHistory.push({user:false,text:error.message});hpAssistantContext=null;}
    finally{
      if(epoch===hpAssistantEpoch){hpAssistantBusy=false;hpAssistantPersist();notifyChat();if(!closed)input.focus();}
    }
  });
  try{dialog.showModal();}catch{dialog.remove();hpAssistantDialog=null;return;}
  document.body.classList.add("modal-open");
  status.textContent="Verificando acesso...";
  void hpAssistantRequest({action:"assistant_open"}).then(()=>{
    if(closed)return;authorized=true;renderChat();input.focus();
  }).catch(e=>{if(!closed)status.textContent=e.message;});
}

// Assistente funcional: exclusivamente Diretor e Diretora. O teaser original
// continua inalterado para os demais funcionários.
function openHpAssistantManagement(returnFocus=null){
  if(!hpDirectionAccess||document.body.classList.contains("modal-open")||
     document.querySelector(".finance-overlay:not([hidden]), .patient-overlay.visible, .summary-overlay.visible, dialog[open]"))return;
  const teaser=document.getElementById("hpAssistantTeaser");
  if(!teaser)return;
  const dialog=document.createElement("dialog");
  dialog.className="hp-assistant-teaser hp-assistant-functional hp-assistant-management-only";
  dialog.setAttribute("aria-labelledby","hpAssistantFunctionalTitle");
  const header=teaser.querySelector("header").cloneNode(true);
  header.querySelector("h2").id="hpAssistantFunctionalTitle";
  header.querySelector("h2").textContent="Base de conhecimento";
  header.querySelector(".hp-assistant-heading p").textContent="Fase de testes • Direção";
  const close=header.querySelector("button");
  close.removeAttribute("id");
  close.setAttribute("aria-label","Fechar assistente");
  dialog.append(header);
  const main=document.createElement("div");
  main.className="hp-assistant-functional-main";
  main.innerHTML=`  <section data-assistant-panel="manage">
    <div class="hp-assistant-management">
      <label>Resposta oficial<select name="artigo"><option value="">Nova resposta</option></select></label>
      <form class="hp-assistant-editor">
        <label>Categoria<select name="categoria" required></select></label>
        <label>Pergunta<input name="pergunta" maxlength="300" required></label>
        <label>Resposta oficial<textarea name="resposta" maxlength="3000" rows="5" required></textarea></label>
        <label>Frases de busca (uma por linha)<textarea name="palavras" maxlength="1452" rows="3"></textarea></label>
        <label>Acesso previsto<select name="acesso"><option value="direcao">Direção</option><option value="funcionarios">Funcionários (liberação futura)</option></select></label>
        <label class="hp-assistant-check"><input type="checkbox" name="ativo" checked> Resposta ativa</label>
        <small>A liberação atual permanece exclusiva da Direção, independentemente do acesso previsto.</small>
        <button type="submit" class="finance-button primary" disabled>Salvar resposta</button>
      </form>
      <p role="status" data-assistant-manage-status></p>
      <details data-assistant-review><summary>Perguntas não compreendidas</summary><div class="finance-actions"><button type="button" class="finance-button" data-assistant-review-refresh>Atualizar</button></div><p role="status" data-assistant-review-status></p><div data-assistant-review-list></div></details>
    </div>
  </section>`;
  dialog.append(main,hpAssistantFooter());
  document.body.append(dialog);
  const editor=main.querySelector(".hp-assistant-editor"), picker=main.querySelector('[name="artigo"]');
  const status=main.querySelector("[data-assistant-manage-status]");
  const submit=editor.querySelector('button[type="submit"]');
  let articles=[], current=null, loaded=false, busy=false, closed=false, pendingNew=null, reviewBusy=false;
  const review=main.querySelector("[data-assistant-review]"), reviewStatus=review.querySelector("[data-assistant-review-status]"), reviewList=review.querySelector("[data-assistant-review-list]");
  async function reviewLoad(){
    if(reviewBusy||closed)return;
    reviewBusy=true;reviewStatus.textContent="Consultando…";
    try{
      const d=await request({action:"assistant_review_list"});
      if(closed)return;
      reviewList.replaceChildren();
      for(const r of d.perguntas){
        const card=document.createElement("article");card.className="finance-card";
        const title=document.createElement("b");title.textContent=r.frase;
        const meta=document.createElement("p");meta.className="finance-muted";meta.textContent=r.ocorrencias+" ocorrência(s) · "+new Date(r.ultima_em).toLocaleString("pt-BR");
        const choice=document.createElement("select");choice.setAttribute("aria-label","Resposta oficial");choice.append(new Option("Selecione uma resposta",""),...articles.filter(a=>a.ativo).map(a=>new Option(a.pergunta,String(a.id))));
        const controls=document.createElement("div");controls.className="finance-actions";
        for(const [label,kind] of [["Vincular resposta","link"],["Cadastrar resposta","new"],["Descartar","discard"]]){
          const b=document.createElement("button");b.type="button";b.className="finance-button";b.textContent=label;
          b.addEventListener("click",async()=>{
            if(busy||reviewBusy||!loaded)return;
            if(kind==="new"){
              picker.value="";selectArticle();pendingNew=r.id;editor.elements.pergunta.value=r.frase;editor.elements.palavras.value=r.frase;editor.elements.resposta.focus();return;
            }
            if(kind==="link"&&!choice.value){reviewStatus.textContent="Selecione uma resposta oficial.";return;}
            if(!confirm("Confirma esta ação?"))return;
            reviewBusy=true;b.disabled=true;
            try{
              await request(kind==="link"?{action:"assistant_review_link",id:r.id,artigo_id:Number(choice.value)}:{action:"assistant_review_discard",id:r.id});
              if(kind==="link")await load(picker.value);
              if(pendingNew===r.id)pendingNew=null;
              reviewBusy=false;await reviewLoad();
            }catch(e){reviewStatus.textContent=e.message;}finally{reviewBusy=false;b.disabled=false;}
          });controls.append(b);
        }
        card.append(title,meta,choice,controls);reviewList.append(card);
      }
      reviewStatus.textContent=d.perguntas.length?d.perguntas.length+" pendente(s).":"Nenhuma pergunta pendente.";
    }catch(e){if(!closed)reviewStatus.textContent=e.message;}
    finally{reviewBusy=false;}
  }
  review.addEventListener("toggle",()=>{if(review.open)void reviewLoad();});
  review.querySelector("[data-assistant-review-refresh]").addEventListener("click",()=>void reviewLoad());
  async function request(payload){return hpAssistantRequest(payload);}
  function selectArticle(){
    current=articles.find(a=>String(a.id)===picker.value)||null;
    editor.elements.categoria.value=current?.categoria||editor.elements.categoria.options[0]?.value||"";
    editor.elements.pergunta.value=current?.pergunta||"";
    editor.elements.resposta.value=current?.resposta||"";
    editor.elements.palavras.value=(current?.palavras_chave||[]).join("\n");
    editor.elements.acesso.value=current?.acesso||"direcao";
    editor.elements.ativo.checked=current?.ativo??true;
  }
  async function load(selected=""){
    submit.disabled=true;picker.disabled=true;status.textContent="Consultando a base...";
    try{
      const d=await request({action:"assistant_list"});
      if(closed)return;
      articles=d.artigos;
      const options=articles.map(a=>new Option(a.categoria+" — "+a.pergunta+(a.ativo?"":" (inativa)"),String(a.id)));
      picker.replaceChildren(new Option("Nova resposta",""),...options);
      editor.elements.categoria.replaceChildren(...d.categorias.map(c=>new Option(c,c)));
      picker.value=String(selected);
      selectArticle();loaded=true;
      status.textContent=articles.length+" respostas cadastradas.";
    }catch(error){if(!closed){loaded=false;status.textContent=error.message;}}
    finally{if(!closed){submit.disabled=!loaded;picker.disabled=!loaded;}}
  }
  picker.addEventListener("change",()=>{pendingNew=null;selectArticle();});
  editor.addEventListener("submit",async e=>{
    e.preventDefault();if(!loaded||busy)return;
    const f=editor.elements;
    const phrases=f.palavras.value.split("\n").map(v=>v.trim()).filter(Boolean);
    if(phrases.length>12||phrases.some(v=>v.length>120)){status.textContent="Informe até 12 frases de busca, de até 120 caracteres cada.";return;}
    busy=true;submit.disabled=true;picker.disabled=true;
    status.textContent="Salvando...";
    try{
      const d=await request({action:"assistant_save",id:current?.id??null,versao:current?.versao??null,
        categoria:f.categoria.value,pergunta:f.pergunta.value,resposta:f.resposta.value,
        palavras_chave:phrases,acesso:f.acesso.value,ativo:f.ativo.checked});
      if(closed)return;
      const linkedId=pendingNew;pendingNew=null;
      await load(d.artigo.id);
      if(!closed&&loaded){
        status.textContent="Resposta oficial salva.";
        if(linkedId!==null){
          try{await request({action:"assistant_review_link",id:linkedId,artigo_id:Number(d.artigo.id)});await reviewLoad();}
          catch(e){status.textContent="Resposta salva. A revisão permanece pendente; "+e.message;}
        }
      }
    }catch(error){if(!closed)status.textContent=error.message;}
    finally{busy=false;if(!closed){submit.disabled=!loaded;picker.disabled=!loaded;}}
  });
  function dismiss(){
    if(closed)return;
    closed=true;
    if(dialog.open)dialog.close();
    dialog.remove();
    if(!document.querySelector(".finance-overlay:not([hidden]), .patient-overlay.visible, .summary-overlay.visible, dialog[open]"))document.body.classList.remove("modal-open");
    (returnFocus||document.getElementById("hpAssistantTeaserOpen"))?.focus({preventScroll:true});
  }
  close.addEventListener("click",dismiss);
  dialog.addEventListener("cancel",e=>{e.preventDefault();dismiss();});
  dialog.addEventListener("keydown",e=>{if(e.key==="Escape")e.stopPropagation();});
  dialog.addEventListener("close",dismiss);
  try{dialog.showModal();}catch{dialog.remove();return;}
  document.body.classList.add("modal-open");
  void load();
}


// Original first-look announcement for other employees.
(function bindAssistantTeaser(){
  const opener=document.getElementById("hpAssistantTeaserOpen");
  const dialog=document.getElementById("hpAssistantTeaser");
  if(!opener||!dialog||typeof dialog.showModal!=="function")return;
  // Re-arm after becoming visible; never vibrate over an open dialog.
  let vibrationTimer=null, vibrationEnd=null;
  const vibrationPaused=()=>document.hidden||document.querySelector("dialog[open],.finance-overlay:not([hidden]),.patient-overlay.visible,.summary-overlay.visible")||document.body.classList.contains("modal-open")||window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  function syncVibration(){
    if(vibrationPaused()){
      if(vibrationTimer!==null)clearTimeout(vibrationTimer);
      if(vibrationEnd!==null)clearTimeout(vibrationEnd);
      vibrationTimer=vibrationEnd=null;
      if(opener.classList.contains("hp-assistant-vibrate"))opener.classList.remove("hp-assistant-vibrate");
      return;
    }
    if(vibrationTimer!==null)return;
    vibrationTimer=setTimeout(()=>{
      vibrationTimer=null;
      if(vibrationPaused()){syncVibration();return;}
      opener.classList.add("hp-assistant-vibrate");
      vibrationEnd=setTimeout(()=>{vibrationEnd=null;opener.classList.remove("hp-assistant-vibrate");},1000);
      syncVibration();
    },12000);
  }
  const vibrationObserver=new MutationObserver(syncVibration);
  vibrationObserver.observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:["open","hidden","class"]});
  document.addEventListener("visibilitychange",syncVibration);
  window.matchMedia?.("(prefers-reduced-motion: reduce)")?.addEventListener?.("change",syncVibration);
  syncVibration();

  const parts=Array.from(dialog.querySelectorAll("[data-teaser-part]"));
  const messages=dialog.querySelector(".hp-assistant-messages");
  const closer=document.getElementById("hpAssistantTeaserClose");
  const timeouts=new Set();
  let openedByTeaser=false;
  function clearTimers(){for(const id of timeouts)clearTimeout(id);timeouts.clear();}
  function schedule(fn,ms){
    const id=setTimeout(()=>{timeouts.delete(id);if(dialog.open)fn();},ms);
    timeouts.add(id);
  }
  function dismiss(){
    clearTimers();
    if(dialog.open)dialog.close();
    if(!openedByTeaser)return;
    openedByTeaser=false;
    if(!document.querySelector(".finance-overlay:not([hidden]), .patient-overlay.visible, .summary-overlay.visible, dialog[open]")){
      document.body.classList.remove("modal-open");
    }
    opener.focus({preventScroll:true});
  }
  opener.addEventListener("click",()=>{
    if(dialog.open||document.body.classList.contains("modal-open")||
       document.querySelector(".finance-overlay:not([hidden]), .patient-overlay.visible, .summary-overlay.visible, dialog[open]"))return;
    if(hpDirectionAccess){openHpAssistant("ask",opener);return;}
    clearTimers();
    parts.forEach(p=>p.hidden=true);
    messages.scrollTop=0;
    try{dialog.showModal();}catch{return;}
    openedByTeaser=true;
    document.body.classList.add("modal-open");
    const reduced=window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const delays=[0,1500,3500,5700,7900];
    parts.forEach((part,i)=>{
      const reveal=()=>{part.hidden=false;messages.scrollTop=messages.scrollHeight;};
      if(reduced||i===0)reveal();
      else schedule(reveal,delays[i]);
    });
    schedule(dismiss,(reduced?0:delays[parts.length-1])+15000);
  });
  closer.addEventListener("click",dismiss);
  dialog.addEventListener("cancel",event=>{event.preventDefault();dismiss();});
  dialog.addEventListener("keydown",event=>{if(event.key==="Escape")event.stopPropagation();});
  dialog.addEventListener("close",()=>{if(!dialog.open)dismiss();});
})();

// Central Operacional: touch navigation is confined to the category workspace.
let hpCatalogNavigationAnimation=null;
function animateCatalogNavigation(backward){
  if(!window.matchMedia?.("(any-pointer: coarse)").matches||
     window.matchMedia?.("(prefers-reduced-motion: reduce)").matches)return;
  const view=selectedCategoryIndex===null?categorySidebar:categoryWorkspace;
  hpCatalogNavigationAnimation?.cancel();
  hpCatalogNavigationAnimation=view.animate?.([
    {opacity:.65,transform:"translateX("+(backward?-8:8)+"px)"},
    {opacity:1,transform:"translateX(0)"}
  ],{duration:180,easing:"ease-out"});
}
function backCatalogLevel(allCategories=false,restoreFocus=false){
  if(selectedCategoryIndex===null)return false;
  if(!allCategories&&selectedSpecialtyIndex!==null){
    selectedSpecialtyIndex=null;renderWorkspace();
  }else{
    selectedCategoryIndex=null;selectedSpecialtyIndex=null;renderCatalog();
    if(restoreFocus)categorySidebar.querySelector("button")?.focus();
  }
  animateCatalogNavigation(true);
  return true;
}
function hpCatalogGestureBlocked(){
  return document.body.classList.contains("modal-open")||
    !!document.querySelector(".finance-overlay:not([hidden]), .patient-overlay.visible, .summary-overlay.visible");
}
(function bindCatalogBackGesture(){
  let start=null;
  const ignored="input,textarea,select,a,label,[contenteditable],.quantity-control,[role=slider],[role=dialog],button:not([data-specialty-index])";
  categoryWorkspace.addEventListener("touchstart",event=>{
    start=null;
    if(event.touches.length!==1||selectedCategoryIndex===null||hpCatalogGestureBlocked()||
       event.target.closest?.(ignored))return;
    const t=event.touches[0],width=document.documentElement.clientWidth;
    // Leave the screen edges to native OS/browser gestures.
    if(t.clientX<28||t.clientX>width-28)return;
    start={id:t.identifier,x:t.clientX,y:t.clientY,time:performance.now(),
      width,category:selectedCategoryIndex,specialty:selectedSpecialtyIndex};
  },{passive:true});
  categoryWorkspace.addEventListener("touchmove",event=>{
    if(!start)return;
    if(event.touches.length!==1||hpCatalogGestureBlocked()){start=null;return;}
    const t=event.touches[0];
    if(t.identifier!==start.id){start=null;return;}
    const dx=t.clientX-start.x,dy=Math.abs(t.clientY-start.y);
    // Reject scrolling and direction changes; never interfere with a vertical pan.
    if(dx<-18||dy>40||(dy>18&&dy>Math.abs(dx))){start=null;}
  },{passive:true});
  categoryWorkspace.addEventListener("touchcancel",()=>{start=null;},{passive:true});
  categoryWorkspace.addEventListener("touchend",event=>{
    const gesture=start;start=null;
    if(!gesture||event.touches.length!==0||hpCatalogGestureBlocked()||
       selectedCategoryIndex!==gesture.category||selectedSpecialtyIndex!==gesture.specialty||
       gesture.width!==document.documentElement.clientWidth)return;
    const t=Array.from(event.changedTouches).find(t=>t.identifier===gesture.id);
    if(!t||!event.cancelable)return;
    const dx=t.clientX-gesture.x,dy=Math.abs(t.clientY-gesture.y);
    const threshold=Math.max(64,Math.min(96,gesture.width*.18));
    if(performance.now()-gesture.time>900||dx<threshold||dy>40||dx<dy*1.8)return;
    event.preventDefault(); // Suppress a synthesized click after a recognized swipe.
    backCatalogLevel();
  },{passive:false});
})();

catalog.addEventListener("click", event => {
  if(event.target.closest("[data-monthly-award]")){void openMonthlyAwardAdmin();return;}
  const copyButton=event.target.closest("[data-copy-doc]");
  if(copyButton){openSecondCopy("hospital",copyButton.dataset.copyDoc);return;}
  const courseButton=event.target.closest("[data-training-course],[data-reprint-course]");
  if(courseButton){openCertificateReprint(courseButton.dataset.reprintCourse||trainingCode[courseButton.dataset.trainingCourse]);return;}
  if(event.target.closest("[data-availability-admin]")){openAvailabilityAdmin();return;}
  if(event.target.closest("[data-surgery-authorization]")){openSurgeryAuthorization();return;}
  if(event.target.closest("[data-assistant-manage]")){openHpAssistant("manage",event.target.closest("[data-assistant-manage]"));return;}
  if(event.target.closest("[data-protocol-management]")){openProtocolManagement();return;}
  if(event.target.closest("[data-prontuario-open]")){openProntuario();return;}
  const actionButton = event.target.closest("[data-action]");
  if (actionButton) {
    if(actionButton.dataset.action==="catalog-retry"){refreshCatalog(true);return;}
    if(actionButton.dataset.action==="back-categories"){
      backCatalogLevel(true,true);return;
    }
    if (actionButton.dataset.action === "back-specialties") {
      backCatalogLevel();
      return;
    }
    const name = actionButton.dataset.name;
    if (name) changeQuantity(name, actionButton.dataset.action === "increase" ? 1 : -1);
    return;
  }

  const categoryButton = event.target.closest("[data-category-index]");
  if (categoryButton) {
    const nextIndex = Number(categoryButton.dataset.categoryIndex);
    if (Number.isInteger(nextIndex) && data[nextIndex] && !blockedCategory(data[nextIndex])) {
      selectedCategoryIndex = nextIndex;
      selectedSpecialtyIndex = null;
      renderCatalog();
      animateCatalogNavigation(false);
    }
    return;
  }

  const specialtyButton = event.target.closest("[data-specialty-index]");
  if (specialtyButton) {
    const nextIndex = Number(specialtyButton.dataset.specialtyIndex);
    const category = data[selectedCategoryIndex];
    if (category?.groups?.[nextIndex] && !blockedGroup(category,category.groups[nextIndex])) {
      selectedSpecialtyIndex = nextIndex;
      renderWorkspace();
      animateCatalogNavigation(false);
    }
  }
});

document.addEventListener("keydown", event => {
  if (event.key === "Escape") { if (typeof closePatientForm === "function") closePatientForm(); closeSummary(); }
});
/* HP_ADMIN_BEGIN */
patientOverlay.addEventListener("click", event => { if (event.target === patientOverlay) closePatientForm(); });
/* HP_ADMIN_END */

const specializationIcons={psicologia:"brain",obstetricia:"pregnant",pediatria:"baby",cirurgia:"scalpel",anestesiologia:"syringe"};
const trainingCode={trainingAero:"aeromedico",trainingSoc:"socorrista",trainingGam:"gam"};
const allTrainingCards=[{key:"trainingAero",title:"Formação de Aeromédico"},{key:"trainingSoc",title:"Formação de Socorrista"},{key:"trainingGam",title:"Formação no GAM"}];
const allSpecializationCards=[["psicologia","Psicologia"],["obstetricia","Obstetrícia"],["pediatria","Pediatria"],["cirurgia","Cirurgia"],["anestesiologia","Anestesiologia"]].map(([codigo,nome])=>({codigo,nome:"Especialização em "+nome}));
function specializationCard(course){
  const allowed=hpDocumentPerms.segunda_via_certificados===true;
  const title=allowed?"2ª Via Certificado de "+hpCertificateCopyTitles[course.codigo]:course.nome;
  if(blockedCourse(course.codigo))return lockedCard(title,"specialty-card");
  const inside=`<span class="specialty-card-icon">${categoryIcon(specializationIcons[course.codigo]||"graduationCap")}</span><span class="specialty-card-copy"><strong>${escapeHTML(title)}</strong><small>Segunda via de certificado</small></span>`;
  return allowed?`<button type="button" class="specialty-card" data-reprint-course="${escapeHTML(course.codigo)}">${inside}<span class="hp-surgery-lookup-icon" aria-hidden="true">${categoryIcon("search")}</span></button>`:`<article class="specialty-card">${inside}</article>`;
}
function hasProntuarioAccess(){return !!hpDocumentPerms.prontuarios_consulta?.length||hpDocumentPerms.historico_cirurgico===true;}
function prontuarioCard(){
  return hasProntuarioAccess()?`<button type="button" class="specialty-card" data-prontuario-open><span class="specialty-card-icon">${categoryIcon("clipboard")}</span><span class="specialty-card-copy"><strong>Consultar prontuários</strong><small>Documentos e laudos internos</small></span><span class="specialty-card-arrow" aria-hidden="true">→</span></button>`:"";
}
function preparedAssessmentMarkup(policy){
  const questions=Number(policy?.questoes),minimum=Number(policy?.minimo_acertos),limit=Number(policy?.limite_laudo);
  if(questions!==10||minimum!==6||limit!==2000)return "";
  return `<h3 class="rh-section-title">Etapas da especialização</h3>
    <article class="finance-card rh-course-row"><b>Prova teórica</b><p>${questions} questões · Uma tentativa · Mínimo de ${minimum} acertos</p></article>
    <article class="finance-card rh-course-row"><b>Estágio supervisionado</b><p>Designação pela Direção · 5 consultas · Laudo definitivo do supervisor</p></article>
    <article class="finance-card rh-course-row"><b>Decisão final</b><p>Exclusiva da Direção · Certificação após aprovação</p></article>`;
}
function syncSpecializationCategory(perms){
  const previous=JSON.stringify([hpDocumentPerms.segunda_via_documentos,hpDocumentPerms.segunda_via_certificados,hpDocumentPerms.prontuarios_consulta,hpDocumentPerms.gerenciar_provas,hpDocumentPerms.historico_cirurgico,hpDocumentPerms.autorizacao_cirurgica]);
  hpDocumentPerms=perms||{};
  if(hpDocumentPerms.segunda_via_documentos!==true&&!catalogLocked()){hpCopyPending=[];hpCopyPendingLoaded=false;}
  const allowed=hpDocumentPerms.segunda_via_certificados===true;
  const specs=Array.isArray(perms?.especializacoes_gestao)?perms.especializacoes_gestao:[];
  const selected=data[selectedCategoryIndex]?.category;
  let changed=previous!==JSON.stringify([hpDocumentPerms.segunda_via_documentos,hpDocumentPerms.segunda_via_certificados,hpDocumentPerms.prontuarios_consulta,hpDocumentPerms.gerenciar_provas,hpDocumentPerms.historico_cirurgico,hpDocumentPerms.autorizacao_cirurgica]);
  const sync=(category,entry)=>{
    const index=data.findIndex(c=>c.category===category);
    if(index>=0&&entry&&JSON.stringify(data[index])===JSON.stringify(entry))return;
    if(index<0&&!entry)return;
    changed=true;
    if(index>=0)data.splice(index,1);
    if(entry)data.splice(index>=0?index:entry.administration?data.length:Math.max(0,data.findIndex(c=>c.prontuarios||c.rh)),0,entry);
  };
  const courses=allowed?allTrainingCards:hpCourses;
  const specialties=allowed?allSpecializationCards.map(c=>({...c,...specs.find(x=>x.codigo===c.codigo)})):specs;
  sync("Formação e Certificação",courses.length||hpCourseDirection||specialties.length?{category:"Formação e Certificação",icon:"graduationCap",access:allowed?"Segunda via de certificados":"Cursos e certificações",courses,specialties,items:[]}:null);
  sync("Especializações Médicas",hasProntuarioAccess()?{category:"Especializações Médicas",icon:"medicine",access:"Médicos credenciados",prontuarios:true,items:[]}:null);
  const financialAdmin=typeof hpDirectionAccess!=="undefined"&&hpDirectionAccess;
  sync("Painel Administrativo",financialAdmin||hpDocumentPerms.gerenciar_provas===true?{category:"Painel Administrativo",icon:"settings",administration:true,access:"APENAS DIREÇÃO",items:[]}:null);
  const ti=data.findIndex(c=>c.category==="Formação e Certificação"),si=data.findIndex(c=>c.prontuarios);
  if(ti>=0&&si>=0&&si<ti){const [spec]=data.splice(si,1);data.splice(data.findIndex(c=>c.rh),0,spec);changed=true;}
  if(!changed)return;
  const index=data.findIndex(c=>c.category===selected);
  selectedCategoryIndex=index<0?null:index;
  if(index<0)selectedSpecialtyIndex=null;
  renderCatalog();
}
function trainingGroupsMarkup(category){
  const operational=category.courses||[],specialties=category.specialties||[];
  const part=(title,cards,request)=>`<section class="training-section"><h3 class="training-section-title">${escapeHTML(title)}</h3><div class="specialty-grid">${cards}${request}</div></section>`;
  return (operational.length||hpCourseDirection?part("Urgências/Emergências Médicas",operational.map(trainingCourseCard).join(""),rhInstructorCard(false)):"")+
    (specialties.length?part("Especializações Médicas",specialties.map(specializationCard).join(""),rhInstructorCard(true)):"");
}
function trainingCourseCard(course){
  const allowed=hpDocumentPerms.segunda_via_certificados===true;
  const title=allowed?"2ª Via Certificado de "+hpCertificateCopyTitles[trainingCode[course.key]]:course.title;
  if(blockedCourse(trainingCode[course.key]))return lockedCard(title,"specialty-card");
  const inside=`<span class="specialty-card-icon">${categoryIcon(course.key==="trainingAero"?"helicopter":course.key==="trainingGam"?"motorcycle":"ambulance")}</span><span class="specialty-card-copy"><strong>${escapeHTML(title)}</strong><small>Segunda via de certificado</small></span>`;
  return allowed?`<button type="button" class="specialty-card training-course-card" data-training-course="${escapeHTML(course.key)}">${inside}<span class="hp-surgery-lookup-icon" aria-hidden="true">${categoryIcon("search")}</span></button>`:`<article class="specialty-card training-course-card">${inside}</article>`;
}
let documentControlOverlay=null,documentControlURL=null;
function closeDocumentControl(){
  if(!documentControlOverlay)return;
  if(documentControlURL)URL.revokeObjectURL(documentControlURL);
  documentControlURL=null;documentControlOverlay.remove();documentControlOverlay=null;
  document.body.classList.toggle("modal-open",summaryOverlay.classList.contains("visible")||document.getElementById("patientOverlay")?.classList.contains("visible"));
}
function documentControlModal(title,subtitle,body){
  closeDocumentControl();
  const overlay=document.createElement("div");overlay.className="patient-overlay visible hp-document-control";
  overlay.innerHTML=`<section class="patient-modal" role="dialog" aria-modal="true" aria-labelledby="hpDocControlTitle"><header class="patient-modal-header"><div><h2 id="hpDocControlTitle">${escapeHTML(title)}</h2><p>${escapeHTML(subtitle)}</p></div><button type="button" class="summary-close" data-doc-close aria-label="Fechar">×</button></header><div class="patient-form">${body}</div></section>`;
  documentControlOverlay=overlay;document.body.append(overlay);document.body.classList.add("modal-open");
  overlay.querySelectorAll("[data-doc-close]").forEach(b=>b.addEventListener("click",closeDocumentControl));
  overlay.addEventListener("click",e=>{if(e.target===overlay)closeDocumentControl();});
  return overlay;
}
async function documentControlRequest(payload){
  const r=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
  if(!r.ok)throw new Error((await r.json().catch(()=>({}))).message||"Não foi possível concluir.");
  return r;
}
async function openAvailabilityAdmin(){
  if(!hpDirectionAccess)return;
  const overlay=documentControlModal("Disponibilidade dos serviços","Controle exclusivo da Direção",'<div data-availability-list></div><p role="status" data-availability-status></p>');
  const list=overlay.querySelector("[data-availability-list]"),status=overlay.querySelector("[data-availability-status]");
  let busy=false;
  function display(d){
    if(!overlay.isConnected)return;
    const map=new Map(d.alvos.map(a=>[a.chave,a])),blocked=new Set(d.bloqueados);
    function branch(parent,depth=0){
      if(depth>5)return "";
      return d.alvos.filter(a=>a.pai===parent).map(a=>{
        const own=blocked.has(a.chave);let inherited=false,p=a.pai;
        while(p&&map.has(p)){if(blocked.has(p)){inherited=true;break;}p=map.get(p).pai;}
        const children=branch(a.chave,depth+1);
        return `<div class="hp-availability-admin-row"><div class="finance-row"><strong>${escapeHTML(a.chave==="cursos:formacao"?"Urgências/Emergências Médicas":a.nome)}</strong><button type="button" class="finance-button" data-key="${escapeHTML(a.chave)}" data-blocked="${own}">${own?"Desbloquear":"Bloquear"}</button></div>${inherited?'<small class="finance-muted">Bloqueado pela categoria superior</small>':""}</div>${children?'<div class="hp-availability-children">'+children+'</div>':""}`;
      }).join("");
    }
    list.innerHTML=branch(null);
  }
  async function load(payload){
    if(busy)return;busy=true;hpAvailabilityAdminBusy=true;status.textContent="Consultando…";list.querySelectorAll("button").forEach(b=>b.disabled=true);
    const seq=++hpAvailabilitySequence;
    try{const d=await (await documentControlRequest(payload)).json();if(seq===hpAvailabilitySequence)applyAvailability(d);display(d);status.textContent="";}
    catch(e){status.textContent=e.message;}
    finally{busy=false;hpAvailabilityAdminBusy=false;list.querySelectorAll("button").forEach(b=>b.disabled=false);}
  }
  list.addEventListener("click",e=>{const b=e.target.closest("[data-key]");if(!b||busy)return;const blocked=b.dataset.blocked!=="true";void load({action:"availability_set",key:b.dataset.key,blocked});});
  await load({action:"availability_list"});
}
const hpCertificateCopyTitles={aeromedico:"Aeromédico",socorrista:"Socorrista",gam:"GAM",psicologia:"Especialização em Psicologia",obstetricia:"Especialização em Obstetrícia",pediatria:"Especialização em Pediatria",cirurgia:"Especialização em Cirurgia",anestesiologia:"Especialização em Anestesiologia"};
function secondCopyCards(category){
  const section=(title,html)=>html?'<section class="training-section"><h3 class="training-section-title">'+escapeHTML(title)+'</h3><div class="specialty-grid">'+html+'</div></section>':"";
  const card=(title,attr,info,icon)=>'<button type="button" class="specialty-card hp-copy-card" '+attr+'><span class="specialty-card-icon">'+categoryIcon(icon)+'</span><span class="specialty-card-copy"><strong>'+escapeHTML(title)+'</strong>'+(info?'<small>'+escapeHTML(info)+'</small>':"")+'</span><span class="hp-surgery-lookup-icon" aria-hidden="true">'+categoryIcon("search")+'</span></button>';
  const docs=hpDocumentPerms.segunda_via_documentos===true?Object.entries(hpCopyItems).map(([key,title])=>{
    const row=category.items.find(i=>i[0]===title);
    return blockedItem(title)?lockedCard(title,"specialty-card"):card(title,'data-copy-doc="'+key+'"',row?money(row[1]):"","fileText");
  }).join(""):"";
  const certs=codes=>hpDocumentPerms.segunda_via_certificados===true?codes.map(code=>{
    const title="2ª Via Certificado de "+hpCertificateCopyTitles[code];
    return blockedCourse(code)?lockedCard(title,"specialty-card"):card(title,'data-reprint-course="'+code+'"',"","graduationCap");
  }).join(""):"";
  return section("Documentos hospitalares",docs)+section("Urgências/Emergências Médicas",certs(["aeromedico","socorrista","gam"]))+section("Especializações Médicas",certs(["psicologia","obstetricia","pediatria","cirurgia","anestesiologia"]))||'<p role="status">Consultando permissões de acesso.</p>';
}
function openCertificateReprint(code){openSecondCopy("certificate",code);}
function openSecondCopy(kind,code){
  const cert=kind==="certificate",title=cert?"2ª Via Certificado de "+hpCertificateCopyTitles[code]:hpCopyItems[code];
  if((cert?!hpCertificateCopyTitles[code]:!hpCopyItems[code])||hpDocumentPerms[cert?"segunda_via_certificados":"segunda_via_documentos"]!==true||
      (cert?blockedCourse(code):blockedItem(title))||!hpAvailabilityLoaded)return;
  const overlay=documentControlModal(title,"Localize o documento original pelo ID da cidade.",`<form class="hp-copy-form"><div class="patient-fields">
    <div class="patient-field"><label for="hpCopyCity">ID do ${cert?"aluno":"paciente"}</label><input id="hpCopyCity" required inputmode="numeric" maxlength="30" pattern="[0-9]{1,30}" autocomplete="off"></div>
    <div class="patient-field hp-copy-search-field"><button type="button" class="patient-cancel-btn" data-copy-search>Buscar documento</button></div></div>
    <div data-copy-results></div><p role="status" aria-live="polite" data-copy-status></p>
    <div data-copy-download></div><div class="patient-form-actions" data-copy-actions></div></form>`);
  const f=overlay.querySelector("form"),input=f.querySelector("input"),search=f.querySelector("[data-copy-search]"),results=f.querySelector("[data-copy-results]"),status=f.querySelector("[data-copy-status]"),actions=f.querySelector("[data-copy-actions]"),download=f.querySelector("[data-copy-download]");
  let rows=[],selected=null,offset=0,more=false,busy=false,revision=0,phase="search";
  const active=()=>documentControlOverlay===overlay;
  const prefix=cert?"copy_certificate_":"copy_hospital_";
  const args=(op)=>({action:prefix+op,id_cidade:input.value.trim(),[cert?"curso":"tipo"]:code,...(op==="lookup"?(cert?{}:{offset}):{[cert?"formacao_id":"documento_id"]:selected.id})});
  const button=(label,primary,fn)=>{const b=document.createElement("button");b.type="button";b.className=primary?"patient-submit-btn":"patient-cancel-btn";b.textContent=label;b.addEventListener("click",fn);return b;};
  const clearPDF=()=>{download.replaceChildren();if(documentControlURL){URL.revokeObjectURL(documentControlURL);documentControlURL=null;}};
  const close=()=>closeDocumentControl();
  function stage(state){
    phase=state;actions.replaceChildren();download.hidden=state!=="pdf";
    if(state==="published"){actions.append(button("Finalizar",true,close));return;}
    if(state==="blocked"){actions.append(button("Fechar",true,close));return;}
    actions.append(button("Cancelar",false,close));
    if(state==="pdf")actions.append(button("Enviar ao Discord",true,send));
    else if(state==="ready")actions.append(button("Gerar 2ª Via",true,prepare));

  }
  function showState(row){
    selected=row;clearPDF();const st=row?.estado||"";
    if(!row){status.textContent="Nenhum documento original localizado.";stage("search");return;}
    if(st==="publicado"){
      status.textContent="Segunda via já publicada no Discord.";
      if(/^\d{17,20}$/.test(row.canal_id||"")&&/^\d{17,20}$/.test(row.mensagem_id||"")){
        const a=document.createElement("a");a.className="patient-cancel-btn hp-copy-link";a.href="https://discord.com/channels/1438686157268451420/"+row.canal_id+"/"+row.mensagem_id;a.target="_blank";a.rel="noopener noreferrer";a.textContent="Consultar publicação existente";results.append(a);
      }
      stage("published");return;
    }
    if(["incerto","enviando","outro_responsavel"].includes(st)){
      status.textContent=st==="outro_responsavel"?"PDF preparado por outro responsável. Consulte a Direção.":"Publicação aguardando confirmação. Não será reenviada automaticamente.";stage("blocked");return;
    }
    status.textContent=st==="preparado"?"PDF preservado. Recupere a segunda via para continuar.":"Documento original localizado.";
    if(!cert){const item=allItems().find(i=>i.name===title);if(item){const line=document.createElement("p");line.className="hp-copy-price";line.textContent="Valor: "+money(item.price);results.append(line);}}
    stage("ready");
  }
  function draw(){
    results.replaceChildren();
    rows.forEach((row,i)=>{
      const b=button("",false,()=>{if(!busy){drawSelection(i);}});b.className="finance-card hp-copy-original";b.dataset.index=String(i);
      const name=document.createElement("strong");name.textContent=row.nome||"Documento original";
      const info=document.createElement("small");info.textContent=[row.profissional,row.data].filter(Boolean).join(" · ");
      b.append(name,info);results.append(b);
    });
    if(more)results.append(button("Buscar mais documentos",false,()=>lookup(true)));
  }
  function drawSelection(i){draw();results.querySelector('[data-index="'+i+'"]')?.classList.add("hp-copy-chosen");showState(rows[i]);}
  async function lookup(append=false){
    if(busy||!input.reportValidity())return;
    clearPDF();if(!append){rows=[];offset=0;}else offset=rows.length;
    const ticket=++revision;busy=true;search.disabled=true;input.disabled=true;actions.replaceChildren();status.textContent="Buscando documento original…";
    try{
      const r=await (await documentControlRequest(args("lookup"))).json();if(!active()||ticket!==revision)return;
      if(cert){rows=r.encontrado?[{...r,id:r.formacao_id,nome:r.nome,profissional:r.instrutor_nome,data:r.data_conclusao||r.data_publicacao}]:[];more=false;}
      else{rows.push(...r.documents.map(d=>({...d,nome:d.nome_paciente,profissional:d.medico_nome,data:new Date(d.emitido_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"})})));more=r.more;}
      draw();if(rows.length===1)drawSelection(0);else if(rows.length){status.textContent="Selecione o documento original.";stage("search");}else showState(null);
    }catch(e){if(active()){status.textContent=e.message;stage("search");}}
    finally{busy=false;if(active()){search.disabled=false;input.disabled=false;}}
  }
  async function prepare(){
    if(busy||!selected)return;busy=true;search.disabled=true;input.disabled=true;actions.replaceChildren();status.textContent="Preparando PDF…";
    try{
      const r=await documentControlRequest(args("prepare"));if(!active())return;
      if(!r.headers.get("Content-Type")?.startsWith("application/pdf")){showState({...selected,...await r.json()});return;}
      const pdf=await r.blob();if(!active())return;clearPDF();documentControlURL=URL.createObjectURL(pdf);
      const a=document.createElement("a");a.className="hp-patient-download";a.href=documentControlURL;a.download=cert?"2a-via-certificado-"+code+".pdf":"2a-via-"+code+".pdf";a.textContent="Baixar PDF";download.append(a);
      status.textContent="Documento gerado.";stage("pdf");
    }catch(e){if(active()){status.textContent=e.message;stage("ready");}}
    finally{busy=false;if(active()){search.disabled=false;input.disabled=false;}}
  }
  async function send(){
    if(busy||!selected)return;busy=true;search.disabled=true;input.disabled=true;actions.replaceChildren();status.textContent="Enviando ao Discord…";
    try{
      const r=await (await documentControlRequest(args("send"))).json();if(!cert)void refreshCopyPendings();if(!active())return;
      if(r.ok||r.estado==="publicado"){status.textContent=r.agrupamento_pendente?"Segunda via publicada. Agrupamento aguardando conferência da Direção.":"Segunda via publicada com sucesso.";clearPDF();stage("published");}
      else if(r.retryable){status.textContent=r.message||"Envio recusado. Confira a configuração antes de tentar novamente.";stage("pdf");}
      else{status.textContent="Publicação não confirmada. Consulte a Direção.";clearPDF();stage("blocked");}
    }catch(e){if(active()){status.textContent="Publicação não confirmada. Consulte novamente pelo ID antes de tentar.";clearPDF();stage("blocked");}}
    finally{busy=false;if(active()){search.disabled=false;input.disabled=false;}if(!cert)void refreshCopyPendings();}
  }
  input.addEventListener("input",()=>{revision++;rows=[];selected=null;more=false;clearPDF();results.replaceChildren();status.textContent="";stage("search");});
  search.addEventListener("click",()=>lookup(false));f.addEventListener("submit",e=>{e.preventDefault();if(phase==="search")lookup(false);});
  stage("search");input.focus();
}
const clinicalProtocolNames={pre_cirurgica:"Avaliação Pré-Cirúrgica",psicologia:"Consulta psicológica geral",adoption:"Avaliação para adoção",weapons:"Avaliação para porte de armas",apprentice:"Avaliação para Jovem Aprendiz",obstetricia:"Consulta obstétrica",prenatal:"Consulta de Pré-Natal",pediatria:"Consulta pediátrica",puzzles:"Banco de puzzles"};
function surgeryAuthorizationButton(group){
  if(group.title!=="Cirurgia")return "";
  if(hpAvailability.has("servico:autorizacao_cirurgica")&&hpDocumentPerms.autorizacao_cirurgica===true)return lockedCard("Consultar autorização cirúrgica");
  return '<button type="button" class="service hp-surgery-lookup-card" data-surgery-authorization '+(hpDocumentPerms.autorizacao_cirurgica===true?"":"hidden")+'><span class="service-info"><span class="service-name">Consultar autorização cirúrgica</span></span><span class="hp-surgery-lookup-icon">'+categoryIcon("search")+'</span></button>';
}
function surgeryProcedureLabel(code){return ({mudanca_genero:"Mudança de Gênero",crescimento:"Crescimento",plastica_facial:"Plástica Facial"})[code]||"";}
function surgeryProcedureCode(name){return ["mudanca_genero","crescimento","plastica_facial"].find(code=>surgeryProcedureLabel(code)===name);}
function surgeryHistoryMarkup(rows){
  const history=Array.isArray(rows)?rows:[];
  return '<section class="finance-card hp-surgery-history"><strong>Histórico de cirurgias ('+history.length+')</strong>'+
    (history.length?history.map(r=>'<div class="hp-surgery-history-row"><span class="hp-surgery-check" aria-hidden="true">✓</span><div><strong>'+escapeHTML(surgeryProcedureLabel(r.procedimento))+'</strong><small>'+escapeHTML(new Date(r.realizado_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"}))+'</small><small>Médico responsável: '+escapeHTML(r.profissional_nome)+'</small></div></div>').join(""):'<p>Nenhuma cirurgia anterior registrada.</p>')+'</section>';
}
const surgeryStates={apto:["APTO","ok"],inapto:["INAPTO","blocked"],sem_laudo:["Sem laudo","waiting"],utilizado:["Laudo utilizado","waiting"]};
function surgeryStatusMarkup(state){
  const [label,style]=surgeryStates[state]||["Não confirmado","waiting"];
  return '<span class="hp-surgery-state hp-surgery-state-'+style+'">'+escapeHTML(label)+'</span>';
}
function surgeryRecordMarkup(d){
  const items=Array.isArray(d.autorizacoes)?d.autorizacoes:[];
  return '<section class="finance-card hp-surgery-summary">'+(d.nome_paciente?'<strong>'+escapeHTML(d.nome_paciente)+' | '+escapeHTML(d.id_paciente)+'</strong>':'')+
    '<strong>Autorizações cirúrgicas</strong>'+items.map(a=>'<div class="hp-surgery-status-row"><span>'+escapeHTML(surgeryProcedureLabel(a.procedimento))+'</span>'+surgeryStatusMarkup(a.situacao)+'</div>').join("")+
    '</section>'+surgeryHistoryMarkup(d.historico);
}
function openSurgeryAuthorization(procedure=null,onConfirm=null){
  if(hpDocumentPerms.autorizacao_cirurgica!==true)return;
  const overlay=documentControlModal("Autorização cirúrgica","Localize pelo ID do paciente.",'<form><div class="patient-fields"><div class="patient-field"><label>ID do paciente<input name="id" required inputmode="numeric" pattern="[0-9]{1,30}" maxlength="30" autocomplete="off"></label></div><div class="patient-field"><label>Procedimento<select name="procedimento" required><option value="">Selecionar</option><option value="mudanca_genero">Mudança de Gênero</option><option value="crescimento">Crescimento</option><option value="plastica_facial">Plástica Facial</option></select></label></div></div><div class="patient-form-actions"><button type="submit" class="patient-submit-btn">Buscar autorização</button></div><p role="status" aria-live="polite"></p><div data-surgery-history></div><div class="patient-form-actions"><button type="button" class="patient-submit-btn" data-surgery-confirm hidden>Registrar cirurgia realizada</button></div></form>');
  overlay.classList.add("hp-surgery-authorization");
  overlay.querySelector("#hpDocControlTitle").insertAdjacentHTML("afterbegin",categoryIcon("clipboard"));
  const form=overlay.querySelector("form"),status=form.querySelector("[role=status]"),submit=form.querySelector("[type=submit]"),finish=form.querySelector("[data-surgery-confirm]"),history=form.querySelector("[data-surgery-history]");
  if(procedure){form.elements.procedimento.value=procedure;form.elements.procedimento.disabled=true;}
  let revision=0,authorization=null;
  form.addEventListener("input",()=>{revision++;authorization=null;status.textContent="";status.classList.remove("hp-surgery-announcement");history.replaceChildren();finish.hidden=true;submit.disabled=false;});
  form.addEventListener("submit",async e=>{
    e.preventDefault();const n=++revision;submit.disabled=true;finish.hidden=true;authorization=null;status.classList.remove("hp-surgery-announcement");status.textContent="Consultando…";
    try{
      const d=await (await documentControlRequest({action:"surgery_authorization",id_paciente:form.elements.id.value,procedimento:form.elements.procedimento.value})).json();
      if(documentControlOverlay!==overlay||revision!==n)return;
      const messages={apto:"APTO — Laudo localizado para este procedimento.",inapto:"INAPTO — Procedimento bloqueado.",sem_laudo:"Nenhum laudo localizado para este procedimento.",utilizado:"Laudo já utilizado. Solicite nova avaliação antes de outra cirurgia."};
      const message=messages[d.situacao]||"Autorização não confirmada.";
      status.textContent=message;status.classList.add("hp-surgery-announcement");
      const state=surgeryStates[d.situacao]||["Não confirmado","waiting"];
      history.innerHTML='<div class="hp-surgery-result">'+(d.nome_paciente?'<strong class="hp-surgery-name">'+escapeHTML(d.nome_paciente)+' | '+escapeHTML(d.id_paciente)+'</strong>':'')+
        '<section class="finance-card hp-surgery-decision hp-surgery-decision-'+state[1]+'"><div class="hp-surgery-status-row"><strong class="hp-surgery-result-state"><span aria-hidden="true">'+(d.situacao==="apto"?"✓":d.situacao==="inapto"?"×":"!")+'</span>'+escapeHTML(state[0])+'</strong><span class="hp-surgery-state hp-surgery-state-'+state[1]+'">'+(d.situacao==="apto"?"Autorizado":d.situacao==="inapto"?"Bloqueado":"Pendente")+'</span></div><strong>'+escapeHTML(surgeryProcedureLabel(d.procedimento))+'</strong><small>'+escapeHTML(d.situacao==="apto"?"Laudo localizado para este procedimento.":message)+'</small></section>'+surgeryHistoryMarkup(d.historico)+'</div>';
      if(d.autorizado===true&&onConfirm){authorization=d;finish.hidden=false;}
    }catch(e){if(documentControlOverlay===overlay&&revision===n){status.classList.remove("hp-surgery-announcement");status.textContent=e.message;}}
    finally{if(documentControlOverlay===overlay&&revision===n)submit.disabled=false;}
  });
  finish.onclick=()=>{
    if(!authorization||!onConfirm||!confirm("Confirma que o procedimento foi realizado? O laudo será utilizado e a venda registrada."))return;
    finish.disabled=true;const d=authorization;closeDocumentControl();onConfirm({id_paciente:d.id_paciente,procedimento:d.procedimento,realizado:true});
  };
}
function openProtocolManagement(){
  if(hpDocumentPerms.gerenciar_provas!==true)return;
  const overlay=documentControlModal("Gerenciar Protocolos de Atendimento","Exclusivo da Direção. Alterações valem somente para atendimentos futuros.",'<div class="patient-field"><label>Protocolo<select data-protocol-select></select></label></div><div data-protocol-questions></div><p role="status"></p><div class="patient-form-actions"><button type="button" class="patient-cancel-btn" data-add-puzzle hidden>Adicionar puzzle</button><button type="button" class="patient-submit-btn" data-save-protocol disabled>Salvar nova versão</button></div>');
  const select=overlay.querySelector("select"),area=overlay.querySelector("[data-protocol-questions]"),status=overlay.querySelector("[role=status]"),save=overlay.querySelector("[data-save-protocol]"),add=overlay.querySelector("[data-add-puzzle]");
  for(const [code,title] of Object.entries(clinicalProtocolNames))if(code!=="pre_cirurgica"||hpDocumentPerms.protocolos_atendimento?.includes(code))select.add(new Option(title,code));
  let version=null,seq=0;
  const active=n=>documentControlOverlay===overlay&&seq===n;
  function addQuestion(q,puzzle){
    const div=document.createElement("div");div.className="patient-field hp-clinical-question";
    div.innerHTML='<label>Pergunta<textarea data-question rows="2" maxlength="500"></textarea></label>'+(puzzle?'<label>Resposta esperada<input data-expected maxlength="250"></label><button type="button" class="patient-cancel-btn" data-remove>Remover puzzle</button>':'');
    div.querySelector("[data-question]").value=q.pergunta||"";
    if(puzzle){div.querySelector("[data-expected]").value=q.esperada||"";div.querySelector("[data-remove]").onclick=()=>{if(area.children.length>15)div.remove();else status.textContent="Mantenha pelo menos 15 puzzles.";};}
    area.append(div);
  }
  async function load(){
    const n=++seq,code=select.value;version=null;save.disabled=true;add.hidden=true;area.replaceChildren();status.textContent="Consultando protocolo…";
    try{const d=await (await documentControlRequest({action:"protocol_manage_read",codigo:code})).json();if(!active(n))return;version=d.versao;d.questoes.forEach(q=>addQuestion(q,code==="puzzles"));if(code==="pre_cirurgica")area.firstElementChild.querySelector("[data-question]").readOnly=true;add.hidden=code!=="puzzles";save.disabled=false;status.textContent="Versão "+version;}catch(e){if(active(n))status.textContent=e.message;}
  }
  add.onclick=()=>{if(area.children.length<100)addQuestion({},true);};
  select.onchange=load;
  save.onclick=async()=>{
    const code=select.value,n=seq;
    const questions=[...area.children].map(div=>({pergunta:div.querySelector("[data-question]").value,...(code==="puzzles"?{esperada:div.querySelector("[data-expected]").value}:{})}));
    if(!confirm("Salvar nova versão para consultas futuras?"))return;
    save.disabled=true;select.disabled=true;
    try{await documentControlRequest({action:"protocol_manage_save",codigo:code,versao:version,questoes:questions});if(active(n))await load();}
    catch(e){if(active(n))status.textContent=e.message;}finally{if(documentControlOverlay===overlay){select.disabled=false;save.disabled=false;}}
  };
  load();
}
function openProntuario(){
  if(!hasProntuarioAccess())return;
  const canReadRecords=!!hpDocumentPerms.prontuarios_consulta?.length,canReadSurgery=hpDocumentPerms.historico_cirurgico===true;
  const types={pre_cirurgica:"Laudo Psicológico – Avaliação Pré-Cirúrgica",psicologia:"Consulta psicológica geral",obstetricia:"Consulta obstétrica",prenatal:"Consulta de Pré-Natal",pediatria:"Consulta pediátrica",adoption:"Laudo Psicológico – Adoção",weapons:"Laudo Psicológico – Porte de Armas",apprentice:"Laudo Psicológico – Jovem Aprendiz",birth:"Laudo de Nascimento"};
  const overlay=documentControlModal("Documentos/Prontuários do HPSUL","Consulta sigilosa conforme sua especialidade.",`<form><div class="patient-fields"><div class="patient-field"><label for="hpRecordID">ID do paciente</label><input id="hpRecordID" required maxlength="80" autocomplete="off"></div><button type="submit" class="patient-submit-btn">Buscar prontuário</button></div></form><p role="status" data-record-status>Informe o ID para consultar.</p><div data-record-surgery></div><div data-record-rows></div><div class="patient-form-actions" data-record-pages></div>`);
  const form=overlay.querySelector("form"),id=overlay.querySelector("#hpRecordID"),status=overlay.querySelector("[data-record-status]"),surgeryRows=overlay.querySelector("[data-record-surgery]"),rows=overlay.querySelector("[data-record-rows]"),pages=overlay.querySelector("[data-record-pages]");
  let revision=0,offset=0,city="";
  const current=seq=>documentControlOverlay===overlay&&revision===seq;
  id.addEventListener("input",()=>{revision++;city="";surgeryRows.replaceChildren();rows.replaceChildren();pages.replaceChildren();status.textContent="Informe o ID para consultar.";});
  async function load(next){
    const seq=++revision;rows.replaceChildren();pages.replaceChildren();surgeryRows.replaceChildren();status.textContent="Consultando prontuário…";
    if(canReadSurgery){
      if(!/^[0-9]{1,30}$/.test(city)||!/[1-9]/.test(city)){
        surgeryRows.textContent="Histórico cirúrgico: informe um ID numérico válido.";
      }else{
        try{
          const h=await (await documentControlRequest({action:"prontuario_cirurgias",id_paciente:city})).json();
          if(!current(seq))return;
          surgeryRows.innerHTML=surgeryRecordMarkup(h);
        }catch(e){if(!current(seq))return;surgeryRows.textContent="Histórico cirúrgico: "+e.message;}
      }
    }
    if(!current(seq))return;
    if(!canReadRecords){status.textContent="Histórico e autorizações conforme sua especialidade.";return;}
    try{
      const d=await (await documentControlRequest({action:"prontuario_list",id_paciente:city,offset:next})).json();
      if(!current(seq))return;offset=next;
      status.textContent=d.rows.length?"Registros disponíveis conforme sua permissão.":canReadSurgery?"Nenhum outro registro disponível para este ID.":"Nenhum registro disponível para este ID.";
      for(const row of d.rows){
        const card=document.createElement("article");card.className="finance-card rh-course-row";
        card.innerHTML=`<b>${escapeHTML(types[row.tipo_documento]||"Documento")}${row.complemento_de?" · Complemento":""}</b><p>${escapeHTML(row.nome_paciente)} · ${escapeHTML(row.profissional_nome)}</p><p>${escapeHTML(new Date(row.registrado_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"}))}</p><p><b>Laudo</b></p><p style="white-space:pre-wrap;overflow-wrap:anywhere">${escapeHTML(row.laudo ?? "")}</p><p><b>Observações</b></p>${row.observacoes?.trim()?`<p style="white-space:pre-wrap;overflow-wrap:anywhere">${escapeHTML(row.observacoes)}</p>`:`<p class="finance-muted">Nenhuma observação registrada.</p>`}${row.protocolo?`<details class="hp-clinical-archive"><summary>Atendimento Clínico</summary><p>Início: ${escapeHTML(new Date(row.iniciado_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"}))} · Término: ${escapeHTML(new Date(row.finalizado_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"}))}</p><p style="white-space:pre-wrap;overflow-wrap:anywhere">${escapeHTML(row.atendimento)}</p></details>`:""}${row.modalidade==="mudanca_estabelecimento"?"<p><b>Mudança de estabelecimento</b></p>":row.modalidade==="reavaliacao"?"<p><b>Reavaliação periódica</b></p>":""}${row.modalidade==="mudanca_estabelecimento"?`<p>Estabelecimento anterior: ${escapeHTML(row.estabelecimento_anterior||"Não informado no atendimento original")}</p>`:""}${row.estabelecimento?`<p>Estabelecimento: ${escapeHTML(row.estabelecimento)}</p>`:""}`;
        rows.append(card);
      }
      for(const [label,page,show] of [["Anterior",offset-20,offset>0],["Próxima",offset+20,d.mais]])if(show){const b=document.createElement("button");b.type="button";b.className="patient-cancel-btn";b.textContent=label;b.addEventListener("click",()=>load(page));pages.append(b);}
    }catch(e){if(current(seq))status.textContent=e.message;}
  }
  form.addEventListener("submit",e=>{e.preventDefault();if(!id.reportValidity())return;city=id.value.trim();load(0);});id.focus();
}
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&documentControlOverlay)closeDocumentControl();});
if(typeof HP_ACCESS_LEVEL!=="undefined"&&HP_ACCESS_LEVEL==="instructor"){
  document.querySelector(".summary-button").style.display="none";
  document.querySelector(".trash-btn").style.display="none";
  document.querySelector(".total-label").textContent="Formação e Certificação";
  totalElement.style.display="none";
  document.querySelector(".institutional-notice").style.display="none";
}

try {
  applyTheme(localStorage.getItem("hospitalSulTheme") || "dark");
} catch (error) {
  applyTheme("dark");
}

render();

// Session authorization is checked on the server, not by the calculator.
const HP_SESSION_CHECK_MS = 5 * 60 * 1000;
let hpSessionTimer = null;
let hpCheckingSession = false;
let hpNextSessionCheck = 0;

async function checkHpSession() {
  if (document.hidden || hpCheckingSession || Date.now() < hpNextSessionCheck) return;
  hpCheckingSession = true;
  hpNextSessionCheck = Date.now() + HP_SESSION_CHECK_MS;
  try {
    const response = await fetch("/api/auth/session", {cache:"no-store"});
    if (response.status === 401 || response.status === 403) {
      hpAssistantClear();
      if (typeof clearGeneratedPatientFiles === "function") clearGeneratedPatientFiles();
      window.location.replace("/?erro=acesso");
      return;
    }
    if (response.ok) {
      const data = await response.json();
      if (typeof HP_ACCESS_LEVEL !== "undefined" && (data.access !== HP_ACCESS_LEVEL || JSON.stringify(data.signature_roles || []) !== JSON.stringify(HP_SIGNATURE_ROLES))) {
        hpAssistantClear();
        if (typeof clearGeneratedPatientFiles === "function") clearGeneratedPatientFiles();
        window.location.replace("/painel");
        return;
      }
      if (hpSessionTimer) clearTimeout(hpSessionTimer);
      const remaining = Math.max(0, data.expires * 1000 - Date.now());
      hpSessionTimer = setTimeout(() => {hpAssistantClear();window.location.replace("/?erro=acesso");}, remaining);
    } else if (response.status === 503 || response.status === 429) {
      const seconds = Number(response.headers.get("Retry-After"));
      if (Number.isFinite(seconds) && seconds > 0) {
        hpNextSessionCheck = Math.max(hpNextSessionCheck, Date.now() + seconds * 1000);
      }
    }
  } catch (_) { /* Protected requests still check Discord membership. */ }
  finally { hpCheckingSession = false; }
}
// A heartbeat is an indication of a reachable open page, never a timeclock.
let hpPresenceBusy=false,hpPresenceNext=0;
function hpApplyClinicalPending(value){
  if(!Number.isInteger(value)||value<0)return;
  hpClinicalPending=value;
  document.querySelectorAll("[data-clinical-pending-count]").forEach(b=>{b.hidden=!value;b.textContent=String(value);});
}
async function hpPresenceHeartbeat(){
  if(hpPresenceBusy||Date.now()<hpPresenceNext)return;
  hpPresenceBusy=true;hpPresenceNext=Date.now()+60000;
  try{
    // Avoid simultaneous routine Discord renewal when the normal check is running.
    if(hpCheckingSession){hpPresenceNext=Date.now()+10000;return;}
    await checkHpSession();
    const version=++hpNoticeVersion;
    const response=await fetch("/api/rh/presence",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:"heartbeat",notifications:true,admissions:true})});
    if(response.ok){const d=await response.json();if(d.notifications)rhApplyNoticeSummary(d.notifications,version);if(d.admissions_pending!==undefined)rhApplyAdmissionCount(d.admissions_pending,version);if(d.progression_pending!==undefined)rhApplyProgressionCount(d.progression_pending,version);if(d.clinical_pending!==undefined)hpApplyClinicalPending(d.clinical_pending);}
    if(response.status===429||response.status===503){
      const seconds=Number(response.headers.get("Retry-After"));
      if(Number.isFinite(seconds)&&seconds>0)hpPresenceNext=Math.max(hpPresenceNext,Date.now()+seconds*1000);
    }
  }catch(_){/* Presence is optional and must not interrupt hospital work. */}
  finally{hpPresenceBusy=false;}
}
if (location.pathname === "/painel") {
  let started = true;
  try { started = sessionStorage.getItem("hpSessionStarted") === "1"; } catch (_) {}
  if (!started) location.replace("/");
  else {
    checkHpSession();
    setInterval(checkHpSession, HP_SESSION_CHECK_MS);
    setTimeout(hpPresenceHeartbeat, 1000);
    setTimeout(rhLoadPermissions, 2000);
    setInterval(hpPresenceHeartbeat, 10000);
    setInterval(hpStudentNoticeTick,2000);
    void refreshAvailability();
    setInterval(refreshAvailability,15000);
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) {void refreshAvailability();hpPresenceNext=0;void hpPresenceHeartbeat();rhShowNoticeToast();}
    });
  }
}

// Recursos Humanos: independent of quantities, reports and finances.
function rhAbsenceCard(){
  return `<button type="button" class="specialty-card rh-service-card" data-rh-open="absence"><span class="specialty-card-icon">${categoryIcon("calendar")}</span><span class="specialty-card-copy"><strong>Informar ausência</strong><small>Registrar ou consultar ausências</small></span><span class="specialty-card-arrow" aria-hidden="true">→</span></button>`;
}
function rhInstructorCard(specialization=false){return `<button type="button" class="specialty-card rh-service-card" data-rh-open="instructor" data-rh-group="${specialization?"especializacao":"formacao"}" data-rh-instructor-entry ${(specialization?hpDocumentPerms.especializacoes_gestao?.length:hpDocumentPerms.instrutor_cursos?.length||hpDocumentPerms.acompanhar_cursos)?"":"hidden"}><span class="specialty-card-icon">${categoryIcon("clipboard")}</span><span class="specialty-card-copy"><strong>${specialization?"Solicitações de cursos Especializações":"Solicitações de cursos Urgências/Emergências"}</strong><small data-rh-instructor-label>${specialization?"Apenas especialistas":hpDocumentPerms.acompanhar_cursos?"Instrutores e Direção":"Instrutores"}</small></span>${rhNoticeBadge(specialization?"staff_especializacao":"staff_formacao")}<span class="specialty-card-arrow" aria-hidden="true">→</span></button>`; }
function rhHabilitationCard(){
  return `<button type="button" class="specialty-card rh-service-card" data-rh-open="habilitation" data-rh-habilitation-entry hidden><span class="specialty-card-icon">${categoryIcon("graduationCap")}</span><span class="specialty-card-copy"><strong>Habilitações institucionais</strong><small>Reconhecimento inicial da Direção</small></span><span class="specialty-card-arrow" aria-hidden="true">→</span></button>`;
}
function proofManagementCard(){
  return `<button type="button" class="specialty-card rh-service-card" data-rh-open="proof-management" data-rh-exam-entry ${hpDocumentPerms.gerenciar_provas===true?"":"hidden"}><span class="specialty-card-icon">${categoryIcon("clipboard")}</span><span class="specialty-card-copy"><strong>Gerenciar provas teóricas</strong><small>Exclusivo da Direção</small></span><span class="specialty-card-arrow" aria-hidden="true">→</span></button>`;
}
function pendingClinicalCard(){
  return hpDocumentPerms.gerenciar_provas===true?`<button type="button" class="specialty-card" data-clinical-pending><span class="specialty-card-icon">${categoryIcon("stethoscope")}</span><span class="specialty-card-copy"><strong>Atendimentos clínicos pendentes</strong><small>Revisão pela Direção após 24h</small></span><span data-clinical-pending-count class="rh-notice-badge" ${hpClinicalPending?"":"hidden"}>${hpClinicalPending}</span><span class="specialty-card-arrow">→</span></button>`:"";
}
function administrativeCards(){
  return (hpDirectionAccess?'<button type="button" class="specialty-card" data-assistant-manage><span class="specialty-card-icon">'+categoryIcon("clipboard")+'</span><span class="specialty-card-copy"><strong>Base de conhecimento do Assistente</strong><small>Respostas oficiais do SIS-HPSUL</small></span><span class="specialty-card-arrow">→</span></button>':"")+monthlyAwardCard()+(typeof HP_COURSE_GROUPED_MIGRATION_AVAILABLE!=="undefined"&&HP_COURSE_GROUPED_MIGRATION_AVAILABLE?'<button type="button" class="specialty-card" data-course-grouped-admin><span class="specialty-card-icon">'+categoryIcon("graduationCap")+'</span><span class="specialty-card-copy"><strong>Publicações de cursos</strong></span><span class="specialty-card-arrow">→</span></button>':"")+(typeof HP_DISCORD_CONFIG_AVAILABLE!=="undefined"&&HP_DISCORD_CONFIG_AVAILABLE?'<button type="button" class="specialty-card" data-discord-config><span class="specialty-card-icon">'+categoryIcon("discord")+'</span><span class="specialty-card-copy"><strong>Configuração do Discord</strong></span><span class="specialty-card-arrow">→</span></button>':"")+(hpDirectionAccess&&typeof HP_GROUPED_MIGRATION_AVAILABLE!=="undefined"&&HP_GROUPED_MIGRATION_AVAILABLE?'<button type="button" class="specialty-card" data-grouped-migration><span class="specialty-card-icon">'+categoryIcon("clipboard")+'</span><span class="specialty-card-copy"><strong>Migração de documentos</strong><small>Conferência temporária da Direção</small></span><span class="specialty-card-arrow">→</span></button>':"")+(hpDirectionAccess?'<button type="button" class="specialty-card" data-availability-admin><span class="specialty-card-icon">'+categoryIcon("lock")+'</span><span class="specialty-card-copy"><strong>Disponibilidade dos serviços</strong></span><span class="specialty-card-arrow">→</span></button>':"")+ (typeof adminHomeCards==="function"?adminHomeCards():"")+proofManagementCard()+pendingClinicalCard()+(hpDocumentPerms.gerenciar_provas===true?'<button type="button" class="specialty-card" data-protocol-management><span class="specialty-card-icon">'+categoryIcon("clipboard")+'</span><span class="specialty-card-copy"><strong>Gerenciar Protocolos de Atendimento</strong><small>Exclusivo da Direção</small></span><span class="specialty-card-arrow">→</span></button>':"");
}
function rhHomeCards(){
  return rhAbsenceCard()+`<button type="button" class="specialty-card rh-service-card" data-rh-open="courses" data-rh-course-entry hidden><span class="specialty-card-icon">${categoryIcon("graduationCap")}</span><span class="specialty-card-copy"><strong>Solicitar cursos</strong><small data-rh-course-label>Aeromédico, Socorrista ou GAM</small></span>${rhNoticeBadge("student")}<span class="specialty-card-arrow" aria-hidden="true">→</span></button><button type="button" class="specialty-card rh-service-card" data-rh-open="record"><span class="specialty-card-icon">${categoryIcon("idCard")}</span><span class="specialty-card-copy"><strong>Minha ficha funcional</strong><small>Cadastro e histórico profissional</small></span><span class="specialty-card-arrow" aria-hidden="true">→</span></button><button type="button" class="specialty-card rh-service-card" data-rh-open="management" data-rh-management-entry hidden><span class="specialty-card-icon">${categoryIcon("users")}</span><span class="specialty-card-copy"><strong>Gestão de RH</strong><small>Quadro de funcionários</small></span><span class="specialty-card-arrow" aria-hidden="true">→</span></button><button type="button" class="specialty-card rh-service-card" data-rh-open="admissions" data-rh-management-entry hidden><span class="specialty-card-icon">${categoryIcon("calendar")}</span><span class="specialty-card-copy"><strong>Avaliação de funcionários</strong><small>Admissões com sete dias ou mais</small></span>${rhNoticeBadge("admission")}<span class="specialty-card-arrow" aria-hidden="true">→</span></button>${rhHabilitationCard()}<p class="finance-muted" data-rh-access-status role="status"></p>`;
}
async function rhLoadPermissions(){
  if(rhPermissionsRequest)return rhPermissionsRequest;
  document.querySelectorAll("[data-rh-course-entry],[data-rh-instructor-entry],[data-rh-management-entry],[data-rh-exam-entry],[data-rh-habilitation-entry]").forEach(e=>e.hidden=true);
  document.querySelectorAll("[data-rh-access-status]").forEach(e=>e.textContent="Verificando permissões…");
  rhPermissionsRequest=(async()=>{
    try{
      const r=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:"identity"})});
      const d=await r.json().catch(()=>({}));
      if(!r.ok)throw new Error(d.message||"Não foi possível verificar as permissões.");
      document.getElementById("centralUserName").textContent=d.nome||"Funcionário";
      document.getElementById("centralUserRole").textContent=[d.cargo,d.id_cidade].filter(Boolean).join(" · ");
      syncSpecializationCategory(d.permissoes);void refreshCopyPendings();
      document.querySelectorAll("[data-surgery-authorization]").forEach(e=>e.hidden=d.permissoes?.autorizacao_cirurgica!==true);
      document.querySelectorAll("[data-rh-course-entry]").forEach(e=>e.hidden=!d.permissoes?.solicitar_cursos);
      document.querySelectorAll("[data-rh-course-label]").forEach(e=>e.textContent=d.permissoes?.especializacoes_aluno?.length?"Formações e especializações":"Aeromédico, Socorrista ou GAM");
      document.querySelectorAll("[data-rh-instructor-entry]").forEach(e=>e.hidden=e.dataset.rhGroup==="especializacao"?!d.permissoes?.especializacoes_gestao?.length:!d.permissoes?.instrutor_cursos?.length&&!d.permissoes?.acompanhar_cursos);
      document.querySelectorAll("[data-rh-instructor-label]").forEach(e=>e.textContent=e.closest("[data-rh-group]")?.dataset.rhGroup==="especializacao"?"Apenas especialistas":d.permissoes?.acompanhar_cursos?"Instrutores e Direção":"Apenas instrutores");
      document.querySelectorAll("[data-rh-management-entry]").forEach(e=>e.hidden=!d.permissoes?.gestao_rh);
      document.querySelectorAll("[data-rh-exam-entry]").forEach(e=>e.hidden=d.permissoes?.gerenciar_provas!==true);
      document.querySelectorAll("[data-rh-habilitation-entry]").forEach(e=>e.hidden=d.permissoes?.reconhecer_habilitacoes!==true);
      document.querySelectorAll("[data-rh-access-status]").forEach(e=>e.textContent="");
    }catch(e){syncSpecializationCategory({});document.querySelectorAll("[data-surgery-authorization]").forEach(el=>el.hidden=true);closeDocumentControl();document.querySelectorAll("[data-rh-access-status]").forEach(el=>el.textContent=e.message);}
    finally{rhPermissionsRequest=null;}
  })();
  return rhPermissionsRequest;
}
(() => {
  const overlay=document.createElement("div");
  overlay.className="finance-overlay rh-overlay";overlay.hidden=true;
  overlay.innerHTML='<section class="finance-modal rh-modal" role="dialog" aria-modal="true" aria-labelledby="rh-title"><header class="finance-header"><div><h2 id="rh-title">📅 Informar ausência</h2><p class="rh-identity"></p></div><button type="button" class="summary-close" data-rh-action="close" aria-label="Fechar">×</button></header><div class="finance-body rh-body"></div><div class="finance-status rh-status" role="status"></div></section>';
  document.body.append(overlay);
  const body=overlay.querySelector(".rh-body"),message=overlay.querySelector(".rh-status"),identity=overlay.querySelector(".rh-identity");
  let busy=false,opener=null,offset=0,operation=null;
  const esc=escapeHTML,fmt=d=>d?String(d).split("-").reverse().join("/"):"—";
  async function request(data){
    const r=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
    const result=await r.json().catch(()=>({}));
    if(!r.ok)throw new Error(result.message||"Não foi possível acessar o RH. Tente novamente.");
    return result;
  }
  function setBusy(value){
    busy=value;
    overlay.querySelectorAll("button,input,textarea").forEach(el=>el.disabled=value);
  }
  function close(){
    if(busy)return;
    overlay.hidden=true;document.body.classList.remove("modal-open");body.replaceChildren();message.textContent="";identity.textContent="";opener?.focus();
  }
  function cards(rows){
    if(!rows.length)return '<p class="finance-muted">Nenhum registro de ausência encontrado.</p>';
    return rows.map(r=>`<article class="finance-card rh-absence-row"><div class="finance-row"><b>${esc(fmt(r.inicio))} — ${esc(fmt(r.retorno_previsto))}</b><span class="${r.situacao==="Cancelada"?"finance-red":r.situacao==="Encerrada"?"finance-green":"finance-gold"}">${esc(r.situacao)}</span></div><p>${esc(r.motivo)}</p>${r.retorno_antecipado?`<p class="finance-muted">Retorno antecipado: ${esc(fmt(r.retorno_antecipado))}</p>`:""}<small class="finance-muted">${r.discord_publicado?"Comunicado publicado no Discord":r.discord_entrega_incerta?"Entrega não confirmada · consulte o RH":r.discord_em_envio?"Publicação em andamento":"Publicação no Discord pendente"}</small><div class="finance-actions">${!r.discord_publicado&&!r.discord_entrega_incerta?`<button type="button" class="finance-button" data-rh-action="publish" data-id="${esc(r.id)}">Publicar no Discord</button>`:""}${r.pode_cancelar?`<button type="button" class="finance-button" data-rh-action="update" data-id="${esc(r.id)}" data-decision="cancelar">Cancelar ausência</button>`:""}${r.pode_retornar?`<button type="button" class="finance-button" data-rh-action="update" data-id="${esc(r.id)}" data-decision="retornar">Informar retorno</button>`:""}</div></article>`).join("");
  }
  async function load(page=0){
    const d=await request({action:"absence_list",offset:page});
    offset=page;
    identity.textContent=d.identity.nome+" | "+d.identity.id_cidade+" · "+d.identity.cargo;
    const opened=d.ausencia_aberta;
    const registration=opened?`<h3 class="rh-section-title">Ausência atual</h3>${cards([opened])}<p class="finance-muted" role="status">Você já possui uma ausência registrada. Para informar uma nova ausência, é necessário encerrar ou cancelar a atual.</p>`:`<form class="rh-absence-form"><div class="rh-date-grid"><label>Início<input name="inicio" type="date" min="${esc(d.hoje)}" required></label><label>Retorno previsto<input name="retorno" type="date" min="${esc(d.hoje)}" required></label></div><label>Motivo<textarea name="motivo" maxlength="500" required rows="3"></textarea></label><button type="submit" class="finance-button primary">Registrar ausência</button></form>`;
    const history=opened?d.rows.filter(r=>r.id!==opened.id):d.rows;
    body.innerHTML=`${registration}<h3 class="rh-section-title">Minhas ausências</h3>${history.length?cards(history):opened?'<p class="finance-muted">Nenhum outro registro de ausência nesta página.</p>':cards(history)}<div class="finance-actions">${page>0?'<button type="button" class="finance-button" data-rh-action="previous">Anterior</button>':""}${d.next_offset!==null?'<button type="button" class="finance-button" data-rh-action="next">Próxima</button>':""}</div>`;
  }
  async function run(task){
    if(busy)return;
    setBusy(true);message.textContent="Aguarde…";
    try{const result=await task();message.textContent=result||"";}catch(e){message.textContent=e.message;}finally{setBusy(false);}
  }
  document.addEventListener("click",e=>{
    const b=e.target.closest("[data-rh-open='absence']");
    if(!b||!overlay.hidden)return;
    opener=b;overlay.hidden=false;document.body.classList.add("modal-open");overlay.querySelector("[data-rh-action='close']").focus();
    run(()=>load());
  });
  overlay.addEventListener("click",e=>{
    if(e.target===overlay){close();return;}
    const b=e.target.closest("[data-rh-action]");if(!b)return;
    if(b.dataset.rhAction==="close"){close();return;}
    if(b.dataset.rhAction==="next"||b.dataset.rhAction==="previous"){
      run(()=>load(Math.max(0,offset+(b.dataset.rhAction==="next"?20:-20))));return;
    }
    if(b.dataset.rhAction==="publish"){
      run(async()=>{const d=await request({action:"absence_publish",id:b.dataset.id});await load(offset);return d.message;});
      return;
    }
    if(b.dataset.rhAction==="update"){
      const acao=b.dataset.decision;
      if(!confirm(acao==="cancelar"?"Cancelar esta ausência programada?":"Confirma o retorno antecipado?"))return;
      run(async()=>{const d=await request({action:"absence_update",id:b.dataset.id,acao});await load(offset);return d.message;});
    }
  });
  overlay.addEventListener("submit",e=>{
    if(!e.target.matches(".rh-absence-form"))return;
    e.preventDefault();if(busy)return;
    const fields=Object.fromEntries(new FormData(e.target));fields.motivo=fields.motivo.trim();
    if(!fields.motivo||fields.retorno<=fields.inicio){message.textContent="Informe o motivo e uma data de retorno posterior ao início.";return;}
    const fingerprint=JSON.stringify(fields);
    if(!operation||operation.fingerprint!==fingerprint)operation={fingerprint,key:crypto.randomUUID()};
    run(async()=>{
      const d=await request({action:"absence_register",...fields,chave:operation.key});
      operation=null;
      e.target.reset();
      try{await load(0);}catch(_){return d.message+" Atualize a lista para conferir o registro.";}
      return d.message;
    });
  });
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!overlay.hidden)close();});
})();

// Employee training requests (separate from existing certificate generation).
(() => {
  const overlay=document.createElement("div");overlay.className="finance-overlay rh-course-overlay";overlay.hidden=true;
  overlay.innerHTML='<section class="finance-modal rh-modal" role="dialog" aria-modal="true" aria-labelledby="rh-course-title"><header class="finance-header"><div><h2 id="rh-course-title">🎓 Solicitar cursos</h2><p class="rh-course-identity"></p></div><button type="button" class="summary-close" data-rhc-action="close" aria-label="Fechar">×</button></header><div class="finance-body rh-course-body-wrap"><details class="rh-notice-inbox"><summary><span data-rh-notice-label>Notificações de cursos</span> <span class="rh-notice-badge" data-rh-notice-count="student" hidden></span></summary><div class="rh-notice-list"></div></details><div class="rh-course-body"></div></div><div class="finance-status rh-course-status" role="status"></div></section>';
  document.body.append(overlay);
  const body=overlay.querySelector(".rh-course-body"),status=overlay.querySelector(".rh-course-status"),identity=overlay.querySelector(".rh-course-identity");
  const esc=escapeHTML;
  let busy=false,opener=null,offset=0,next=null,operation=null,mode="employee",courseFilter="",today="",targetId=null,courseGroup="formacao",pageTrail=[];
  let requestableCourses=new Set();
  const inbox=overlay.querySelector(".rh-notice-inbox"),noticeList=overlay.querySelector(".rh-notice-list");
  let noticePage=0,noticeBusy=false,noticeRevision=0,noticeKind="all",noticeCourse="";
  function noticeScope(){
    return mode==="employee"?{group:"todos",destination:"student",badge:"student",label:"Notificações de cursos"}:
      {group:courseGroup,destination:"staff",badge:"staff_"+courseGroup,label:courseGroup==="especializacao"?"Notificações de especializações":"Notificações de cursos"};
  }
  function updateInboxScope(){
    const scope=noticeScope();
    inbox.querySelector("[data-rh-notice-label]").textContent=scope.label;
    inbox.querySelector("[data-rh-notice-count]").dataset.rhNoticeCount=scope.badge;
    rhUpdateNoticeBadges();
  }
  function resetInboxScope(){
    noticeRevision++;noticePage=0;noticeKind="all";noticeCourse="";
    updateInboxScope();noticeList.textContent="Consultando notificações…";
  }
  function renderNotices(d){
    if(!d){noticeList.innerHTML='<p class="finance-muted">Notificações temporariamente indisponíveis.</p>';return;}
    const filters=`<div class="hp-notice-filters"><label>Tipo<select data-hp-notice-filter="kind"><option value="all">Todas</option><option value="action">Ação necessária</option><option value="info">Comunicados</option></select></label><label>Curso<select data-hp-notice-filter="course"><option value="">Todos os cursos</option>${Object.entries({aeromedico:"Aeromédico",socorrista:"Socorrista",gam:"GAM",psicologia:"Psicologia",obstetricia:"Obstetrícia",pediatria:"Pediatria",cirurgia:"Cirurgia",anestesiologia:"Anestesiologia"}).filter(([k])=>mode==="employee"||(specializationIcons[k]?"especializacao":"formacao")===courseGroup).map(([k,v])=>`<option value="${k}">${v}</option>`).join("")}</select></label></div>`;
    noticeList.innerHTML=filters+(d.notificacoes.map(n=>`<article class="finance-card rh-notice-row ${n.exige_acao?"hp-notice-action":"hp-notice-info"}"><div class="finance-row"><b>${n.exige_acao?"⚠":"✓"} ${esc(rhNoticeTitle(n))}</b><small class="finance-muted">${esc(fmt(n.registrado_em))}</small></div><p>${esc(n.curso)}</p><p>Aluno: ${esc(n.funcionario_nome)} | ${esc(n.funcionario_id_cidade)}</p>${n.tipo==="curso_reagendamento_aceito"&&n.instrutor_nome?`<small class="finance-muted">Instrutor · ${esc(n.instrutor_nome)}</small>`:rhNoticeAuthorRole(n)==="Aluno"?"":`<small class="finance-muted">${rhNoticeAuthorRole(n)} · ${esc(n.autor_nome)}</small>`}${n.horario_em?`<p>Horário: ${esc(fmt(n.horario_em))}</p>`:""}<div class="finance-actions"><button type="button" class="finance-button ${n.exige_acao?"primary":""}" data-rhn-action="${n.formacao_id?"formacao":"target"}" data-id="${esc(n.formacao_id?n.funcionario_id_cidade:n.solicitacao_id)}" data-destination="${esc(n.destino)}" data-group="${specializationIcons[n.curso_codigo]?"especializacao":"formacao"}">${n.formacao_id?"Ver ficha funcional":n.exige_acao?"Ver solicitação · ação necessária":"Ver solicitação"}</button>${!n.exige_acao?`<button class="finance-button" type="button" data-rhn-action="ack" data-id="${esc(n.id)}">Ciente</button>`:""}</div></article>`).join("")||
      '<p class="finance-muted">Nenhuma notificação nesta página.</p>');
    noticeList.innerHTML+=`<div class="finance-actions">${noticePage>0?'<button class="finance-button" type="button" data-rhn-action="previous">Anterior</button>':""}${d.mais?'<button class="finance-button" type="button" data-rhn-action="next">Próxima</button>':""}</div>`;
    noticeList.querySelector('[data-hp-notice-filter=kind]').value=noticeKind;noticeList.querySelector('[data-hp-notice-filter=course]').value=noticeCourse;
  }
  async function loadNotices(page=0){
    const revision=++noticeRevision;noticePage=page;
    const scope=noticeScope();
    try{
      const d=await rhNoticeRequest({action:"notifications_list",offset:page,kind:noticeKind,course:noticeCourse,group:scope.group,destination:scope.destination});
      if(revision===noticeRevision&&!overlay.hidden)renderNotices(d);
    }catch(e){
      if(revision===noticeRevision&&!overlay.hidden)renderNotices(null);
      throw e;
    }
  }
  document.addEventListener("hp-rh-notifications-updated",()=>{
    if(!overlay.hidden&&!noticeBusy&&noticePage===0&&noticeKind==="all"&&!noticeCourse)
      void loadNotices().catch(()=>{});
  });
  async function request(data){
    const r=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
    const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.message||"Não foi possível acessar os cursos.");if(!["course_instructor_list","course_list"].includes(data.action))void rhRefreshNotices();return d;
  }
  const fmt=v=>v?new Date(v).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo",dateStyle:"short",timeStyle:"short"}):"—";
  function close(){if(busy||noticeBusy)return;overlay.hidden=true;body.replaceChildren();noticeList.replaceChildren();noticeRevision++;inbox.open=false;targetId=null;status.textContent="";identity.textContent="";document.body.classList.remove("modal-open");opener?.focus();}
  function setBusy(value){busy=value;overlay.querySelectorAll("button,input,select,textarea").forEach(e=>e.disabled=value);}
  async function run(task){if(busy)return;setBusy(true);status.textContent="Aguarde…";try{status.textContent=await task()||"";}catch(e){status.textContent=e.message;}finally{setBusy(false);}}
  const actionButton=(r,text,act,kind="response")=>`<button type="button" class="finance-button ${kind==="publish"&&text.startsWith("Enviar certificado")?"primary":""}" data-rhc-action="${kind}" data-id="${esc(r.id)}" data-decision="${act}">${text}</button>`;
  const aptLabel=v=>v==="aprovado"?"APTO":v==="reprovado"?"INAPTO":"Pendente";
  function specializationActions(r){
    if(blockedCourse(r.curso_codigo))return "";
    if(!r.especializacao)return "";
    const a=r.avaliacao||{},id=esc(r.id);
    if(a.fluxo_versao!==2)return "";
    const button=(kind,label)=>`<button class="finance-button ${["certificate_publish","certificate_finish"].includes(kind)?"primary":""}" type="button" data-rhc-action="spec-${kind}" data-id="${id}" data-course="${esc(r.curso_codigo)}">${label}</button>`;
    const form=(kind,fields,label)=>`<form data-rhc-specialization="${kind}" data-id="${id}" data-course="${esc(r.curso_codigo)}">${fields}<button type="submit" class="finance-button primary">${label}</button></form>`;
    const report=(name,label)=>`<label>${label}<textarea name="${name}" maxlength="2000" rows="4" required></textarea></label>`;
    return `<div class="rh-course-decision"><h3 class="rh-section-title">Especialização médica</h3>
      ${a.pode_guia?`<div class="finance-actions">${button("guide-view","Consultar apostila")}${button("guide-download","Baixar apostila")}</div>`:""}
      <p>Prova teórica: ${a.teorica_concluida?(a.acertos_teoricos==null?"Concluída":esc(a.acertos_teoricos)+" de 10 · "+(a.acertos_teoricos>=6?"Aprovado":"Reprovado")):"Pendente"}</p>
      ${a.pode_teorica?button("theory","Iniciar prova teórica"):""}
      <p>Estágio supervisionado: ${a.laudo_enviado?"Laudo enviado":a.estagio_aceito?"Em acompanhamento":a.supervisor_designado?"Aguardando aceite do supervisor":a.estagio_solicitado?"Aguardando designação":"Não solicitado"}</p>
      ${a.supervisor_designado?`<p>Supervisor designado: <b>${esc(a.supervisor_nome||"Nome não confirmado")}</b></p>`:""}
      ${a.estagio_aceito?`<p>Consultas: <b>${esc(a.consultas_realizadas)}/5</b></p>`:""}
      ${a.pode_solicitar_estagio?button("stage_request","Solicitar estágio supervisionado"):""}
      ${a.pode_designar?button("supervisors","Selecionar supervisor"):""}
      ${a.pode_aceitar_estagio?button("stage_accept","Aceitar acompanhamento"):""}
      ${a.pode_registrar_consulta?button("stage_consult","Registrar consulta"):""}
      ${a.pode_enviar_laudo?form("stage_report",'<label>Resultado do acompanhamento<select name="resultado" required><option value="">Selecione</option><option value="aprovado">APTO</option><option value="reprovado">INAPTO</option></select></label>'+report("laudo","Laudo do supervisor"),"Enviar laudo definitivo"):""}
      ${a.pode_ver_laudos?button("laudos","Consultar laudos reservados"):""}
      ${a.pode_decidir?form("decide",`<label>Decisão da Direção<select name="decisao" required><option value="">Selecione</option>${a.resultado_calculado==="aprovado"?'<option value="aprovado">APTO</option>':""}<option value="reprovado">INAPTO</option></select></label>`+report("parecer","Parecer final da Direção"),"Registrar decisão definitiva"):""}
      <p>Decisão da Direção: ${aptLabel(a.decisao_direcao)}</p>
      ${specializationCertificateActions(r,button,form)}
      <div data-specialization-detail></div></div>`;
  }
  function specializationCertificateActions(r,button,form){
    if(r.situacao!=="aprovado")return "";
    const c=r.certificacao_especializacao||{};
    if(!c.modelo_pronto)return '<p class="finance-muted">Certificação em preparação · Emissão indisponível.</p>';
    if(c.sem_permissao)return '<p class="finance-muted">Emissão exclusiva da Direção responsável.</p>';
    if(c.finalizado)return `<h3 class="rh-section-title">Certificado da especialização</h3><p class="finance-green">✓ Curso finalizado</p>`;
    return `<h3 class="rh-section-title">Certificado da especialização</h3>
      ${c.pode_emitir?form("certificate_generate",`<p>Especialista Orientador: <b>${esc(c.supervisor_nome||"—")}</b></p><label>Fonte da assinatura do orientador<select name="fonte" required><option value="">Selecione</option>${c.fontes.map(f=>`<option value="${esc(f)}">${esc(signatureDisplayName(f))}</option>`).join("")}</select></label>`,"📄 Gerar certificado"):""}
      ${c.emitido&&!c.publicado?'<p class="finance-green">Certificado emitido</p>':""}
      <div class="rh-cert-step">${c.pode_baixar?button("certificate_download","Baixar Certificado"):""}${c.pode_publicar?button("certificate_publish","Enviar para Discord"):""}${c.pode_finalizar?button("certificate_finish","Finalizar Curso"):""}</div>
      ${c.publicado?'<p class="finance-green">Certificado publicado no Discord.</p>':c.entrega_incerta?'<p class="finance-gold">Entrega aguardando conferência do RH.</p>':!c.emitido&&!c.pode_baixar&&!c.pode_emitir?'<p class="finance-muted">Aguardando emissão pela Direção responsável.</p>':""}`;
  }
  async function fetchSpecializationCertificate(data,course){
    const r=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
    if(!r.ok)throw new Error((await r.json().catch(()=>({}))).message||"Não foi possível acessar o certificado.");
    const pdf=await r.blob();if(pdf.type!=="application/pdf")throw new Error("Certificado não confirmado.");
    const url=URL.createObjectURL(pdf),link=document.createElement("a");link.href=url;link.download="certificado-"+course+".pdf";
    document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  function reportMarkup(d){
    return `<div class="finance-card"><h3>Laudo do supervisor</h3><p><b>${esc(d.supervisor_nome||"—")}</b> · ${aptLabel(d.resultado_pratico)}</p><p class="rh-record-note" style="white-space:pre-wrap">${esc(d.laudo_supervisor||"")}</p><h3>Parecer final da Direção</h3><p>${aptLabel(d.decisao_direcao)} · ${esc(d.decidido_por_nome||"Aguardando decisão")}</p><p class="rh-record-note" style="white-space:pre-wrap">${esc(d.parecer_direcao||"")}</p></div>`;
  }
  const consultationKeys=new Map();
  function rowActions(r){
    if(r.regularizada||blockedCourse(r.curso_codigo))return "";
    if(mode==="employee")return `<div class="finance-actions">${r.pode_publicar?actionButton(r,"Publicar no Discord","","publish"):""}${r.pode_responder?(r.pode_aceitar===false?"":actionButton(r,"Aceitar horário","aceitar"))+actionButton(r,"Recusar horário","recusar_horario"):""}${r.pode_cancelar?actionButton(r,"Cancelar solicitação","cancelar"):""}</div>`;
    return `<div class="finance-actions">${r.pode_publicar?actionButton(r,r.certificado_emitido_em&&!r.discord_canal_separado?"Enviar certificado ao Discord":"Publicar no Discord","","publish"):""}${r.pode_confirmar?actionButton(r,"Confirmar agendamento","confirmar","analyze"):""}${r.pode_concluir?actionButton(r,"Aprovar aluno","aprovado","complete"):""}</div>
      ${r.pode_reagendar?`<details class="rh-course-decision"><summary>Propor novo horário</summary><form data-rhc-decision="reagendar" data-id="${esc(r.id)}"><div class="rh-date-grid"><label>Data<input type="date" name="data" min="${esc(today)}" required></label><label>Horário<input type="time" name="hora" required></label></div><label>Observação<textarea name="observacao" maxlength="500" rows="2"></textarea></label><button class="finance-button primary" type="submit">Enviar proposta</button></form></details>`:""}
      ${r.pode_recusar?`<details class="rh-course-decision"><summary>Recusar solicitação</summary><form data-rhc-decision="recusar" data-id="${esc(r.id)}"><label>Motivo<textarea name="observacao" maxlength="500" required rows="2"></textarea></label><button class="finance-button" type="submit">Confirmar recusa</button></form></details>`:""}
      ${r.pode_concluir?`<details class="rh-course-decision"><summary>Reprovar aluno</summary><form data-rhc-decision="reprovado" data-id="${esc(r.id)}"><label>Parecer<textarea name="observacao" maxlength="500" required rows="3"></textarea></label><button class="finance-button" type="submit">Confirmar reprovação</button></form></details>`:""}
      ${operationalCertificateActions(r)}`;
  }
  function operationalCertificateActions(r){
    if(r.especializacao||r.regularizada||r.situacao!=="aprovado")return "";
    if(r.certificacao_finalizada)return '<p class="finance-green">✓ Curso finalizado</p>';
    const action=(kind,label,primary=false)=>`<button class="finance-button ${primary?"primary":""}" type="button" data-rhc-action="${kind}" data-id="${esc(r.id)}" data-course="${esc(r.curso_codigo)}">${label}</button>`;
    if(r.pode_emitir)return `<div class="rh-course-decision"><p>Certificado pendente</p><form data-rhc-certificate data-id="${esc(r.id)}" data-course="${esc(r.curso_codigo)}"><label>Fonte da assinatura<select name="fonte" required>${r.fontes.map(f=>`<option value="${esc(f)}">${esc(signatureDisplayName(f))}</option>`).join("")}</select></label><button type="submit" class="finance-button primary">📄 Gerar Certificado</button></form></div>`;
    if(r.pode_publicar_certificado)return '<div class="rh-cert-step"><p class="finance-green">Certificado emitido</p>'+action("cert-publish","Enviar para Discord",true)+'</div>';
    if(r.pode_finalizar_certificacao)return '<div class="rh-cert-step">'+action("cert-download","Baixar Certificado")+action("cert-finish","Finalizar Curso",true)+'</div>';
    return "";
  }
  function courseSteps(r){
    const a=r.avaliacao||{},c=r.certificacao_especializacao||{};
    const stopped=["recusado","cancelado","reprovado"].includes(r.situacao);
    const approved=r.situacao==="aprovado",scheduled=Boolean(r.agendado_em)||approved;
    const issued=Boolean(r.certificado_emitido_em||r.certificado_situacao==="emitido"||c.emitido||c.pode_baixar||c.publicado);
    const published=Boolean(r.discord_certificado_publicado||c.publicado||(!r.discord_canal_separado&&issued&&r.discord_publicado));
    const steps=[];
    function add(title,done,ready,detail="",failed=false,progress=null,max=0){steps.push({title,state:failed?"failed":done?"done":stopped?"locked":ready?"current":"locked",detail,progress,max});}
    add("Solicitação",true,true,fmt(r.pretendido_em));
    add("Agendamento",scheduled,true,r.agendado_em?fmt(r.agendado_em):r.proposto_em?"Novo horário proposto":r.situacao_texto,["cancelado","recusado"].includes(r.situacao));
    if(r.especializacao&&a.fluxo_versao===2){
      add("Prova teórica",a.teorica_concluida,scheduled,a.acertos_teoricos==null?"":a.acertos_teoricos+" de 10",a.teorica_concluida&&a.acertos_teoricos!=null&&a.acertos_teoricos<6,a.acertos_teoricos,10);
      add("Solicitação de estágio",a.estagio_solicitado,a.teorica_concluida);
      add("Designação e aceite do supervisor",a.estagio_aceito,a.estagio_solicitado,a.supervisor_designado?(a.supervisor_nome||"Supervisor designado")+(a.estagio_aceito?" · Aceite confirmado":" · Aguardando aceite do supervisor"):"");
      add("Consultas supervisionadas",a.consultas_realizadas===5,a.estagio_aceito,a.estagio_aceito?String(a.consultas_realizadas)+"/5":"",false,a.estagio_aceito?a.consultas_realizadas:null,5);
      add("Laudo do supervisor",a.laudo_enviado,a.consultas_realizadas===5);
      add("Decisão da Direção",approved,a.laudo_enviado,approved?"APTO":"",r.situacao==="reprovado");
    }else add("Avaliação do aluno",approved,scheduled,approved?"Aprovado":"",r.situacao==="reprovado");
    add("Certificado",issued,approved);
    add("Publicação no Discord",published,issued);
    return steps;
  }
  function courseTimeline(r){
    const steps=courseSteps(r);
    return '<ol class="hp-course-timeline">'+steps.map(x=>`<li class="hp-step-${x.state}"><span class="hp-step-dot" aria-hidden="true">${{done:"✓",current:"•",locked:"–",failed:"×"}[x.state]}</span><div><b>${esc(x.title)}</b><small>${esc(({done:"Concluído",current:"Em andamento",locked:"Aguardando",failed:"Encerrado"})[x.state])}${x.detail?" · "+esc(x.detail):""}</small>${Number.isInteger(x.progress)&&x.max>0?`<progress max="${x.max}" value="${x.progress}" aria-label="${esc(x.title)}"></progress>`:""}</div></li>`).join("")+'</ol>';
  }
  function rowsMarkup(rows){
    return rows.length?rows.map(r=>`<article class="finance-card rh-course-row"><div class="finance-row"><b>${esc(r.curso)}</b><span class="${["recusado","reprovado","cancelado"].includes(r.situacao)?"finance-red":["agendado","aprovado"].includes(r.situacao)?"finance-green":"finance-gold"}">${esc(r.situacao_texto)}</span></div>${r.funcionario_nome?`<p><b>Aluno: ${esc(r.funcionario_nome)} | ${esc(r.funcionario_id_cidade)}</b> · ${esc(r.funcionario_cargo)}</p>`:""}<p>Data pretendida: ${esc(fmt(r.pretendido_em))}</p>${r.agendado_em?`<p>Agendado: ${esc(fmt(r.agendado_em))}</p>`:""}${r.proposto_em?`<p>Horário proposto: ${esc(fmt(r.proposto_em))}</p>`:""}${r.instrutor_nome?`<p>Instrutor: ${esc(r.instrutor_nome)}</p>`:""}${r.observacao?`<p>${esc(r.observacao)}</p>`:""}<small class="finance-muted">${r.regularizada?"Regularizada por certificado existente":r.discord_publicado?"Comunicado publicado no Discord":r.discord_entrega_incerta?"Entrega não confirmada · consulte o RH":"Publicação no Discord pendente"}</small>${r.regularizada&&r.certificado_situacao?`<p class="${r.certificado_situacao==="emitido"?"finance-green":"finance-gold"}">${r.certificado_situacao==="emitido"?(r.discord_certificado_publicado?"Certificado publicado no Discord":"Certificado emitido"):"Certificado pendente de emissão"}</p>`:""}${r.regularizada&&r.data_conclusao?`<p>Conclusão: ${esc(r.data_conclusao.split("-").reverse().join("/"))}</p>`:""}${r.discord_canal_separado&&r.certificado_emitido_em?'<p class="finance-muted">'+(r.discord_certificado_publicado?"Certificado publicado no Discord":r.discord_certificado_entrega_incerta?"Entrega do certificado não confirmada · consulte o RH":"Publicação do certificado pendente")+'</p>':""}${courseTimeline(r)}${specializationActions(r)}${rowActions(r)}</article>`).join(""):'<p class="finance-muted">Nenhuma solicitação encontrada.</p>';
  }
  function courseDots(r){
    const labels={done:"Concluído",current:"Em andamento",locked:"Aguardando",failed:"Encerrado"};
    return '<span class="hp-course-dots">'+courseSteps(r).map(x=>`<span class="hp-compact-dot hp-dot-${x.state}" title="${esc(x.title+" · "+labels[x.state])}" role="img" aria-label="${esc(x.title+" · "+labels[x.state])}"></span>`).join("")+'</span>';
  }
  function compactRows(rows){
    if(!rows.length)return '<p class="finance-muted">Nenhuma solicitação encontrada nesta página.</p>';
    const open=new Set([...body.querySelectorAll("details[data-compact-key][open]")].map(d=>d.dataset.compactKey));
    const people=new Map();
    for(const r of rows){const key=String(r.funcionario_id_cidade||"");if(!people.has(key))people.set(key,[]);people.get(key).push(r);}
    const titleRow=r=>`<span class="hp-course-compact-title"><small>${esc(r.curso)}</small>${courseDots(r)}</span>`;
    function card(r){
      const k="curso:"+r.id;
      return `<details class="hp-course-compact" data-compact-key="${esc(k)}" ${open.has(k)?"open":""}><summary><span class="hp-course-compact-label">${titleRow(r)}</span><span class="hp-course-chevron" aria-hidden="true">⌄</span></summary><div class="hp-course-compact-body">${rowsMarkup([r])}</div></details>`;
    }
    return [...people.entries()].map(([key,list])=>{
      if(mode==="employee")return list.map(card).join("");
      const k="aluno:"+key,first=list[0];
      const expanded=list.length===1?rowsMarkup(list):list.map(card).join("");
      return `<details class="hp-course-compact hp-course-person" data-compact-key="${esc(k)}" ${open.has(k)?"open":""}><summary><span class="hp-course-compact-label"><b>${esc(first.funcionario_nome)} | ${esc(key)}</b>${list.length>1?`<small>${list.length} solicitações</small>`:""}${list.map(titleRow).join("")}</span><span class="hp-course-chevron" aria-hidden="true">⌄</span></summary><div class="hp-course-compact-body">${expanded}</div></details>`;
    }).join("");
  }
  function courseCanRequest(c){
    return c.disponivel===true&&c.situacao==="disponivel"&&!blockedCourse(c.codigo);
  }
  function courseCatalogRow(c){
    if(blockedCourse(c.codigo))return lockedCard(c.nome,"finance-card");
    const done=c.situacao==="concluido",ongoing=c.situacao==="em_andamento",qualified=c.situacao==="habilitacao_institucional";
    const canRequest=courseCanRequest(c);
    const label=qualified?"Habilitação institucional":done?"Curso concluído":ongoing?"Solicitação em andamento":["registro_divergente","revisao_habilitacao"].includes(c.situacao)?"Revisão necessária":canRequest?"Disponível":"Em breve";
    const icon=categoryIcon(c.codigo==="aeromedico"?"helicopter":c.codigo==="socorrista"?"ambulance":c.codigo==="gam"?"motorcycle":specializationIcons[c.codigo]||"graduationCap");
    const code=esc(c.codigo);
    const content=`<span class="specialty-card-icon">${icon}</span><span class="hp-course-catalog-name"><b>${esc(c.nome)}</b><small class="${done||qualified?"finance-green":ongoing?"finance-gold":"finance-muted"}">${done||qualified?"✓ ":""}${esc(label)}</small>${done?`<small class="finance-muted">${c.certificado_emitido?"Certificado emitido":"Certificado pendente de emissão"}</small>`:""}</span>`;
    if(!canRequest)return `<article class="finance-card hp-course-catalog-card hp-course-catalog-static"><div class="hp-course-catalog-line">${content}</div></article>`;
    return `<article class="finance-card hp-course-catalog-card" data-rhc-catalog-card><button class="hp-course-catalog-button hp-course-catalog-line" type="button" data-rhc-action="request-open" data-course="${code}" aria-expanded="false" aria-controls="rh-request-${code}">${content}<span class="hp-course-chevron" aria-hidden="true">⌄</span></button><form class="rh-course-form hp-course-request-form" data-rhc-request-form data-course="${code}" id="rh-request-${code}" hidden><div class="rh-date-grid"><label>Data desejada<input type="date" name="data" min="${esc(today)}" required></label><label>Horário desejado<input type="time" name="hora" required></label></div><p class="finance-muted">Horário de Brasília</p><div class="hp-course-request-actions"><button type="button" class="finance-button" data-rhc-action="request-close">Cancelar</button><button type="submit" class="finance-button primary">Solicitar curso</button></div></form></article>`;
  }
  function closeCourseRequestForms(){
    body.querySelectorAll("[data-rhc-request-form]").forEach(form=>{form.hidden=true;form.closest("[data-rhc-catalog-card]")?.querySelector("[data-rhc-action='request-open']")?.setAttribute("aria-expanded","false");});
  }
  async function load(page=0){
    requestableCourses.clear();
    if(page===0)pageTrail=[];
    const query=mode==="instructor"?{action:"course_instructor_list",offset:page,curso:courseFilter,grupo:courseGroup}:{action:"course_list",offset:page};if(targetId)query.id=targetId;const d=await request(query);offset=page;next=d.next_offset;today=d.hoje;
    identity.textContent=d.identity.nome+" | "+d.identity.id_cidade+" · "+d.identity.cargo;
    if(targetId){
      body.innerHTML='<div class="finance-actions"><button type="button" class="finance-button" data-rhc-action="all">← Todas as solicitações</button></div><h3 class="rh-section-title">Solicitação selecionada</h3>'+rowsMarkup(d.rows);
      body.scrollIntoView({block:"start"});return;
    }
    if(mode==="instructor"&&d.preparacao){
      body.innerHTML='<h3 class="rh-section-title">Especializações Médicas</h3>'+d.cursos.map(c=>`<article class="finance-card rh-course-row"><div class="finance-row"><b>${esc(c.nome)}</b><span class="finance-muted">Em breve</span></div></article>`).join("")+preparedAssessmentMarkup(d.avaliacao);
      return;
    }
    if(mode==="instructor"){
      body.innerHTML=`<label class="rh-course-filter">Curso<select data-rhc-filter><option value="">Todos os cursos autorizados</option>${d.cursos.map(c=>`<option value="${esc(c.codigo)}" ${courseFilter===c.codigo?"selected":""}>${esc(c.nome)}</option>`).join("")}</select></label><h3 class="rh-section-title">Solicitações recebidas</h3>${compactRows(d.rows)}<div class="finance-actions">${page>0?'<button type="button" class="finance-button" data-rhc-action="previous">Anterior</button>':""}${next!==null?'<button type="button" class="finance-button" data-rhc-action="next">Próxima</button>':""}</div>`;return;
    }
    const available=d.cursos.filter(courseCanRequest);
    requestableCourses=new Set(available.map(c=>c.codigo));
    const coursesMarkup=d.cursos.filter(c=>c.grupo!=="especializacao").map(courseCatalogRow).join("");
    body.innerHTML=`<h3 class="rh-section-title">Urgências/Emergências Médicas</h3>${coursesMarkup}${d.identity.permissoes?.especializacoes_aluno?.length?`<h3 class="rh-section-title">Especializações Médicas</h3>${d.cursos.filter(c=>c.grupo==="especializacao").map(courseCatalogRow).join("")}`:""}${available.length?"":'<p class="finance-muted">Nenhum curso disponível para nova solicitação.</p>'}<h3 class="rh-section-title">Minhas solicitações</h3>${compactRows(d.rows)}<div class="finance-actions">${page>0?'<button type="button" class="finance-button" data-rhc-action="previous">Anterior</button>':""}${next!==null?'<button type="button" class="finance-button" data-rhc-action="next">Próxima</button>':""}</div>`;
  }
  function openCourse(destination,button=null,showNotices=false,target=null,group="formacao"){
    if(!overlay.hidden||busy)return;
    mode=destination==="aluno"?"employee":"instructor";courseFilter="";targetId=target;courseGroup=group;inbox.hidden=false;
    overlay.querySelector("#rh-course-title").textContent=mode==="instructor"?(courseGroup==="especializacao"?"Solicitações de cursos Especializações":"🎓 Solicitações de cursos Urgências/Emergências"):"🎓 Solicitar cursos";
    opener=button||document.activeElement;overlay.hidden=false;document.body.classList.add("modal-open");
    resetInboxScope();
    inbox.open=!target&&!inbox.hidden&&(showNotices||rhNoticeCount(noticeScope().badge)>0);
    overlay.querySelector("[data-rhc-action='close']").focus();run(()=>load());
    if(!inbox.hidden)void loadNotices().catch(()=>{});
  }
  document.addEventListener("click",e=>{
    const b=e.target.closest("[data-rh-open='courses'],[data-rh-open='instructor']");if(!b||b.hidden||!overlay.hidden)return;
    openCourse(b.dataset.rhOpen==="instructor"?"instrutor":"aluno",b,false,null,b.dataset.rhGroup||"formacao");
  });
  document.addEventListener("hp-rh-student-notice-target",e=>{if(e.detail?.id&&overlay.hidden)openCourse("aluno",null,false,e.detail.id,e.detail.group);});
  document.addEventListener("hp-rh-course-target",e=>{if(e.detail?.id&&overlay.hidden)openCourse("instrutor",null,false,e.detail.id);});
  document.addEventListener("hp-rh-notifications-open",e=>{
    if(!overlay.hidden){
      if(busy||noticeBusy)return;
      const requestedMode=e.detail.destination==="aluno"?"employee":"instructor",requestedGroup=e.detail.group==="especializacao"?"especializacao":"formacao";
      if(inbox.hidden||mode!==requestedMode||(mode==="instructor"&&courseGroup!==requestedGroup)){
        mode=requestedMode;courseGroup=requestedGroup;courseFilter="";targetId=null;inbox.hidden=false;
        overlay.querySelector("#rh-course-title").textContent=mode==="instructor"?(courseGroup==="especializacao"?"Solicitações de cursos Especializações":"🎓 Solicitações de cursos Urgências/Emergências"):"🎓 Solicitar cursos";
        resetInboxScope();body.replaceChildren();run(()=>load());void loadNotices().catch(()=>{});
      }
      inbox.open=true;inbox.scrollIntoView({block:"start"});return;
    }
    if(!document.body.classList.contains("modal-open"))openCourse(e.detail.destination,null,true,null,e.detail.group||"formacao");
  });
  noticeList.addEventListener("change",e=>{
    const filter=e.target.dataset.hpNoticeFilter;if(!filter)return;
    if(filter==="kind")noticeKind=e.target.value;else noticeCourse=e.target.value;
    void loadNotices(0).catch(err=>status.textContent=err.message);
  });
  noticeList.addEventListener("click",async e=>{
    const b=e.target.closest("[data-rhn-action]");if(!b||busy||noticeBusy)return;
    const a=b.dataset.rhnAction;
    if(a==="formacao"){const id=b.dataset.destination==="aluno"?null:b.dataset.id;close();document.dispatchEvent(new CustomEvent("hp-rh-record-open",{detail:{id}}));return;}
    if(a==="target"){
      mode=b.dataset.destination==="aluno"?"employee":"instructor";courseFilter="";targetId=b.dataset.id;courseGroup=b.dataset.group||"formacao";inbox.hidden=false;
      overlay.querySelector("#rh-course-title").textContent=mode==="instructor"?(courseGroup==="especializacao"?"Solicitações de cursos Especializações":"🎓 Solicitações de cursos Urgências/Emergências"):"🎓 Solicitar cursos";
      resetInboxScope();inbox.open=false;body.replaceChildren();run(()=>load());void loadNotices().catch(()=>{});return;
    }
    noticeBusy=true;b.disabled=true;
    try{
      if(a==="ack"){
        await rhNoticeRequest({action:"notifications_ack",id:b.dataset.id});
        await rhRefreshNotices();
        await loadNotices(0);
      }else if(a==="previous")await loadNotices(Math.max(0,noticePage-20));
      else if(a==="next")await loadNotices(noticePage+20);
    }catch(err){status.textContent=err.message;}
    finally{noticeBusy=false;b.disabled=false;}
  });
  overlay.addEventListener("click",e=>{
    if(e.target===overlay){close();return;}
    const b=e.target.closest("[data-rhc-action]");if(!b)return;
    if(b.dataset.rhcAction==="close")close();
    else if(b.dataset.rhcAction==="request-open"){
      if(busy||mode!=="employee"||targetId||!requestableCourses.has(b.dataset.course))return;
      if(blockedCourse(b.dataset.course)){closeCourseRequestForms();status.textContent="Curso temporariamente bloqueado pela Direção.";return;}
      const form=b.closest("[data-rhc-catalog-card]")?.querySelector("[data-rhc-request-form]");
      if(!form)return;
      const opening=form.hidden;closeCourseRequestForms();
      if(opening){form.hidden=false;b.setAttribute("aria-expanded","true");form.elements.data.focus();}
      status.textContent="";
    }
    else if(b.dataset.rhcAction==="request-close"){
      if(busy)return;
      const card=b.closest("[data-rhc-catalog-card]");closeCourseRequestForms();card?.querySelector("[data-rhc-action='request-open']")?.focus();
    }
    else if(b.dataset.rhcAction==="all"){targetId=null;run(()=>load());}
    else if(b.dataset.rhcAction==="previous")run(async()=>{const old=pageTrail.pop()??0;await load(old);});
    else if(b.dataset.rhcAction==="next"&&next!==null)run(async()=>{const old=offset;const destination=next;await load(destination);pageTrail.push(old);});
    else if(b.dataset.rhcAction==="cert-publish"){run(async()=>{const d=await request({action:"course_publish",id:b.dataset.id,destino:"certificado"});await load(offset);return d.message;});}
    else if(b.dataset.rhcAction==="cert-download"){run(async()=>{await fetchSpecializationCertificate({action:"course_certificate_download",id:b.dataset.id},b.dataset.course);return "Certificado baixado.";});}
    else if(b.dataset.rhcAction==="cert-finish"){run(async()=>{const d=await request({action:"course_certificate_finish",id:b.dataset.id});await load(offset);return d.message;});}
    else if(b.dataset.rhcAction==="publish"){run(async()=>{const d=await request({action:"course_publish",id:b.dataset.id,destino:b.dataset.decision==="certificado"?"certificado":"solicitacao"});await load(offset);return d.message;});}
    else if(b.dataset.rhcAction.startsWith("spec-")){
      const kind=b.dataset.rhcAction.slice(5),id=b.dataset.id;
      const detail=b.closest(".rh-course-decision").querySelector("[data-specialization-detail]");
      if(kind==="guide-view"||kind==="guide-download"){
        const popup=kind==="guide-view"?window.open("about:blank","_blank"):null;
        if(kind==="guide-view"&&!popup){status.textContent="Permita a abertura de uma nova aba.";return;}
        if(popup)popup.opener=null;
        run(async()=>{
          try{
            const res=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:"specialization_guide",id})});
            if(!res.ok)throw new Error((await res.json().catch(()=>({}))).message||"Apostila indisponível.");
            const pdf=await res.blob();if(pdf.type!=="application/pdf")throw new Error("Apostila inválida.");
            const url=URL.createObjectURL(pdf);
            if(popup)popup.location.href=url;
            else{const link=document.createElement("a");link.href=url;link.download="apostila-"+b.dataset.course+".pdf";document.body.append(link);link.click();link.remove();}
            setTimeout(()=>URL.revokeObjectURL(url),120000);
          }catch(e){popup?.close();throw e;}
        });return;
      }
      if(kind==="certificate_download"){
        run(async()=>{await fetchSpecializationCertificate({action:"specialization_certificate_download",id},b.dataset.course);return "Certificado baixado.";});return;
      }
      if(kind==="certificate_finish"){
        run(async()=>{const d=await request({action:"specialization_certificate_finish",id});await load(offset);return d.message;});return;
      }
      if(kind==="certificate_publish"){
        if(!confirm("Confirma o envio do certificado ao Discord?"))return;
        run(async()=>{const d=await request({action:"specialization_certificate_publish",id});await load(offset);return d.message;});return;
      }
      if(kind==="theory"){
        run(async()=>{
          const d=await request({action:"specialization_theory_open",id});
          if(d.situacao==="concluida"){await load(offset);return "Prova já concluída.";}
          detail.innerHTML=`<form data-rhc-specialization="theory_submit" data-id="${esc(id)}"><p>10 questões · Uma única tentativa · Mínimo de 6 acertos</p>${d.questoes.map(q=>`<fieldset><legend>${esc(q.numero)}. ${esc(q.enunciado)}</legend>${q.alternativas.map((v,i)=>`<label style="display:flex;align-items:center;gap:8px"><input type="radio" name="q${q.numero}" value="${i+1}" required> ${esc(v)}</label>`).join("")}</fieldset>`).join("")}<button class="finance-button primary" type="submit">Entregar prova definitiva</button></form>`;
        });return;
      }
      if(kind==="supervisors"){
        run(async()=>{
          const d=await request({action:"specialization_supervisors",id});
          detail.innerHTML=d.supervisores.length?`<form data-rhc-specialization="designate" data-id="${esc(id)}"><label>Especialista supervisor<select name="id_cidade" required><option value="">Selecione</option>${d.supervisores.map(v=>`<option value="${esc(v.id_cidade)}">${esc(v.nome)} | ${esc(v.id_cidade)}</option>`).join("")}</select></label><button class="finance-button primary" type="submit">Designar supervisor</button></form>`:"<p>Nenhum especialista elegível disponível.</p>";
        });return;
      }
      if(kind==="laudos"){run(async()=>{detail.innerHTML=reportMarkup(await request({action:"specialization_laudos",id}));});return;}
      if(!["stage_request","stage_accept","stage_consult"].includes(kind)||!confirm("Confirma esta ação?"))return;
      const data={action:"specialization_"+kind,id};
      if(kind==="stage_consult"){if(!consultationKeys.has(id))consultationKeys.set(id,crypto.randomUUID());data.chave=consultationKeys.get(id);}
      run(async()=>{const d=await request(data);await load(offset);if(kind==="stage_consult")consultationKeys.delete(id);return d.message;});
    }
    else if(["response","analyze","complete"].includes(b.dataset.rhcAction)){
      const kind=b.dataset.rhcAction,decision=b.dataset.decision,id=b.dataset.id;
      if(!confirm("Confirma esta ação?"))return;
      const payload=kind==="response"?{action:"course_response",id,acao:decision}:kind==="analyze"?{action:"course_analyze",id,acao:decision}:{action:"course_complete",id,resultado:decision};
      run(async()=>{const d=await request(payload);await load(offset);return d.message;});
    }
  });
  overlay.addEventListener("change",e=>{
    if(e.target.matches("[data-rhc-filter]")){courseFilter=e.target.value;targetId=null;run(()=>load());}
  });
  overlay.addEventListener("submit",e=>{
    if(e.target.matches("[data-rhc-specialization]")){
      e.preventDefault();if(busy)return;
      const form=e.target,fields=Object.fromEntries(new FormData(form)),kind=form.dataset.rhcSpecialization;
      let data={action:"specialization_"+kind,id:form.dataset.id,...fields};
      if(kind==="certificate_generate"){
        if(!confirm("Confirma a emissão definitiva do certificado com esta assinatura?"))return;
        const course=form.dataset.course;
        run(async()=>{await request(data);await load(offset);void rhRefreshNotices();return "Certificado emitido. Utilize Enviar para Discord.";});return;
      }
      if(kind==="theory_submit"){
        if(!confirm("Entregar a prova? Esta é a única tentativa desta solicitação."))return;
        data={action:"specialization_theory_submit",id:form.dataset.id,respostas:Array.from({length:10},(_,i)=>Number(fields["q"+(i+1)]))};
      }
      if(["decide","stage_report"].includes(kind)&&!confirm("O documento ficará arquivado e não poderá ser alterado. Confirma?"))return;
      run(async()=>{const d=await request(data);await load(offset);return kind==="theory_submit"?"Prova concluída: "+d.acertos+"/10. Você já pode solicitar o estágio.":d.message;});
      return;
    }
    if(e.target.matches("[data-rhc-certificate]")){
      e.preventDefault();if(busy)return;
      const form=e.target,f=Object.fromEntries(new FormData(form));
      run(async()=>{
        await request({action:"course_certificate",id:form.dataset.id,fonte:f.fonte});
        try{await load(offset);}catch(_){return "Certificado gerado. Atualize a lista para enviar ao Discord.";}
        return "Certificado gerado. Utilize Enviar para Discord.";
      });return;
    }
    if(e.target.matches("[data-rhc-decision]")){
      e.preventDefault();if(busy)return;
      const f=Object.fromEntries(new FormData(e.target)),decision=e.target.dataset.rhcDecision,id=e.target.dataset.id;
      if(!confirm("Confirma esta ação?"))return;
      const payload=decision==="reprovado"?{action:"course_complete",id,resultado:decision,observacao:f.observacao}:{action:"course_analyze",id,acao:decision,observacao:f.observacao,...(decision==="reagendar"?{novo_horario:f.data+"T"+f.hora}:{})};
      run(async()=>{const d=await request(payload);await load(offset);return d.message;});return;
    }
    if(!e.target.matches("[data-rhc-request-form]"))return;e.preventDefault();if(busy)return;
    const form=e.target,code=form.dataset.course;
    if(mode!=="employee"||targetId||form.hidden||!requestableCourses.has(code))return;
    if(blockedCourse(code)){closeCourseRequestForms();status.textContent="Curso temporariamente bloqueado pela Direção.";return;}
    const f=Object.fromEntries(new FormData(form)),values={curso:code,pretendido:f.data+"T"+f.hora};
    const fingerprint=JSON.stringify(values);
    if(!operation||operation.fingerprint!==fingerprint)operation={fingerprint,key:crypto.randomUUID()};
    run(async()=>{
      const d=await request({action:"course_request",...values,chave:operation.key});operation=null;
      // Even when refreshing the list fails, a confirmed request cannot be submitted again.
      requestableCourses.delete(code);
      const card=form.closest("[data-rhc-catalog-card]");
      if(card){
        const button=card.querySelector("[data-rhc-action='request-open']");
        if(button){
          const line=document.createElement("div");line.className="hp-course-catalog-line";
          const content=button.querySelector(".hp-course-catalog-name");
          content.querySelector("small").textContent="Solicitação em andamento";
          content.querySelector("small").className="finance-gold";
          line.append(button.querySelector(".specialty-card-icon"),content);button.replaceWith(line);
        }
        form.remove();
        card.classList.add("hp-course-catalog-static");
      }
      try{await load();}catch(_){return d.message+" Atualize a lista para conferir.";}return d.message;
    });
  });
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!overlay.hidden)close();});
})();

// Direction-only question authoring, separate from the student exam interface.
function rhExamCatalogMarkup(courses){
  return '<h3 class="rh-section-title">Especializações Médicas</h3>'+courses.map(c=>`<article class="finance-card rh-course-row"><div class="finance-row"><b>${escapeHTML(c.nome)}</b><span class="${c.prova_cadastrada?"finance-green":"finance-muted"}">${c.prova_cadastrada?"Prova cadastrada":"Não cadastrada"}</span></div><div class="finance-actions"><button type="button" class="finance-button" data-rhq-action="open" data-course="${escapeHTML(c.codigo)}">${c.prova_cadastrada?"Consultar ou editar":"Cadastrar prova"}</button></div></article>`).join("");
}
function rhExamEditorMarkup(exam){
  const esc=escapeHTML,questions=exam.questoes.length?exam.questoes:Array.from({length:10},()=>({enunciado:"",alternativas:["","","",""],correta:null}));
  return `<div class="finance-actions"><button type="button" class="finance-button" data-rhq-action="back">Voltar às especializações</button></div><h3 class="rh-section-title">${esc(exam.curso_nome)}</h3><p class="finance-muted">${exam.versao===null?"Prova ainda não cadastrada":"Versão "+esc(exam.versao)} · 10 questões · Mínimo de 6 acertos · Curso ${exam.curso_ativo?"ativo":"desativado"}</p><form class="rh-course-form" data-rhq-form>${questions.map((q,i)=>`<fieldset class="finance-card rh-course-form"><legend><b>Questão ${i+1}</b></legend><label>Enunciado<textarea name="q${i+1}" rows="2" maxlength="500" required>${esc(q.enunciado)}</textarea></label>${q.alternativas.map((a,j)=>`<label>Alternativa ${"ABCD"[j]}<textarea name="q${i+1}a${j+1}" rows="1" maxlength="250" required>${esc(a)}</textarea></label>`).join("")}<label>Alternativa correta<select name="q${i+1}correct" required><option value="">Selecione</option>${[1,2,3,4].map(n=>`<option value="${n}"${q.correta===n?" selected":""}>${"ABCD"[n-1]}</option>`).join("")}</select></label></fieldset>`).join("")}<p class="finance-muted">O salvamento cria uma nova versão para futuras solicitações. Não altera provas anteriores nem ativa o curso.</p><button type="submit" class="finance-button primary">Salvar prova</button></form>`;
}
function rhExamFormQuestions(fields){
  return Array.from({length:10},(_,i)=>({enunciado:String(fields.get("q"+(i+1))||"").trim(),alternativas:[1,2,3,4].map(j=>String(fields.get("q"+(i+1)+"a"+j)||"").trim()),correta:Number(fields.get("q"+(i+1)+"correct"))}));
}
(() => {
  const overlay=document.createElement("div");overlay.className="finance-overlay rh-question-overlay";overlay.hidden=true;
  overlay.innerHTML='<section class="finance-modal rh-modal" role="dialog" aria-modal="true" aria-labelledby="rh-question-title"><header class="finance-header"><div><h2 id="rh-question-title">Gerenciar provas teóricas</h2><p>Acesso exclusivo à Direção</p></div><button type="button" class="summary-close" data-rhq-action="close" aria-label="Fechar">×</button></header><div class="finance-body rh-question-body"></div><div class="finance-status rh-question-status" role="status"></div></section>';
  document.body.append(overlay);
  const body=overlay.querySelector(".rh-question-body"),status=overlay.querySelector(".rh-question-status");
  let busy=false,dirty=false,exam=null,opener=null;
  function discardAllowed(){return !dirty||confirm("Descartar as alterações ainda não salvas?");}
  function clearEditor(){exam=null;dirty=false;body.replaceChildren();}
  function close(){if(busy||!discardAllowed())return;clearEditor();overlay.hidden=true;status.textContent="";document.body.classList.remove("modal-open");opener?.focus();opener=null;}
  async function request(data){
    const res=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
    const d=await res.json().catch(()=>({}));
    if(!res.ok){
      if(res.status===401||res.status===403)clearEditor();
      throw new Error(d.message||"Não foi possível acessar o gerenciamento de provas.");
    }
    return d;
  }
  function setBusy(value){busy=value;overlay.querySelectorAll("button,textarea,select").forEach(el=>el.disabled=value);}
  async function run(task){
    if(busy)return;setBusy(true);status.textContent="Aguarde…";
    try{status.textContent=await task()||"";}catch(e){status.textContent=e.message;}finally{setBusy(false);}
  }
  async function list(){
    const d=await request({action:"specialization_exam_catalog"});
    clearEditor();body.innerHTML=rhExamCatalogMarkup(d.cursos);body.scrollTop=0;
  }
  function showEditor(d){exam=d;dirty=false;body.innerHTML=rhExamEditorMarkup(exam);body.scrollTop=0;}
  document.addEventListener("click",e=>{
    const b=e.target.closest("[data-rh-open='proof-management']");
    if(!b||b.hidden||!overlay.hidden)return;
    opener=b;overlay.hidden=false;document.body.classList.add("modal-open");overlay.querySelector("[data-rhq-action='close']").focus();run(list);
  });
  overlay.addEventListener("click",e=>{
    if(e.target===overlay){close();return;}
    const b=e.target.closest("[data-rhq-action]");if(!b||busy)return;
    const a=b.dataset.rhqAction;
    if(a==="close")close();
    else if(a==="back"&&discardAllowed())run(list);
    else if(a==="open")run(async()=>showEditor(await request({action:"specialization_exam_get",curso:b.dataset.course})));
  });
  overlay.addEventListener("input",e=>{if(e.target.closest("[data-rhq-form]"))dirty=true;});
  overlay.addEventListener("change",e=>{if(e.target.closest("[data-rhq-form]"))dirty=true;});
  overlay.addEventListener("submit",e=>{
    if(!e.target.matches("[data-rhq-form]"))return;e.preventDefault();
    if(busy||!exam)return;
    const questions=rhExamFormQuestions(new FormData(e.target));
    if(!confirm("Salvar esta versão da prova para as futuras solicitações? O curso não será ativado."))return;
    run(async()=>{
      const d=await request({action:"specialization_exam_save",curso:exam.curso_codigo,base_id:exam.prova_id,questoes:questions});
      showEditor(d);return "Prova salva. Versão "+d.versao+".";
    });
  });
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!overlay.hidden){e.preventDefault();close();}});
})();

// Initial institutional recognitions, distinct from course completion.
(() => {
  const overlay=document.createElement("div");overlay.className="finance-overlay rh-habilitation-overlay";overlay.hidden=true;
  overlay.innerHTML='<section class="finance-modal rh-modal" role="dialog" aria-modal="true" aria-labelledby="rh-habilitation-title"><header class="finance-header"><div><h2 id="rh-habilitation-title">Habilitações institucionais</h2></div><button type="button" class="summary-close" data-rhh-close aria-label="Fechar">×</button></header><div class="finance-body rh-habilitation-body"></div><div class="finance-status rh-habilitation-status" role="status"></div></section>';
  document.body.append(overlay);
  const body=overlay.querySelector(".rh-habilitation-body"),status=overlay.querySelector(".rh-habilitation-status"),esc=escapeHTML;
  let busy=false,opener=null;
  function close(){if(busy)return;overlay.hidden=true;body.replaceChildren();status.textContent="";document.body.classList.remove("modal-open");opener?.focus();opener=null;}
  function certificateButtons(c,own=false){
    const code=c.codigo||c.curso_codigo;
    const button=(action,label)=>`<button type="button" class="finance-button" data-rhh-certificate="${action}" data-course="${esc(code)}">${label}</button>`;
    if(!c.certificado_emitido)return own?'<p class="finance-muted">Aguardando emissão pela Direção responsável.</p>':`<div class="finance-actions">${button("generate","📄 Gerar certificado")}</div>`;
    return `<div class="finance-actions">${button("download","Baixar certificado")}${!own&&!c.publicado&&!c.entrega_incerta?button("publish",c.em_envio?"Verificar envio":"Enviar ao Discord"):""}</div>${c.publicado?'<p class="finance-green">Certificado publicado no Discord.</p>':c.entrega_incerta?'<p class="finance-gold">Entrega aguardando conferência.</p>':""}`;
  }
  function render(d){
    body.innerHTML=`<h3 class="rh-section-title">${esc(d.destinatario)}</h3><p class="finance-muted">Reconhecimento institucional inicial. Não representa conclusão de curso, prova ou estágio.</p>${d.cursos.map(c=>`<article class="finance-card rh-course-row"><div class="finance-row"><b>${esc(c.nome)}</b><span class="${c.reconhecida?"finance-green":"finance-gold"}">${c.reconhecida?"Reconhecida":"Pendente"}</span></div>${c.reconhecida?certificateButtons(c):`<form class="rh-course-form" data-rhh-form data-course="${esc(c.codigo)}"><label>Parecer institucional<textarea name="parecer" rows="3" maxlength="2000" required></textarea></label><button type="submit" class="finance-button primary">Autorizar habilitação</button></form>`}</article>`).join("")}<h3 class="rh-section-title">Minhas habilitações</h3>${d.minhas_habilitacoes.length?d.minhas_habilitacoes.map(c=>`<article class="finance-card rh-course-row"><b>${esc(c.curso)}</b><p>Autorizada por: ${esc(c.autorizado_por)}</p>${certificateButtons(c,true)}</article>`).join(""):'<p class="finance-muted">Nenhuma habilitação reconhecida.</p>'}`;
  }
  async function post(data){return fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});}
  async function reload(){const r=await post({action:"specialization_habilitation_list"});const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.message||"Não foi possível atualizar as habilitações.");render(d);}
  async function request(data){
    if(busy)return;busy=true;overlay.querySelectorAll("button,textarea").forEach(el=>el.disabled=true);status.textContent="Aguarde…";
    try{
      const res=await post(data);
      if(res.ok&&(data.action.endsWith("_generate")||data.action.endsWith("_download"))){
        const pdf=await res.blob();if(pdf.type!=="application/pdf"||!pdf.size||pdf.size>4000000)throw new Error("Certificado não confirmado.");
        const url=URL.createObjectURL(pdf),link=document.createElement("a");link.href=url;link.download="habilitacao-institucional-"+data.curso+".pdf";
        document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
        await reload();status.textContent="Certificado disponibilizado para download.";return;
      }
      const d=await res.json().catch(()=>({}));
      if(!res.ok){if(res.status===401||res.status===403)body.replaceChildren();throw new Error(d.message||"Habilitação não confirmada.");}
      if(data.action.endsWith("_publish")){await reload();status.textContent=d.message||"Publicação não confirmada.";return;}
      render(d);status.textContent=data.action.endsWith("recognize")?"Habilitação reconhecida e registrada na ficha funcional.":"";
    }catch(e){status.textContent=e.message;}finally{busy=false;overlay.querySelectorAll("button,textarea").forEach(el=>el.disabled=false);}
  }
  document.addEventListener("click",e=>{const b=e.target.closest("[data-rh-open='habilitation']");if(!b||b.hidden||!overlay.hidden)return;opener=b;overlay.hidden=false;document.body.classList.add("modal-open");overlay.querySelector("[data-rhh-close]").focus();request({action:"specialization_habilitation_list"});});
  overlay.addEventListener("click",e=>{if(e.target===overlay||e.target.closest("[data-rhh-close]")){close();return;}const b=e.target.closest("[data-rhh-certificate]");if(!b||busy)return;const action=b.dataset.rhhCertificate;if(!["generate","download","publish"].includes(action))return;if(action!=="download"&&!confirm(action==="generate"?"Emitir o certificado de habilitação institucional?":"Verificar ou publicar o certificado no canal de especialistas?"))return;request({action:"specialization_habilitation_"+action,curso:b.dataset.course});});
  overlay.addEventListener("submit",e=>{const f=e.target;if(!f.matches("[data-rhh-form]"))return;e.preventDefault();if(busy)return;const parecer=String(new FormData(f).get("parecer")||"").trim();if(!parecer){status.textContent="Informe o parecer institucional.";return;}if(!confirm("Autorizar definitivamente esta habilitação institucional? Ela não representa conclusão de curso."))return;request({action:"specialization_habilitation_recognize",curso:f.dataset.course,parecer});});
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!overlay.hidden){e.preventDefault();close();}});
})();

// Admission evaluations: persistent per-manager notices; no popup/toast.
(() => {
  const overlay=document.createElement("div");overlay.className="finance-overlay rh-admission-overlay";overlay.hidden=true;
  overlay.innerHTML='<section class="finance-modal rh-modal" role="dialog" aria-modal="true" aria-labelledby="rh-admission-title"><header class="finance-header"><div><h2 id="rh-admission-title">📅 Avaliação de funcionários</h2></div><button type="button" class="summary-close" data-rha-action="close" aria-label="Fechar">×</button></header><div class="finance-body rh-admission-body"></div><div class="finance-status rh-admission-status" role="status"></div></section>';
  document.body.append(overlay);
  const body=overlay.querySelector(".rh-admission-body"),status=overlay.querySelector(".rh-admission-status"),esc=escapeHTML;
  let busy=false,opener=null,offset=0,tab="admissions";
  async function request(data){
    const version=++hpNoticeVersion;
    const response=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
    const d=await response.json().catch(()=>({}));if(!response.ok)throw new Error(d.message||"Não foi possível consultar as avaliações.");
    if(data.action.startsWith("progression_"))rhApplyProgressionCount(d.pendentes,version);else rhApplyAdmissionCount(d.pendentes,version);return d;
  }
  async function load(page=0){
    const d=await request({action:tab+"_list",offset:page});offset=page;
    const tabs=`<div class="finance-actions"><button type="button" class="finance-button ${tab==="admissions"?"primary":""}" data-rha-action="tab-admissions">Admissões (${hpAdmissionPending})</button><button type="button" class="finance-button ${tab==="progression"?"primary":""}" data-rha-action="tab-progression">Progressão (${hpProgressionPending})</button></div>`;
    if(tab==="progression"){
      const labels={dias:"Dias no nível",repasse:"Repasse confirmado",formacoes:"Formações",especializacoes:"Especializações",consultas:"Consultas",consultas_supervisionadas:"Consultas supervisionadas",atendimentos_especializados:"Atendimentos especializados",profissionais_formados:"Profissionais formados"};
      const minima={dias:7,repasse:50000,formacoes:1,especializacoes:1,consultas_supervisionadas:3,atendimentos_especializados:30,profissionais_formados:2};
      body.innerHTML=tabs+`<p class="finance-muted">Metas verificadas pelo sistema. Os critérios manuais devem ser conferidos antes da promoção.</p>${d.funcionarios.length?d.funcionarios.map((f,i)=>`<details name="hp-progression" class="finance-card hp-progression-card" ${i===0?"open":""}><summary><b>${esc(f.nome)} | ${esc(f.id_cidade)}</b><p>${esc(f.cargo)} → ${esc(f.destino)}</p></summary><small class="finance-muted">Desde ${esc(f.inicio_periodo.split("-").reverse().join("/"))}</small>${Object.entries(f.metricas).map(([k,v])=>`<div class="finance-row"><span>${esc(labels[k]||k.replaceAll("_"," "))}</span><b class="${v===null?"finance-muted":"finance-green"}">${esc(v===null?"Conferência manual":k==="repasse"?Number(v).toLocaleString("pt-BR",{style:"currency",currency:"BRL"}):v)}${v!==null&&minima[k]!==undefined?` <small class="finance-muted">/ ${esc(k==="repasse"?money(minima[k]):minima[k])}</small>`:""}</b></div>`).join("")}<p><b>Conferência manual</b></p><ul class="hp-progression-checks">${f.criterios_manuais.map(v=>`<li>${esc(v)}</li>`).join("")}</ul><div class="finance-actions"><button class="finance-button primary" type="button" data-rha-action="ack" data-employee="${esc(f.funcionario_discord_id)}" data-week="${esc(f.semana)}">Ciente</button></div></details>`).join(""):'<p class="finance-muted">Nenhuma avaliação de progressão pendente.</p>'}<div class="finance-actions">${page>0?'<button type="button" class="finance-button" data-rha-action="previous">Anterior</button>':""}${d.mais?'<button type="button" class="finance-button" data-rha-action="next">Próxima</button>':""}</div>`;return;
    }
    body.innerHTML=tabs+`<div class="finance-card"><span class="finance-muted">Avaliações pendentes</span><strong class="finance-gold"> ${esc(d.pendentes)}</strong></div>${d.funcionarios.length?d.funcionarios.map(f=>`<article class="finance-card"><div class="finance-row"><b>${esc(f.nome)} | ${esc(f.id_cidade)}</b><span class="finance-gold">${esc(f.dias_servico)} dias</span></div><p>${esc(f.cargo)}</p><small class="finance-muted">Admissão: ${esc(f.data_admissao.split("-").reverse().join("/"))}</small><div class="finance-actions"><button type="button" class="finance-button primary" data-rha-action="ack" data-employee="${esc(f.funcionario_discord_id)}" data-admitted="${esc(f.data_admissao)}">Ciente</button></div></article>`).join(""):'<p class="finance-muted">Nenhuma avaliação pendente.</p>'}<div class="finance-actions">${page>0?'<button type="button" class="finance-button" data-rha-action="previous">Anterior</button>':""}${d.mais?'<button type="button" class="finance-button" data-rha-action="next">Próxima</button>':""}</div>`;
  }
  async function run(task){
    if(busy)return;busy=true;status.textContent="Aguarde…";overlay.querySelectorAll("button").forEach(b=>b.disabled=true);
    try{await task();status.textContent="";}catch(e){status.textContent=e.message;}finally{busy=false;overlay.querySelectorAll("button").forEach(b=>b.disabled=false);}
  }
  function close(){if(busy)return;overlay.hidden=true;body.replaceChildren();status.textContent="";document.body.classList.remove("modal-open");opener?.focus();}
  document.addEventListener("click",e=>{const b=e.target.closest("[data-rh-open='admissions']");if(!b||!overlay.hidden)return;opener=b;tab=hpProgressionPending&&!hpAdmissionPending?"progression":"admissions";overlay.hidden=false;document.body.classList.add("modal-open");overlay.querySelector("[data-rha-action='close']").focus();run(()=>load());});
  overlay.addEventListener("click",e=>{
    if(e.target===overlay){close();return;}const b=e.target.closest("[data-rha-action]");if(!b)return;
    const a=b.dataset.rhaAction;if(a==="close")close();
    else if(a==="tab-admissions"||a==="tab-progression")run(async()=>{tab=a.slice(4);await load(0);});
    else if(a==="next"||a==="previous")run(()=>load(Math.max(0,offset+(a==="next"?20:-20))));
    else if(a==="ack")run(async()=>{await request(tab==="progression"?{action:"progression_ack",employee:b.dataset.employee,week:b.dataset.week}:{action:"admissions_ack",employee:b.dataset.employee,admitted:b.dataset.admitted});await load(0);});
  });
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!overlay.hidden){e.preventDefault();close();}});
})();

// Ficha funcional própria; read-only and paginated.
(() => {
  const overlay=document.createElement("div");overlay.className="finance-overlay rh-record-overlay";overlay.hidden=true;
  overlay.innerHTML='<section class="finance-modal rh-modal rh-record-modal" role="dialog" aria-modal="true" aria-labelledby="rh-record-title"><header class="finance-header"><div><h2 id="rh-record-title">🪪 Minha ficha funcional</h2></div><button type="button" class="summary-close" data-rhf-action="close" aria-label="Fechar">×</button></header><div class="finance-body rh-record-body"></div><div class="finance-status rh-record-status" role="status"></div></section>';
  document.body.append(overlay);
  const body=overlay.querySelector(".rh-record-body"),status=overlay.querySelector(".rh-record-status");
  let opener=null,busy=false,offset=0,next=null,target=null;
  const esc=escapeHTML;
  const fmt=(v,dateOnly=false)=>{if(!v)return "—";if(/^\d{4}-\d{2}-\d{2}$/.test(v))return v.split("-").reverse().join("/");const d=new Date(v);return Number.isNaN(d.getTime())?"—":d.toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo",dateStyle:"short",...(dateOnly?{}:{timeStyle:"short"})});};
  const labels={ativo:"Ativo",ausente:"Ausente",suspenso:"Suspenso",exonerado:"Exonerado"};
  const movements={admissao:"Admissão",promocao:"Promoção",alteracao_funcao:"Alteração de função",rebaixamento:"Rebaixamento",advertencia:"Advertência",exoneracao:"Exoneração",suspensao:"Suspensão",reativacao:"Reativação",curso_aprovado:"Curso aprovado",curso_reprovado:"Curso reprovado",curso:"Curso",alteracao_id:"Atualização de ID",alteracao_cargo:"Atualização de cargo",identificacao_inicial:"Identificação inicial",sincronizacao_discord:"Sincronização com o Discord",alteracao_discord_conferida:"Alteração no Discord conferida",ausencia_registrada:"Ausência registrada"};
  const color={admissao:"finance-green",promocao:"finance-green",alteracao_funcao:"rh-blue",curso_aprovado:"finance-green",rebaixamento:"rh-orange",advertencia:"finance-gold",exoneracao:"finance-red",curso_reprovado:"finance-red",suspensao:"finance-red"};
  const icons={admissao:"👤",promocao:"⬆️",alteracao_funcao:"🔄",rebaixamento:"⬇️",advertencia:"⚠️",exoneracao:"❌",suspensao:"⛔",curso:"🎓",curso_aprovado:"🎓",curso_reprovado:"🎓",identificacao_inicial:"🪪",sincronizacao_discord:"🔄",alteracao_discord_conferida:"✅",ausencia_registrada:"📅"};
  function historyNote(record){
    // Localize only the known automatic notes; preserve employee/RH text verbatim.
    const automatic={
      identificacao_inicial:{"Identificacao automatica pelo Discord":"Identificação automática pelo Discord"},
      sincronizacao_discord:{"Atualizacao automatica dos dados do Discord":"Atualização automática dos dados do Discord"},
      alteracao_discord_conferida:{"Alteracao no Discord conferida manualmente pelo RH":"Alteração no Discord conferida manualmente pelo RH"}
    };
    if(record.tipo_movimentacao==="curso_aprovado"&&typeof record.observacao==="string"){
      return record.observacao.replace(/^Conclusao(?=[: ]|$)/,"Conclusão");
    }
    return automatic[record.tipo_movimentacao]?.[record.observacao] || record.observacao;
  }
  function metric(name,value){return `<div class="finance-card rh-record-metric"><span class="finance-muted">${name}</span><strong>${esc(value)}</strong></div>`;}
  function history(rows){
    if(!rows.length)return '<p class="finance-muted">Nenhum registro neste histórico.</p>';
    return rows.map(r=>{
      const code=r.tipo_movimentacao||"",name=movements[code]||String(code).replace(/_/g," ")||"Registro";
      const movement=["promocao","rebaixamento","exoneracao","alteracao_funcao"].includes(code);
      const author=r.responsavel_nome?esc(r.responsavel_nome)+(r.responsavel_cargo?" · "+esc(r.responsavel_cargo):""):"";
      const previous=movement&&r.cargo_anterior?`<p><b>Cargo anterior:</b> ${esc(r.cargo_anterior)}</p>`:"";
      const destination=r.cargo_destino?`<p><b>${movement?"Novo cargo":"Cargo"}:</b> ${esc(r.cargo_destino)}</p>`:"";
      const note=r.observacao?`<p class="rh-record-note">${esc(historyNote(r))}</p>`:"";
      const attribution=author?`<p class="finance-muted rh-record-author">${movement?"":"<b>Responsável:</b> "}${author}</p>`:"";
      const c=movement?r.conferencia:null;
      const conference=c?`<div class="rh-record-conference"><b class="finance-green">✓ Confirmado no Discord</b><small class="finance-muted">${esc(fmt(c.registrado_em))}</small>${c.responsavel_nome?`<p class="finance-muted">Conferido por ${esc(c.responsavel_nome)}${c.responsavel_cargo?" · "+esc(c.responsavel_cargo):""}</p>`:""}${c.observacao&&c.observacao!=="Alteracao no Discord conferida manualmente pelo RH"&&c.observacao!=="Alteração no Discord conferida manualmente pelo RH"?`<p class="rh-record-note">${esc(c.observacao)}</p>`:""}</div>`:"";
      return `<article class="finance-card rh-record-event"><div class="finance-row"><b class="${color[code]||""}">${icons[code]||"📋"} ${esc(name)}</b><small class="finance-muted">${esc(fmt(r.registrado_em))}</small></div>${previous}${destination}${r.curso?`<p><b>Curso:</b> ${esc(r.curso)}</p>`:""}${r.data_conclusao?`<p><b>Conclusão:</b> ${esc(fmt(r.data_conclusao,true))}</p>`:""}${r.certificado_situacao?`<p class="${r.certificado_situacao==="emitido"?"finance-green":"finance-gold"}">${r.certificado_situacao==="emitido"?"Certificado emitido":"Certificado pendente de emissão"}</p>`:""}${movement?note+attribution:attribution+note}${conference}${r.cmo_remocao==="removido"?'<p class="finance-green">✓ Documento de Informação Médica REMOVIDO</p>':""}${movement&&r.situacao_discord==="pendente"?'<small class="finance-gold">Aguardando conferência no Discord</small>':""}</article>`;
    }).join("");
  }
  async function load(page=0){
    if(busy)return;const historyOpen=body.querySelector(".rh-record-history")?.open===true;busy=true;status.textContent="Consultando ficha funcional…";
    overlay.querySelectorAll("button").forEach(b=>b.disabled=true);
    try{
      const response=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(target?{action:"staff_record",id_cidade:target,offset:page}:{action:"my_record",offset:page})});
      const d=await response.json().catch(()=>({}));if(!response.ok)throw new Error(d.message||"Não foi possível consultar a ficha.");
      offset=page;next=d.proximo_offset;
      const f=d.funcionario,r=d.resumo;
      body.innerHTML=`<div class="finance-card rh-record-profile"><div class="finance-row"><div class="rh-record-name"><strong>${esc(f.nome)} | ${esc(f.id_cidade)}</strong><b class="rh-record-role">${esc(f.cargo)}</b></div><span class="${f.situacao==="ativo"?"finance-green":f.situacao==="ausente"?"finance-gold":"finance-red"}">${esc(labels[f.situacao]||f.situacao)}</span></div><div class="rh-record-dates"><div><span class="finance-muted">Admissão</span><b>${esc(fmt(f.data_admissao,true))}</b></div><div><span class="finance-muted">Tempo desde admissão</span><b>${Number.isSafeInteger(f.dias_admissao)?esc(f.dias_admissao)+(f.dias_admissao===1?" dia":" dias"):"—"}</b></div><div><span class="finance-muted">Última atualização</span><b>${esc(fmt(f.atualizado_em))}</b></div></div></div><div class="finance-grid rh-record-metrics">${metric("Cursos concluídos",r.cursos_concluidos)}${metric("Promoções",r.promocoes)}${metric("Advertências",r.advertencias)}${metric("Ausências",r.ausencias)}</div>${target?`<div class="finance-actions"><button type="button" class="finance-button primary" data-rh-movement="${esc(target)}">Movimentações funcionais</button></div>`:""}<details class="rh-record-history" ${historyOpen?"open":""}><summary><span>Histórico funcional <small class="finance-muted">(${esc(d.total_historico)})</small></span><span class="rh-history-toggle" aria-hidden="true"></span></summary><div class="rh-record-history-body">${history(d.historico)}<div class="finance-actions">${page>0?'<button type="button" class="finance-button" data-rhf-action="previous">Anterior</button>':""}${d.mais?'<button type="button" class="finance-button" data-rhf-action="next">Próxima</button>':""}</div></div></details>`;
      if(Array.isArray(d.habilitacoes_institucionais)&&d.habilitacoes_institucionais.length)body.insertAdjacentHTML("beforeend",`<details class="rh-record-history"><summary>Habilitações institucionais</summary><div class="rh-record-history-body">${d.habilitacoes_institucionais.map(h=>`<article class="finance-card rh-course-row"><b>${esc(h.curso)}</b><p>Reconhecimento institucional · ${esc(fmt(h.registrado_em))}</p><small>Autorizado por: ${esc(h.autorizado_por)}</small><p class="finance-muted">${h.publicado?"Certificado publicado no Discord":h.certificado_emitido?"Certificado emitido":"Certificado pendente de emissão"}</p></article>`).join("")}</div></details>`);
      if(d.laudos_restritos===true)body.insertAdjacentHTML("beforeend",`<details class="rh-record-history"><summary>Laudos de especializações · Exclusivo da Direção</summary><div class="rh-record-history-body" data-rhf-reports><button type="button" class="finance-button" data-rhf-action="reports" data-city="${esc(f.id_cidade)}" data-offset="0">Consultar laudos arquivados</button></div></details>`);
      status.textContent="";
    }catch(e){status.textContent=e.message;}
    finally{busy=false;overlay.querySelectorAll("button").forEach(b=>b.disabled=false);}
  }
  async function recordReports(b){
    if(busy)return;busy=true;b.disabled=true;status.textContent="Consultando…";
    const panel=b.closest("[data-rhf-reports]");
    try{
      const query=b.dataset.rhfAction==="reports"?{action:"specialization_record_list",id_cidade:b.dataset.city,offset:Number(b.dataset.offset)}:{action:"specialization_laudos",id:b.dataset.id};
      const res=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(query)});
      const d=await res.json();if(!res.ok)throw new Error(d.message||"Consulta indisponível.");
      if(query.action==="specialization_record_list"){
        panel.innerHTML=(d.rows.map(r=>`<article class="finance-card"><b>${esc(r.curso)}</b><p>${esc(fmt(r.pratica_registrada_em))}</p><button class="finance-button" type="button" data-rhf-action="report" data-id="${esc(r.solicitacao_id)}">Ler laudos</button><div data-rhf-report></div></article>`).join("")||"<p>Nenhum laudo arquivado.</p>")+(d.next_offset!==null?`<button class="finance-button" type="button" data-rhf-action="reports" data-city="${esc(query.id_cidade)}" data-offset="${d.next_offset}">Próxima página</button>`:"")+(query.offset>0?`<button class="finance-button" type="button" data-rhf-action="reports" data-city="${esc(query.id_cidade)}" data-offset="${Math.max(0,query.offset-20)}">Anterior</button>`:"");
      }else{
        b.closest("article").querySelector("[data-rhf-report]").innerHTML=`<h3>Laudo do supervisor</h3><p>${esc(d.supervisor_nome||"")}</p><p style="white-space:pre-wrap">${esc(d.laudo_supervisor||"")}</p><h3>Parecer da Direção</h3><p>${esc(d.decidido_por_nome||"Aguardando decisão")}</p><p style="white-space:pre-wrap">${esc(d.parecer_direcao||"")}</p>`;
      }
      status.textContent="";
    }catch(e){status.textContent=e.message;}finally{busy=false;b.disabled=false;}
  }
  function close(){if(busy)return;overlay.hidden=true;body.replaceChildren();status.textContent="";target=null;if(document.querySelector(".rh-management-overlay")?.hidden!==false)document.body.classList.remove("modal-open");opener?.focus();}
  function openRecord(b,id=null){if(!overlay.hidden)return;opener=b;target=id;overlay.querySelector("#rh-record-title").textContent=id?"🪪 Ficha funcional":"🪪 Minha ficha funcional";overlay.hidden=false;document.body.classList.add("modal-open");overlay.querySelector("[data-rhf-action='close']").focus();load();}
  document.addEventListener("click",e=>{const b=e.target.closest("[data-rh-open='record'],[data-rhm-record]");if(!b)return;openRecord(b,b.hasAttribute("data-rhm-record")?b.dataset.rhmRecord:null);});
  overlay.addEventListener("click",e=>{if(e.target===overlay){close();return;}const b=e.target.closest("[data-rhf-action]");if(!b)return;if(b.dataset.rhfAction==="close")close();else if(b.dataset.rhfAction==="previous")load(Math.max(0,offset-20));else if(b.dataset.rhfAction==="next"&&next!==null)load(next);else if(["reports","report"].includes(b.dataset.rhfAction))void recordReports(b);});
  document.addEventListener("hp-rh-record-open",e=>openRecord(document.activeElement,e.detail?.id||null));
  document.addEventListener("rhMovementChanged",()=>{if(target&&!overlay.hidden)load(0);});
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!overlay.hidden&&document.querySelector(".rh-movement-overlay")?.hidden!==false){e.preventDefault();close();}});
})();

// Gestão de RH — quadro de funcionários e consulta por ID.
(() => {
  const overlay=document.createElement("div");overlay.className="finance-overlay rh-management-overlay";overlay.hidden=true;
  overlay.innerHTML='<section class="finance-modal rh-modal rh-management-modal" role="dialog" aria-modal="true" aria-labelledby="rhm-title"><header class="finance-header"><div><h2 id="rhm-title">👥 Gestão de RH</h2><p>Quadro de funcionários</p></div><button type="button" class="summary-close" data-rhm-action="close" aria-label="Fechar">×</button></header><div class="finance-body rhm-body"></div><div class="finance-status rhm-status" role="status"></div></section>';
  document.body.append(overlay);
  const body=overlay.querySelector(".rhm-body"),status=overlay.querySelector(".rhm-status");
  const esc=escapeHTML,labels={todos:"Todas as situações",ativo:"Ativo",ausente:"Ausente",suspenso:"Suspenso",exonerado:"Exonerado"};
  let opener=null,busy=false,offset=0,next=null,filters={busca:"",cargo:"",situacao:"todos"};
  let presenceGrant=null,presenceOpen=false,presenceBusy=false,presenceEpoch=0,presenceRetry=0;
  function renderPresence(d,error=false){
    const metric=body.querySelector("[data-rhm-online]"),list=body.querySelector("[data-rhm-online-list]");
    if(!metric||!list)return;
    metric.querySelector("strong").textContent=error?"—":String(d.online);
    metric.setAttribute("aria-expanded",String(presenceOpen));
    list.hidden=!presenceOpen;
    list.innerHTML=error?'<p class="finance-muted">Presença indisponível. Tente novamente.</p>':d.funcionarios.length?d.funcionarios.map(f=>`<div class="rhm-online-person"><span class="rhm-online-dot" aria-hidden="true"></span><span><b>${esc(f.nome)} | ${esc(f.id_cidade)}</b><small>${esc(f.cargo)}</small></span></div>`).join(""):'<p class="finance-muted">Nenhum funcionário online.</p>';
  }
  async function presenceRequest(path,data){
    const response=await fetch(path,{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
    if(response.status===429||response.status===503){
      const seconds=Number(response.headers.get("Retry-After"));
      if(Number.isFinite(seconds)&&seconds>0)presenceRetry=Date.now()+seconds*1000;
    }
    if(!response.ok)throw new Error("Presença indisponível.");
    return response.json();
  }
  async function refreshPresence(){
    if(overlay.hidden||busy||presenceBusy||Date.now()<presenceRetry||!body.querySelector("[data-rhm-online]"))return;
    presenceBusy=true;
    const epoch=presenceEpoch;
    try{
      if(!presenceGrant||Date.now()+5000>=presenceGrant.expires*1000){
        const fresh=await presenceRequest("/api/rh",{action:"presence_authorize"});
        if(epoch!==presenceEpoch||overlay.hidden)return;
        presenceGrant=fresh;
      }
      const d=await presenceRequest("/api/rh/presence",{action:"snapshot",ticket:presenceGrant.ticket});
      if(epoch===presenceEpoch&&!overlay.hidden)renderPresence(d);
    }catch(_){if(epoch===presenceEpoch&&!overlay.hidden)renderPresence(null,true);}
    finally{presenceBusy=false;}
  }
  setInterval(refreshPresence,30000);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)void refreshPresence();});
  function card(name,value){return `<div class="finance-card rh-record-metric"><span class="finance-muted">${esc(name)}</span><strong>${esc(value)}</strong></div>`;}
  function close(){if(busy||document.querySelector(".rh-record-overlay")?.hidden===false)return;presenceEpoch++;presenceGrant=null;presenceOpen=false;overlay.hidden=true;body.replaceChildren();status.textContent="";document.body.classList.remove("modal-open");opener?.focus();}
  async function load(page=0){
    if(busy)return;busy=true;status.textContent="Consultando funcionários…";overlay.querySelectorAll("button,input,select").forEach(e=>e.disabled=true);
    try{
      const r=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:"staff_board",...filters,offset:page})});
      const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.message||"Não foi possível consultar o quadro.");
      offset=page;next=d.proximo_offset;presenceEpoch++;presenceGrant=d.presence_grant;
      const t=d.resumo;
      body.innerHTML=`<div class="finance-grid rhm-metrics">${card("Vinculados",t.vinculados)}${card("Ativos",t.ativos)}${card("Ausentes",t.ausentes)}${card("Suspensos",t.suspensos)}${card("Exonerados",t.exonerados)}<button type="button" class="finance-card rh-record-metric rhm-online-metric" data-rhm-action="online" data-rhm-online aria-expanded="${presenceOpen}" aria-controls="rhm-online-list"><span class="finance-muted"><span class="rhm-online-dot" aria-hidden="true"></span> Online</span><strong class="finance-green">—</strong><span class="rh-history-toggle" aria-hidden="true"></span></button></div>
      <div id="rhm-online-list" class="rhm-online-list" data-rhm-online-list ${presenceOpen?"":"hidden"}><p class="finance-muted">Consultando presença…</p></div>
      <form class="rhm-filter"><label>Nome ou ID da cidade<input type="search" name="busca" value="${esc(filters.busca)}" maxlength="100" placeholder="Buscar funcionário"></label><div class="rh-date-grid"><label>Cargo<select name="cargo"><option value="">Todos os cargos</option>${d.cargos.map(c=>`<option value="${esc(c.codigo)}" ${filters.cargo===c.codigo?"selected":""}>${esc(c.nome)}</option>`).join("")}</select></label><label>Situação<select name="situacao">${Object.entries(labels).map(([v,l])=>`<option value="${v}" ${filters.situacao===v?"selected":""}>${esc(l)}</option>`).join("")}</select></label></div><button class="finance-button primary" type="submit">Buscar</button></form>
      <h3 class="rh-section-title">Funcionários <span class="finance-muted">(${esc(d.total_resultados)})</span></h3>
      ${d.funcionarios.length?d.funcionarios.map(f=>`<button type="button" class="finance-card rhm-person" data-rhm-record="${esc(f.id_cidade)}"><span><b>${esc(f.nome)} | ${esc(f.id_cidade)}</b><small>${esc(f.cargo)}</small></span><span class="${f.situacao==="ativo"?"finance-green":f.situacao==="ausente"?"finance-gold":"finance-red"}">${esc(labels[f.situacao]||f.situacao)}</span><span aria-hidden="true">›</span></button>`).join(""):'<p class="finance-muted">Nenhum funcionário encontrado.</p>'}
      <div class="finance-actions">${page>0?'<button type="button" class="finance-button" data-rhm-action="previous">Anterior</button>':""}${d.mais?'<button type="button" class="finance-button" data-rhm-action="next">Próxima</button>':""}</div>`;
      status.textContent="";
    }catch(e){status.textContent=e.message;}
    finally{busy=false;overlay.querySelectorAll("button,input,select").forEach(e=>e.disabled=false);refreshPresence();}
  }
  document.addEventListener("click",e=>{const b=e.target.closest("[data-rh-open='management']");if(!b||!overlay.hidden)return;opener=b;filters={busca:"",cargo:"",situacao:"todos"};overlay.hidden=false;document.body.classList.add("modal-open");overlay.querySelector("[data-rhm-action='close']").focus();load();});
  overlay.addEventListener("submit",e=>{if(!e.target.matches(".rhm-filter"))return;e.preventDefault();filters=Object.fromEntries(new FormData(e.target));load();});
  overlay.addEventListener("click",e=>{if(e.target===overlay){close();return;}const b=e.target.closest("[data-rhm-action]");if(!b)return;if(b.dataset.rhmAction==="close")close();else if(b.dataset.rhmAction==="online"){
      presenceOpen=!presenceOpen;b.setAttribute("aria-expanded",String(presenceOpen));const list=body.querySelector("[data-rhm-online-list]");if(list)list.hidden=!presenceOpen;if(presenceOpen)refreshPresence();
    }else if(b.dataset.rhmAction==="previous")load(Math.max(0,offset-20));else if(b.dataset.rhmAction==="next"&&next!==null)load(next);});
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!e.defaultPrevented&&!overlay.hidden&&document.querySelector(".rh-record-overlay")?.hidden!==false)close();});
})();

// Movimentações funcionais do RH — with manual Discord confirmation.
(() => {
  const overlay=document.createElement("div");overlay.className="finance-overlay rh-movement-overlay";overlay.hidden=true;
  overlay.innerHTML='<section class="finance-modal rh-modal" role="dialog" aria-modal="true" aria-labelledby="rh-mov-title"><header class="finance-header"><div><h2 id="rh-mov-title">📋 Movimentações funcionais</h2><p class="rh-mov-identity"></p></div><button type="button" class="summary-close" data-rhmove-action="close" aria-label="Fechar">×</button></header><div class="finance-body rh-mov-body"></div><div class="finance-status rh-mov-status" role="status"></div></section>';
  document.body.append(overlay);
  const body=overlay.querySelector(".rh-mov-body"),status=overlay.querySelector(".rh-mov-status"),identity=overlay.querySelector(".rh-mov-identity");
  const esc=escapeHTML,labels={admissao:"👤 Admissão",promocao:"⬆️ Promoção",alteracao_funcao:"🔄 Alteração de função",rebaixamento:"⬇️ Rebaixamento",advertencia:"⚠️ Advertência",exoneracao:"❌ Exoneração"},discordState={pendente:"Confirmação manual pendente",conferido:"Discord conferido",nao_aplicavel:"Sem alteração de cargos"};
  let busy=false,opener=null,target=null,ticket=null,offset=0,next=null,changed=false,operation=null,destinations={};
  async function request(data){const r=await fetch("/api/rh",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.message||"Não foi possível concluir a movimentação.");return d;}
  function setBusy(v){busy=v;overlay.querySelectorAll("button,input,select,textarea").forEach(e=>e.disabled=v||e.hasAttribute("data-permanent-disabled"));}
  function syncForm(){
    const form=body.querySelector(".rh-mov-form");if(!form)return;
    const type=form.elements.tipo.value,dest=form.querySelector("[data-mov-dest]"),date=form.querySelector("[data-mov-date]");
    dest.hidden=!["promocao","rebaixamento","alteracao_funcao"].includes(type);date.hidden=type!=="admissao";
    const main=form.querySelector("[data-mov-main]"),mainSelect=form.elements.cargo_principal;
    main.hidden=type!=="promocao";
    mainSelect.required=!main.hidden;
    dest.querySelector("[data-mov-dest-label]").textContent=type==="promocao"?"Função de destino":"Cargo de destino";
    const select=form.elements.cargo_destino,previous=select.value,options=destinations[type]||[];
    const mains=[...new Map(options.filter(c=>c.principal_codigo).map(c=>[c.principal_codigo,c.principal_nome])).entries()];
    mainSelect.replaceChildren(...mains.map(([codigo,nome])=>new Option(nome,codigo)));
    select.replaceChildren(new Option("Selecione o cargo",""),...options.map(c=>new Option(c.nome,c.codigo)));
    if(options.some(c=>c.codigo===previous))select.value=previous;
    select.required=!dest.hidden;form.elements.data_admissao.required=!date.hidden;form.elements.observacao.required=type!=="admissao";
  }
  async function load(page=0){
    const d=await request({action:"movement_context",id_cidade:target,offset:page});ticket=d.ticket;offset=page;next=d.next_offset;destinations=d.destinos||{};
    identity.textContent=d.funcionario.nome+" | "+d.funcionario.id_cidade+" · "+d.funcionario.cargo;
    const fmt=v=>v?new Date(v).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"}):"—";
    body.innerHTML=`${d.alteracao_pendente?'<p class="finance-gold">Existe uma alteração de cargo aguardando confirmação no Discord.</p>':""}${d.tipos.length?`<form class="rh-mov-form"><label>Procedimento<select name="tipo" required><option value="">Selecione a movimentação</option>${d.tipos.map(t=>`<option value="${t}">${esc(labels[t])}</option>`).join("")}</select></label><label data-mov-main hidden>Cargo principal de destino<select name="cargo_principal"></select></label><label data-mov-dest hidden><span data-mov-dest-label>Cargo de destino</span><select name="cargo_destino"><option value="">Selecione o cargo</option></select></label><label data-mov-date hidden>Data de admissão<input type="date" name="data_admissao" max="${esc(d.hoje)}" value="${esc(d.hoje)}"></label><label>Observação<textarea name="observacao" maxlength="500" rows="3"></textarea></label><button type="submit" class="finance-button primary">Registrar movimentação</button></form>`:""}<h3 class="rh-section-title">Movimentações registradas</h3>${d.rows.length?d.rows.map(r=>`<article class="finance-card"><div class="finance-row"><b>${esc(labels[r.tipo]||r.tipo)}</b><small class="finance-muted">${esc(fmt(r.registrado_em))}</small></div>${r.cargo_destino?`<p>${esc(r.cargo_anterior)} → ${esc(r.cargo_destino)}</p>`:""}${r.data_admissao?`<p>Admissão: ${esc(r.data_admissao.split("-").reverse().join("/"))}</p>`:""}${r.observacao?`<p class="rh-record-note">${esc(r.observacao)}</p>`:""}<p class="finance-muted">Responsável: ${esc(r.responsavel_nome)} · ${esc(r.responsavel_cargo)}</p><p class="${r.situacao_discord==="pendente"?"finance-gold":"finance-muted"}">${esc(discordState[r.situacao_discord])}</p>${r.retificada?'<p class="finance-muted">Registro retificado em auditoria · comunicado original preservado</p>':r.discord_publicado?'<p class="finance-muted">Publicado no Discord</p>':r.discord_entrega_incerta?'<p class="finance-gold">Entrega incerta — consulte o RH.</p>':r.pode_publicar?`<button type="button" class="finance-button" data-rhmove-action="publish" data-id="${esc(r.id)}">Publicar no Discord</button>`:r.tipo==="alteracao_funcao"?'<p class="finance-muted">Alteração de função — registro interno</p>':""}${r.cmo_remocao==="removido"?'<button type="button" class="finance-button" disabled data-permanent-disabled>✓ Documento de Informação Médica REMOVIDO</button>':r.cmo_remocao==="nao_publicado"?'<p class="finance-muted">Identificação não publicada. Contrato preservado.</p>':r.cmo_remocao==="pendente"?`<button type="button" class="finance-button" data-rhmove-action="cmo-remove" data-id="${esc(r.id)}">Conferir remoção da identificação</button>`:""}${r.tipo==="exoneracao"&&!r.retificada&&(r.cursos_discord_pendentes===null||r.cursos_discord_pendentes>0)?`<button type="button" class="finance-button" data-rhmove-action="publish" data-id="${esc(r.id)}">Atualizar cursos no Discord${r.cursos_discord_pendentes>0?" ("+esc(r.cursos_discord_pendentes)+")":""}</button>`:""}${r.pode_conferir?`<button type="button" class="finance-button" data-rhmove-action="confirm" data-id="${esc(r.id)}">Confirmar alteração manual no Discord</button>`:""}</article>`).join(""):'<p class="finance-muted">Nenhuma movimentação registrada.</p>'}<div class="finance-actions">${page>0?'<button type="button" class="finance-button" data-rhmove-action="previous">Anterior</button>':""}${next!==null?'<button type="button" class="finance-button" data-rhmove-action="next">Próxima</button>':""}</div>`;
    syncForm();
  }
  async function run(task){if(busy)return;setBusy(true);status.textContent="Aguarde…";try{status.textContent=await task()||"";}catch(e){status.textContent=e.message;}finally{setBusy(false);}}
  function close(){if(busy)return;overlay.hidden=true;body.replaceChildren();status.textContent="";identity.textContent="";ticket=null;operation=null;if(changed){document.dispatchEvent(new Event("rhMovementChanged"));}else opener?.focus();}
  document.addEventListener("click",e=>{const b=e.target.closest("[data-rh-movement]");if(!b||!overlay.hidden)return;opener=b;target=b.dataset.rhMovement;changed=false;overlay.hidden=false;overlay.querySelector("[data-rhmove-action='close']").focus();run(()=>load());});
  overlay.addEventListener("change",e=>{if(e.target.name==="tipo")syncForm();});
  overlay.addEventListener("submit",e=>{
    if(!e.target.matches(".rh-mov-form"))return;e.preventDefault();if(busy)return;
    const f=Object.fromEntries(new FormData(e.target)),kind=f.tipo;
    if(!confirm("Confirma o registro de "+labels[kind]+" na ficha deste funcionário?"))return;
    const data={tipo:kind,cargo_destino:["promocao","rebaixamento","alteracao_funcao"].includes(kind)?f.cargo_destino:null,data_admissao:kind==="admissao"?f.data_admissao:null,observacao:f.observacao.trim()};
    const fingerprint=JSON.stringify(data);if(!operation||operation.fingerprint!==fingerprint)operation={fingerprint,key:crypto.randomUUID()};
    run(async()=>{const result=await request({action:"movement_register",ticket,...data,chave:operation.key});changed=true;operation=null;try{await load();}catch(_){return result.message+" Atualize a ficha para conferir.";}return result.message;});
  });
  overlay.addEventListener("click",e=>{
    if(e.target===overlay){close();return;}const b=e.target.closest("[data-rhmove-action]");if(!b)return;
    if(b.dataset.rhmoveAction==="close")close();
    else if(b.dataset.rhmoveAction==="previous")run(()=>load(Math.max(0,offset-20)));
    else if(b.dataset.rhmoveAction==="next"&&next!==null)run(()=>load(next));
    else if(b.dataset.rhmoveAction==="cmo-remove"){run(async()=>{const d=await request({action:"movement_cmo_remove",id:b.dataset.id});if(d.cmo_remocao==="removido"||d.cmo_remocao==="nao_publicado"){b.setAttribute("data-permanent-disabled","");b.textContent=d.cmo_remocao==="removido"?"✓ Documento de Informação Médica REMOVIDO":"Identificação não publicada";changed=true;}await load(offset);return d.message;});}
    else if(b.dataset.rhmoveAction==="publish"){run(async()=>{const d=await request({action:"movement_publish",id:b.dataset.id});await load(offset);return d.message;});}
    else if(b.dataset.rhmoveAction==="confirm"&&confirm("Você confirma que realizou e verificou a alteração no Discord?")){
      run(async()=>{const d=await request({action:"movement_confirm",id:b.dataset.id});changed=true;await load(offset);return d.message;});
    }
  });
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!overlay.hidden){e.preventDefault();close();}});
})();

void refreshMonthlyAward();
window.addEventListener("focus",()=>void refreshMonthlyAward());
setInterval(()=>void refreshMonthlyAward(),60000);

// Financeiro HP: independent from the existing summary and medical documents.
(() => {
  const button=document.createElement("button");
  button.type="button";button.className="header-action repasse-btn";button.title="Registrar venda / Controle de repasses";
  button.setAttribute("aria-label",button.title);
  //button.innerHTML='<svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>';
  button.innerHTML='<svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 3v18M7 12l10-9M7 12l10 9M2.5 12h9M7 12h9"/></svg>';
  document.querySelector(".header-tools").insertBefore(button,document.querySelector(".trash-btn"));
  const overlay=document.createElement("div");overlay.className="finance-overlay";overlay.hidden=true;
  overlay.innerHTML='<section class="finance-modal" role="dialog" aria-modal="true" aria-labelledby="finance-title"><header class="finance-header"><div><h2 id="finance-title">Controle de repasses</h2><p id="finance-name"></p></div><button type="button" class="summary-close" data-faction="close" aria-label="Fechar">×</button></header><nav class="finance-tabs" aria-label="Repasses"></nav><div class="finance-body"></div><div class="finance-status" role="status"></div></section>';
  document.body.append(overlay);
  const body=overlay.querySelector(".finance-body"), tabs=overlay.querySelector(".finance-tabs"),status=overlay.querySelector(".finance-status");
  const name=overlay.querySelector("#finance-name");
  let state=null,tab="summary",busy=false,revision=0,pendingSale=null,pendingDeposit=null,offset=0;
  const pendingRepresentations=new Map();
  const fmt=v=>money(v||0), esc=escapeHTML;
  const date=v=>new Date(v).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"});
  const ref=r=>"HPOASIS-REP-"+String(r.numero_comprovante).padStart(6,"0");
  const label=s=>({pendente:"Aguardando confirmação",confirmado:"Confirmado",recusado:"Recusado",devolvido:"Devolvido automaticamente"}[s]||s);
  const color=s=>({pendente:"finance-gold",confirmado:"finance-green",recusado:"finance-red",devolvido:"finance-gold"}[s]||"");
  function toast(msg){document.querySelector(".finance-toast")?.remove(); const el=document.createElement("div");el.className="finance-toast";el.setAttribute("role","status");el.textContent=msg;document.body.append(el);setTimeout(()=>el.remove(),6500);}
  async function request(payload,pdf=false){
    const r=await fetch("/api/repasse",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
    if(!r.ok){const d=await r.json().catch(()=>({}));const error=new Error(d.message||"Não foi possível concluir. Tente novamente.");error.code=d.code;error.http=r.status;throw error;}
    return pdf?r.blob():r.json();
  }
  function card(title,value,cls=""){return '<div class="finance-card"><div class="finance-muted">'+esc(title)+'</div><strong class="'+cls+'">'+esc(value)+'</strong></div>';}
  function action(title,act,extra="",cls=""){return '<button type="button" class="finance-button '+cls+'" data-faction="'+act+'" '+extra+'>'+esc(title)+'</button>';}
  const close=()=>{if(busy)return;revision++;overlay.hidden=true;button.focus();};
  let directionRoles=[],directionFilter="pendente";
  function renderTabs(){tabs.innerHTML=[["summary","Resumo"],["sales","Vendas"],["deposits","Depósitos"],...(directionRoles.length?[["direction","Prestações de contas"],["ranking","Desempenho"]]:[])].map(([v,l])=>action(l,"tab",'data-tab="'+v+'"',tab===v?"active":"")).join("");}
  const dayLabel=d=>new Date(d+"T12:00:00Z").toLocaleDateString("pt-BR",{timeZone:"UTC",day:"2-digit",month:"long",year:"numeric"});
  const monthLabel=d=>{const s=new Date(d+"T12:00:00Z").toLocaleDateString("pt-BR",{timeZone:"UTC",month:"long",year:"numeric"});return s[0].toUpperCase()+s.slice(1);};
  const shiftDay=(d,n)=>{const x=new Date(d+"T12:00:00Z");x.setUTCDate(x.getUTCDate()+n);return x.toISOString().slice(0,10);};
  let salesFilter="month",salesCustomStart="",salesCustomEnd="",rankingMonth="",salesMonth="";
  let expandedDays=new Map();
  function period(){
    const first=state.mes_atual,today=state.hoje;
    const monday=shiftDay(today,-((new Date(today+"T12:00:00Z").getUTCDay()+6)%7));
    let start=first,end=today;
    if(salesFilter==="today")start=today;
    if(salesFilter==="week")start=monday;
    if(salesFilter==="previous"){start=shiftDay(monday,-7);end=shiftDay(monday,-1);}
    if(salesFilter==="custom"){start=salesCustomStart||first;end=salesCustomEnd||today;}
    return {start:start<first?first:start,end:end>today?today:end};
  }
  function saleCard(r){
    return '<div class="finance-card finance-sale"><div class="finance-muted">'+esc(date(r.registrado_em))+'</div><strong>'+fmt(r.valor_venda)+'</strong><div class="finance-row"><span>Repasse'+(r.percentual_repasse!=null?' ('+esc(r.percentual_repasse)+'%)':'')+'</span><span>'+fmt(r.valor_repasse)+'</span></div><div class="finance-muted">'+(r.itens||[]).map(i=>esc(i.quantidade+" × "+i.nome)).join(" · ")+'</div></div>';
  }
  async function renderSales(turn){
    const months=await request({action:"months"});
    if(turn!==revision)return;
    const old=(months.months||[]).filter(m=>m.encerrado);
    if(salesMonth&&salesMonth!==state.mes_atual){
      const result=await request({action:"month",month:salesMonth});
      if(turn!==revision)return;
      const r=result.month;
      body.innerHTML=action("Voltar às vendas","sales-current")+'<div class="finance-month-heading"><h3>'+esc(monthLabel(salesMonth))+'</h3><div class="finance-muted">Prestação de contas mensal</div><b class="finance-green">Encerrado</b></div><div class="finance-grid">'+
        card("Vendas realizadas",r.vendas_realizadas)+card("Total comercializado",fmt(r.total_comercializado))+card("Seu Lucro",fmt(r.lucro_funcionario),"finance-green")+card("Seu Repasse",fmt(r.repasse_total))+card("Seus Depósitos confirmados",fmt(r.depositos_confirmados),"finance-green")+card("Seus repasses que retornaram",fmt(r.repasses_retornados),"finance-gold")+'</div>'+
        card("Saldo a regularizar no fechamento",fmt(r.saldo_a_regularizar))+card("Repasses retornados regularizados",fmt(r.retornados_regularizados),"finance-green")+card("Saldo pendente atual deste mês",fmt(r.saldo_pendente_atual),"finance-gold");
      return;
    }
    salesMonth="";
    const {start,end}=period();
    let html='<div class="finance-month-heading"><h3>'+esc(monthLabel(state.mes_atual))+'</h3><div class="finance-muted">Vendas do mês vigente</div></div><label for="finance-sales-filter">Período</label><select id="finance-sales-filter">'+[["month","Mês atual"],["today","Hoje"],["week","Semana atual"],["previous","Semana anterior"],["custom","Personalizado"]].map(([v,l])=>'<option value="'+v+'" '+(salesFilter===v?'selected':'')+'>'+l+'</option>').join("")+'</select>';
    if(salesFilter==="custom")html+='<div class="finance-grid finance-date-filter"><label>De<input id="finance-start" type="date" min="'+esc(state.mes_atual)+'" max="'+esc(state.hoje)+'" value="'+esc(start)+'"></label><label>Até<input id="finance-end" type="date" min="'+esc(state.mes_atual)+'" max="'+esc(state.hoje)+'" value="'+esc(end)+'"></label></div>'+action("Aplicar filtro","apply-filter");
    if(start<=end){
      const r=await request({action:"days",start,end});if(turn!==revision)return;
      html+='<div class="finance-grid finance-period-total">'+card("Vendas no período",r.total_vendas)+card("Total comercializado",fmt(r.total_comercializado))+card("Repasse",fmt(r.total_repasse))+card("Lucro",fmt(r.total_lucro),"finance-green")+'</div>';
      html+=(r.dias||[]).map(d=>'<details class="finance-day" data-day="'+esc(d.dia)+'"><summary><div><b>'+esc(dayLabel(d.dia))+'</b><span class="finance-muted">'+esc(d.vendas_realizadas)+' venda(s)</span></div><div class="finance-day-total"><strong>'+fmt(d.comercializado)+'</strong><span class="finance-muted">Repasse: '+fmt(d.repasse)+'</span></div></summary><div class="finance-day-body"><div class="finance-day-items"></div><div class="finance-day-pagination"></div>'+(Number(d.vendas_detalhadas)<Number(d.vendas_realizadas)?'<p class="finance-muted">Parte dos detalhes foi consolidada; os valores permanecem contabilizados.</p>':'')+'</div></details>').join("")||'<p class="finance-muted">Nenhuma venda encontrada neste período.</p>';
    }else html+='<p class="finance-muted">Não há datas deste período dentro do mês vigente.</p>';
    if(old.length)html+='<h3 class="finance-history-title">Meses encerrados</h3>'+old.map(m=>'<button type="button" class="finance-history-month finance-card" data-faction="sales-month" data-month="'+esc(m.mes)+'"><b>'+esc(monthLabel(m.mes))+'</b><span class="finance-muted">Resumo financeiro mensal</span></button>').join("");
    expandedDays=new Map();body.innerHTML=html;
    body.querySelectorAll(".finance-day").forEach(el=>el.addEventListener("toggle",()=>{if(el.open&&!expandedDays.has(el.dataset.day))loadDay(el);}));
  }
  async function loadDay(el){
    const key=el.dataset.day,turn=revision;
    const items=el.querySelector(".finance-day-items"),pagination=el.querySelector(".finance-day-pagination");
    const record=expandedDays.get(key)||{next:0,loading:false,done:false};
    if(record.loading||record.done)return;
    expandedDays.set(key,record);record.loading=true;
    pagination.textContent="Carregando…";
    try{
      const r=await request({action:"day",day:key,offset:record.next});
      if(turn!==revision||!el.isConnected)return;
      items.insertAdjacentHTML("beforeend",(r.vendas||[]).map(saleCard).join(""));
      record.next=r.proximo_offset;record.done=!r.mais;
      pagination.innerHTML=r.mais?action("Carregar mais","day-more"):"";
      if(!items.childElementCount&&!r.mais)pagination.textContent="Nenhum detalhe individual disponível.";
    }catch(e){if(turn===revision)pagination.innerHTML='<p class="finance-muted">'+esc(e.message)+'</p>'+action("Tentar novamente","day-more");}
    finally{record.loading=false;}
  }
  async function renderRanking(turn){
    const month=rankingMonth&&rankingMonth<=state.mes_atual?rankingMonth:state.mes_atual;
    rankingMonth=month;
    const r=await request({action:"ranking",month});if(turn!==revision)return;
    if(r.total_repasse_confirmado==null||r.total_funcionarios_confirmados==null||!Array.isArray(r.ranking)||r.ranking.some(v=>v.total_repasse_confirmado==null))throw new Error("O desempenho por repasses confirmados ainda não está disponível.");
    body.innerHTML='<h3>Desempenho dos funcionários</h3><label for="finance-ranking-month">Mês de referência</label><input type="month" id="finance-ranking-month" value="'+esc(month.slice(0,7))+'" max="'+esc(state.mes_atual.slice(0,7))+'"><div class="finance-grid finance-period-total">'+card("Total de repasses confirmados",fmt(r.total_repasse_confirmado))+card("Funcionários com repasses confirmados",r.total_funcionarios_confirmados)+'</div>'+
      (r.ranking||[]).map((v,i)=>'<div class="finance-card finance-rank"><span class="finance-rank-position">'+(["🥇","🥈","🥉"][i]||esc(v.posicao_geral)+"º")+'</span><div><b>'+esc(v.funcionario_nome)+'</b> <span class="finance-muted">('+esc(v.funcionario_cargo)+')</span><div class="finance-muted">'+esc(v.vendas_realizadas)+' vendas</div></div><strong>'+fmt(v.total_repasse_confirmado)+'</strong></div>').join("")+((r.ranking||[]).length?"":'<p class="finance-muted">Nenhum funcionário com repasses confirmados neste mês.</p>');
  }
  async function render(next="summary",page=0){
    const turn=++revision;tab=next;offset=page;body.textContent="Carregando…";status.textContent="";
    try{
      state=await request({action:"summary"});
      if(turn!==revision)return;
      name.textContent=state.nome;directionRoles=state.direcao||[];renderTabs();
      if(tab==="sales"){await renderSales(turn);return;}
      if(tab==="ranking"){await renderRanking(turn);return;}
      if(tab==="summary"){
        const r=state.resumo;
        body.innerHTML='<div class="finance-month-heading"><h3>'+esc(monthLabel(state.mes_atual))+'</h3></div><div class="finance-grid">'+card("Total comercializado",fmt(r.comercializado))+card("Lucro do funcionário",fmt(r.lucro),"finance-green")+card("Repasse total",fmt(r.repasse))+card("Vendas registradas",r.vendas)+'</div>'+card("Disponível deste mês",fmt(r.disponivel_mes),"finance-gold")+card("Saldo anterior disponível",fmt(r.disponivel_anterior),"finance-gold")+card("Disponível para depositar",fmt(r.disponivel),"finance-gold")+card("Aguardando confirmação",fmt(r.pendente),"finance-gold")+card("Repasse deste mês confirmado",fmt(r.confirmado),"finance-green")+action("Registrar depósito","prepare-deposit",Number(r.disponivel)>0?"":"disabled","primary");
        return;
      }
      const result=await request({action:tab,offset:page,...(tab==="direction"?{status:directionFilter}:{})});if(turn!==revision)return;
      let html=tab==="direction"&&result.totals?'<div class="finance-grid">'+card("Depósitos pendentes",result.totals.quantidade)+card("Total aguardando",fmt(result.totals.valor),"finance-gold")+'</div><label for="finance-direction-filter">Filtrar situação</label><select id="finance-direction-filter">'+["pendente","confirmado","recusado","devolvido","todos"].map(v=>'<option value="'+v+'" '+(v===directionFilter?'selected':'')+'>'+(v==="todos"?"Todos":label(v))+'</option>').join('')+'</select>':"";
      html+=result.rows.map(r=>{
        const id=esc(r.id);
        return '<div class="finance-card"><b>'+esc(ref(r))+'</b><div class="finance-muted">'+esc(r.funcionario_nome)+' · '+esc(date(r.solicitado_em))+'</div><div class="'+color(r.status)+'">'+label(r.status)+'</div><strong>'+fmt(r.valor_deposito)+'</strong>'+(r.numero_comprovante_origem!=null?'<p class="finance-muted">Reapresentação de: '+esc(ref({numero_comprovante:r.numero_comprovante_origem}))+'</p>':'')+(r.motivo_recusa?'<p>'+esc(r.motivo_recusa)+'</p>':'')+(r.status==="devolvido"?'<p class="finance-muted">Encerramento mensal · saldo liberado para regularização'+(r.devolvido_em?' · '+esc(date(r.devolvido_em)):'')+'</p>':'')+'<div class="finance-actions">'+action("Comprovante PDF","pdf",'data-id="'+id+'"')+(r.status==="confirmado"?action("PDF confirmado","pdf-confirmed",'data-id="'+id+'"'):"")+(r.discord_publicado_status!==r.status?action("Atualizar Discord","discord",'data-id="'+id+'"'):"")+(tab==="deposits"&&r.status==="devolvido"&&!r.reapresentado?action("Reapresentar depósito","prepare-represent",'data-id="'+id+'" data-amount="'+esc(r.valor_deposito)+'" data-ref="'+esc(ref(r))+'"',"primary"):"")+(tab==="direction"&&r.status==="pendente"?action("Recusar","prepare-reject",'data-id="'+id+'"')+action("Confirmar","prepare-confirm",'data-id="'+id+'"',"primary"):"")+'</div></div>';
      }).join("");
      body.innerHTML=html+(result.rows.length?"":"Nenhum registro encontrado.")+'<div class="finance-actions">'+(page?action("Página anterior","previous"):"")+(result.more?action("Mais registros","next"):"")+'</div>';
    }catch(e){if(turn===revision){body.textContent="";status.textContent=e.message;}}
  }
  async function registerSale(){
    if(financeSaleBusy)return;
    if(hpDocumentPerms.segunda_via_documentos===true&&!pendingSale){
      const previous=JSON.stringify(hpCopyPending);await refreshCopyPendings();
      if(financeSaleBusy)return;
      if(!hpCopyPendingLoaded){toast("Não foi possível conferir segundas vias pendentes.");return;}
      if(previous!==JSON.stringify(hpCopyPending)){toast("Pendências atualizadas. Confira o pedido e registre novamente.");return;}
    }
    if((!catalogReady()||catalogLoading)&&!pendingSale){toast("Atualize o catálogo antes de registrar a venda.");return;}
    const items=allItems().filter(i=>quantityOf(i.name)>0).map(i=>({name:i.name,quantity:quantityOf(i.name),price:i.price.toFixed(2)}));
    if(!items.length&&!pendingSale){overlay.hidden=false;await render();return;}
    if(!pendingSale){
      if(items.some(i=>allItems().find(x=>x.name===i.name)?.tag==="NÃO VENDER")){toast("Remova os itens marcados como NÃO VENDER.");return;}
      const procedures=items.filter(i=>surgeryProcedureCode(i.name));
      const version=catalogSnapshot?.versao,copyRefs=hpCopyPending.map(r=>r.documento_id);
      if(procedures.length){
        if(procedures.length!==1||procedures[0].quantity!==1||items.some(i=>i.name==="Laudo Psicológico – Avaliação Pré-Cirúrgica")){toast("Registre uma cirurgia autorizada por vez, separada do laudo.");return;}
        await rhLoadPermissions();
        if(hpDocumentPerms.autorizacao_cirurgica!==true){toast("Operação exclusiva da Cirurgia e Direção.");return;}
        openSurgeryAuthorization(surgeryProcedureCode(procedures[0].name),cirurgia=>{
          const current=allItems().filter(i=>quantityOf(i.name)>0).map(i=>({name:i.name,quantity:quantityOf(i.name),price:i.price.toFixed(2)}));
          if(financeSaleBusy||pendingSale||JSON.stringify(items)!==JSON.stringify(current)||version!==catalogSnapshot?.versao){toast("Pedido alterado. Confira os valores e registre novamente.");return;}
          pendingSale={items,version,key:crypto.randomUUID(),cirurgia,copyRefs};
          void registerSale();
        });return;
      }
      pendingSale={items,version,key:crypto.randomUUID(),copyRefs};
    }
    financeSaleBusy=true;button.disabled=true;
    try{
      const r=await request({action:"sale",items:pendingSale.items,version:pendingSale.version,operation:pendingSale.key,...(pendingSale.copyRefs?.length?{second_copy_ids:pendingSale.copyRefs}:{}),...(pendingSale.cirurgia?{cirurgia:pendingSale.cirurgia}:{})});
      if(!r.venda||r.venda.valor_repasse==null)throw new Error("Venda não confirmada.");
      financeSaleBusy=false;saleUncertain=false;hpCopyPending=hpCopyPending.filter(r=>!pendingSale.copyRefs?.includes(r.documento_id));pendingSale=null;clearAll();void refreshCopyPendings();toast("Venda registrada com sucesso! Repasse: "+fmt(r.venda.valor_repasse));
      refreshCatalog();
    }catch(e){
      if(e.code==="second_copy_changed"){
        pendingSale=null;saleUncertain=false;financeSaleBusy=false;await refreshCopyPendings();
        toast(e.message);
      }else if(e.code==="catalog_changed"){
        pendingSale=null;saleUncertain=false;financeSaleBusy=false;
        const ok=await refreshCatalog(true);
        toast(ok?"Os valores foram atualizados. Confira o pedido e registre novamente.":"Catálogo alterado. Atualize os valores antes de registrar.");
      }else if([400,401,403,404].includes(e.http)&&!saleUncertain){
        // A generic 409 from the repository may follow a committed sale whose response was lost.
        // Only explicit validation/auth rejections permit abandoning the operation key.
        pendingSale=null;toast(e.message+" Pedido mantido.");
      }else{
        saleUncertain=true;toast(e.message+" Venda não confirmada. Clique novamente no cifrão para conferir a mesma operação; o pedido está bloqueado.");
      }
    }finally{financeSaleBusy=false;button.disabled=false;}
  }
  button.addEventListener("click",registerSale);
  overlay.addEventListener("change",e=>{
    if(busy)return;
    if(e.target.id==="finance-direction-filter"){directionFilter=e.target.value;render("direction");}
    if(e.target.id==="finance-sales-filter"){salesFilter=e.target.value;render("sales");}
    if(e.target.id==="finance-ranking-month"&&e.target.value){rankingMonth=e.target.value+"-01";render("ranking");}
  });
  overlay.addEventListener("click",async e=>{
    if(e.target===overlay){close();return;}
    const b=e.target.closest("[data-faction]");if(!b||busy)return;
    const a=b.dataset.faction;
    if(a==="close"){close();return;}
    if(a==="tab"){if(b.dataset.tab==="sales")salesMonth="";await render(b.dataset.tab);return;}
    if(a==="sales-month"){salesMonth=b.dataset.month;await render("sales");return;}
    if(a==="sales-current"){salesMonth="";await render("sales");return;}
    if(a==="day-more"){await loadDay(b.closest(".finance-day"));return;}
    if(a==="apply-filter"){
      const start=body.querySelector("#finance-start"),end=body.querySelector("#finance-end");
      if(!start.value||!end.value||!start.checkValidity()||!end.checkValidity()||start.value>end.value){status.textContent="Informe um intervalo válido dentro do mês vigente.";return;}
      salesCustomStart=start.value;salesCustomEnd=end.value;await render("sales");return;
    }
    if(a==="previous"||a==="next"){await render(tab,Math.max(0,offset+(a==="next"?50:-50)));return;}
    if(a==="prepare-deposit"){
      body.innerHTML=card("Valor disponível para repasse",fmt(state.resumo.disponivel),"finance-green")+(Number(state.resumo.disponivel_anterior)>0?'<p class="finance-muted">Inclui saldo de meses anteriores. Confira os depósitos já feitos no banco antes de declarar um novo repasse; não pague duas vezes.</p>':'')+'<label><input id="finance-declare" type="checkbox"> Declaro que realizei o depósito no banco do Hospital do Sul.</label><div class="finance-actions">'+action("Cancelar","back")+action("Registrar depósito","deposit",'',"primary")+'</div>';return;
    }
    if(a==="prepare-represent"){
      const id=b.dataset.id;
      body.innerHTML='<h3>Reapresentar depósito</h3><p class="finance-muted">Comprovante original: '+esc(b.dataset.ref)+'</p>'+card("Valor original",fmt(b.dataset.amount),"finance-gold")+'<p>Não faça um novo pagamento caso já tenha depositado este valor.</p><label><input id="finance-represent-declare" type="checkbox"> Confirmo que este valor já foi depositado no banco do Hospital do Sul e estou reapresentando o pagamento original.</label><div class="finance-actions">'+action("Cancelar","back")+action("Reapresentar depósito","represent",'data-id="'+esc(id)+'"',"primary")+'</div>';return;
    }
    if(a==="prepare-confirm"||a==="prepare-reject"){
      const reject=a==="prepare-reject";
      body.innerHTML='<h3>'+ (reject?"Recusar depósito":"Confirmar depósito")+'</h3><label for="finance-role">Responsável pela análise</label><select id="finance-role">'+directionRoles.map(r=>'<option value="'+esc(r)+'">'+(r==="director"?"Diretor":"Diretora")+'</option>').join("")+'</select>'+(reject?'<label for="finance-reason">Motivo da recusa</label><textarea id="finance-reason" maxlength="250"></textarea>':'<p class="finance-muted">Confirme somente após conferir o depósito no banco.</p>')+'<div class="finance-actions">'+action("Cancelar","back")+action(reject?"Recusar":"Confirmar","decide",'data-id="'+esc(b.dataset.id)+'" data-status="'+(reject?"recusado":"confirmado")+'"',"primary")+'</div>';return;
    }
    if(a==="back"){await render(tab);return;}
    busy=true;b.disabled=true;status.textContent="";
    try{
      if(a==="deposit"){
        if(!document.querySelector("#finance-declare").checked)throw new Error("Confirme a declaração do depósito.");
        const amount=state.resumo.disponivel;
        if(!pendingDeposit||String(pendingDeposit.amount)!==String(amount))pendingDeposit={amount,key:crypto.randomUUID()};
        const result=await request({action:"deposit",amount,operation:pendingDeposit.key,declared:true});
        pendingDeposit=null;let msg="Depósito registrado. Aguardando confirmação.";
        try{await request({action:"discord",id:result.deposito.id});}catch(_){msg+=" Discord pendente; confira o histórico.";}
        await render("deposits");toast(msg);
      }else if(a==="represent"){
        if(!body.querySelector("#finance-represent-declare")?.checked)throw new Error("Confirme que o depósito original já foi realizado.");
        const id=b.dataset.id;
        if(!pendingRepresentations.has(id))pendingRepresentations.set(id,crypto.randomUUID());
        const result=await request({action:"represent",id,operation:pendingRepresentations.get(id),declared:true});
        pendingRepresentations.delete(id);
        let msg="Depósito reapresentado. Aguardando confirmação.";
        try{await request({action:"discord",id:result.deposito.id});}catch(_){msg+=" Discord pendente; confira o histórico.";}
        await render("deposits");toast(msg);
      }else if(a==="decide"){
        const result=await request({action:"decide",id:b.dataset.id,role:document.querySelector("#finance-role").value,status:b.dataset.status,reason:document.querySelector("#finance-reason")?.value||""});
        let msg="Decisão registrada.";try{await request({action:"discord",id:result.deposito.id});}catch(_){msg+=" Discord pendente; confira o canal.";}
        await render("direction");toast(msg);
      }else if(a==="discord"){
        await request({action:"discord",id:b.dataset.id});await render(tab,offset);toast("Discord atualizado.");
      }else if(a==="pdf"||a==="pdf-confirmed"){
        const blob=await request({action:"receipt",id:b.dataset.id,confirmed:a==="pdf-confirmed"},true);
        const url=URL.createObjectURL(blob),link=document.createElement("a");link.href=url;link.download=a==="pdf-confirmed"?"comprovante-de-deposito-confirmado.pdf":"comprovante-de-deposito.pdf";link.click();setTimeout(()=>URL.revokeObjectURL(url),60000);
      }
    }catch(e){status.textContent=e.message;}finally{busy=false;b.disabled=false;}
  });
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!overlay.hidden)close();});
})();

// Financial administration: roles are revalidated by the API for every request.
function adminHomeCards(){
  const financial=hpDirectionAccess?[["prices","dollar","Tabela de preços","Editar valores de itens e serviços"],["percentage","percent","Percentual de repasse","Alterar o percentual vigente"],["history","check","Histórico de alterações","Consultar registros administrativos"]].map(([view,icon,title,desc])=>`<button type="button" class="specialty-card" data-admin-open="${view}"><span class="specialty-card-icon">${categoryIcon(icon)}</span><span class="specialty-card-copy"><strong>${title}</strong><small>${desc}</small></span><span class="specialty-card-arrow" aria-hidden="true">→</span></button>`).join(""):"";
  return financial;
}
if(hpDirectionAccess){
  const overlay=document.createElement("div");
  overlay.className="finance-overlay hp-admin-overlay";overlay.hidden=true;
  overlay.innerHTML='<section class="finance-modal hp-admin-modal" role="dialog" aria-modal="true" aria-labelledby="hp-admin-title"><header class="finance-header"><div><h2 id="hp-admin-title">Painel Administrativo</h2><p>Hospital do Sul · Direção</p></div><button type="button" class="summary-close" data-admin-action="close" aria-label="Fechar">×</button></header><div class="finance-body hp-admin-body"></div><div class="finance-status" role="status"></div></section>';
  document.body.append(overlay);
  const body=overlay.querySelector(".finance-body"),status=overlay.querySelector(".finance-status"),title=overlay.querySelector("h2");
  let view="",snapshot=null,offset=0,busy=false,opener=null;
  const labels={prices:"Tabela de preços",percentage:"Percentual de repasse",history:"Histórico de alterações"};
  const esc=escapeHTML;
  const button=(label,action,primary=false,disabled=false)=>'<button type="button" class="finance-button '+(primary?"primary":"")+'" data-admin-action="'+action+'" '+(disabled?"disabled":"")+'>'+label+'</button>';
  function close(){if(busy)return;overlay.hidden=true;body.replaceChildren();status.textContent="";snapshot=null;opener?.focus();}
  async function run(fn){
    if(busy)return;busy=true;status.textContent="Aguarde…";body.querySelectorAll("button,input").forEach(e=>e.disabled=true);
    try{status.textContent=await fn()||"";}catch(e){status.textContent=e.message;}
    finally{busy=false;body.querySelectorAll("[data-admin-busy]").forEach(e=>e.disabled=e.dataset.adminBusy==="blocked");enableHistoryButtons();}
  }
  function editAllowed(){return snapshot.administracao_ativa&&!orderHasItems()&&!catalogLocked();}
  async function load(page=0){
    snapshot=await financialRequest({action:"catalog"});
    if(!snapshot.pode_administrar)throw new Error("Operação exclusiva da direção.");
    if(!orderHasItems()&&!catalogLocked()){applyCatalogSnapshot(snapshot);syncCatalogNotice();render();}
    title.textContent=labels[view];
    if(view==="history"){
      const h=await financialRequest({action:"admin_history",offset:page});offset=page;
      const names=new Map(snapshot.itens.map(i=>[i.codigo,i.nome]));
      body.innerHTML=(h.rows.length?h.rows.map(r=>`<div class="finance-card"><strong>${esc(r.tipo==="repasse"?"Percentual de repasse":names.get(r.item_codigo)||r.item_codigo)}</strong><div class="hp-admin-change">${esc(r.tipo==="repasse"?r.valor_anterior+"%":money(r.valor_anterior))} → <b>${esc(r.tipo==="repasse"?r.valor_novo+"%":money(r.valor_novo))}</b></div><div class="finance-muted">${esc(r.responsavel_nome)} · ${esc(r.responsavel_cargo)} · ${esc(new Date(r.registrado_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"}))}</div></div>`).join(""):'<p class="finance-muted">Nenhuma alteração registrada.</p>')+'<div class="finance-actions">'+(page>0?button("Anterior","previous"):"")+(h.more?button("Próxima","next"):"")+'</div>';return;
    }
    const allowed=editAllowed();
    const warning=!snapshot.administracao_ativa?"A administração financeira ainda não foi ativada.":!allowed?"Conclua ou limpe o pedido atual antes de alterar os valores.":"";
    const attr=' data-admin-busy="'+(allowed?"ready":"blocked")+'" '+(allowed?"":"disabled");
    const heading='<p class="finance-muted">Versão atual: '+esc(snapshot.versao)+'</p>'+(warning?'<p class="hp-admin-warning">'+esc(warning)+'</p>':"");
    if(view==="percentage"){
      body.innerHTML=heading+'<form class="hp-admin-form" novalidate><div class="finance-card"><div class="finance-muted">Percentual vigente</div><strong>'+snapshot.percentual_repasse+'%</strong></div><label>Novo percentual (%)<input name="percentage" type="number" min="1" max="99" step="1" required value="'+snapshot.percentual_repasse+'"'+attr+'></label><p class="finance-muted">O novo percentual será usado somente nas novas vendas. O lucro será calculado automaticamente pelo restante.</p><div class="finance-actions"><button class="finance-button primary" type="submit"'+attr+'>Salvar percentual</button></div></form>';
    }else{
      const groups=new Map();
      for(const item of snapshot.itens){const key=item.categoria+(item.grupo?" · "+item.grupo:"");if(!groups.has(key))groups.set(key,[]);groups.get(key).push(item);}
      body.innerHTML=heading+'<form class="hp-admin-form" novalidate>'+Array.from(groups,([group,items])=>'<details class="hp-admin-group"><summary>'+esc(data.find(c=>c.category===group)?.displayName||group)+'</summary>'+items.map(item=>`<label class="hp-admin-price"><span><b>${esc(item.nome)}</b>${item.aviso?' <span class="service-tag">'+esc(item.aviso)+'</span>':""}<small>Atual: ${money(item.preco)}</small></span><span class="hp-admin-money"><span>R$</span><input aria-label="Preço de ${esc(item.nome)}" name="${esc(item.codigo)}" type="number" min="0.01" max="9999999999.99" step="0.01" required value="${esc(item.preco)}"${attr}></span></label>`).join("")+'</details>').join("")+'<div class="finance-actions"><button class="finance-button primary" type="submit"'+attr+'>Salvar alterações</button></div></form>';
    }
  }
  function enableHistoryButtons(){body.querySelectorAll("[data-admin-action]").forEach(e=>e.disabled=false);}
  document.addEventListener("click",e=>{const b=e.target.closest("[data-admin-open]");if(!b||!overlay.hidden)return;opener=b;view=b.dataset.adminOpen;overlay.hidden=false;body.replaceChildren();title.textContent=labels[view];overlay.querySelector(".summary-close").focus();run(()=>load());});
  overlay.addEventListener("click",e=>{if(e.target===overlay){close();return;}const b=e.target.closest("[data-admin-action]");if(!b||busy)return;const a=b.dataset.adminAction;if(a==="close")close();if(a==="previous"||a==="next")run(()=>load(Math.max(0,offset+(a==="next"?50:-50)))).then(enableHistoryButtons);});
  overlay.addEventListener("submit",e=>{
    if(!e.target.matches(".hp-admin-form"))return;e.preventDefault();if(busy||!snapshot||!editAllowed())return;
    const form=e.target,prices={},changes=[];
    let percentage=null;
    if(view==="percentage"){
      const n=Number(form.elements.percentage.value);
      if(!Number.isInteger(n)||n<1||n>99){status.textContent="Informe um percentual inteiro de 1 a 99.";return;}
      if(n!==snapshot.percentual_repasse){percentage=n;changes.push(snapshot.percentual_repasse+"% → "+n+"%");}
    }else{
      for(const item of snapshot.itens){
        const input=form.elements[item.codigo],n=Number(input.value);
        if(!input.checkValidity()||!Number.isFinite(n)||n<=0||n>9999999999.99){status.textContent="Confira o preço de "+item.nome;input.closest("details").open=true;input.focus();return;}
        if(cents(n)!==cents(item.preco)){prices[item.codigo]=n.toFixed(2);changes.push(item.nome+": "+money(item.preco)+" → "+money(n));}
      }
    }
    if(!changes.length){status.textContent="Nenhuma alteração informada.";return;}
    if(!confirm("Confirma as alterações abaixo?\n\n"+changes.join("\n")+"\n\nOs registros anteriores permanecerão intactos."))return;
    run(async()=>{
      try{const r=await financialRequest({action:"admin_update",version:snapshot.versao,prices,percentage});await load();return r.alteracoes+" alteração(ões) salva(s).";}
      catch(err){await load().catch(()=>{});return err.message+" Confira os valores atuais e o histórico antes de tentar novamente.";}
    });
  });
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!overlay.hidden){e.preventDefault();close();}});
}
if(hpFinancialAccess){
  refreshCatalog();
  window.addEventListener("focus",()=>{if(!catalogLocked())void refreshCopyPendings();});
  setInterval(()=>{if(!catalogLocked()&&!document.hidden)void refreshCopyPendings();},60000);
  setInterval(()=>{if(!orderHasItems()&&!catalogLocked()&&!document.hidden&&!document.querySelector(".hp-admin-overlay:not([hidden])"))refreshCatalog();},60000);
}

// Direction-only review of abandoned RP consultations.
document.addEventListener("click",async e=>{
  if(!e.target.closest("[data-clinical-pending]")||hpDocumentPerms.gerenciar_provas!==true)return;
  const overlay=documentControlModal("Atendimentos clínicos pendentes","Sem atividade há pelo menos 24 horas",'<div data-pending-list></div><p role="status"></p>');
  const list=overlay.querySelector("[data-pending-list]"),status=overlay.querySelector("[role=status]");
  async function load(){
    const d=await (await documentControlRequest({action:"protocol_pending_list"})).json();
    list.innerHTML=d.rows.length?d.rows.map(r=>`<article class="finance-card"><b>${escapeHTML(r.nome_paciente)} | ${escapeHTML(r.id_paciente)}</b><p>${escapeHTML(clinicalProtocolNames[r.codigo]||r.codigo)} · ${escapeHTML(r.profissional_nome)}</p><small>Última atividade: ${escapeHTML(new Date(r.ultimo_sinal).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"}))}</small><div class="finance-actions"><button class="finance-button" data-pending-choice="manter" data-id="${escapeHTML(r.id)}">Manter</button><button class="finance-button" data-pending-choice="excluir" data-id="${escapeHTML(r.id)}">Autorizar exclusão</button></div></article>`).join(""):"Nenhum atendimento pendente de revisão.";
    hpApplyClinicalPending(d.total);status.textContent=d.total>d.rows.length?"Mais atendimentos serão exibidos após a revisão destes.":"";
  }
  list.addEventListener("click",async ev=>{
    const b=ev.target.closest("[data-pending-choice]");if(!b||b.disabled)return;
    const decision=b.dataset.pendingChoice;let reason=null;
    if(decision==="excluir"){reason=prompt("Motivo da exclusão do atendimento não concluído:");if(!reason?.trim()||!confirm("Excluir definitivamente apenas este atendimento não concluído?"))return;}
    list.querySelectorAll("button").forEach(x=>x.disabled=true);
    try{await documentControlRequest({action:"protocol_pending_decide",id:b.dataset.id,decision,reason});await load();}
    catch(err){status.textContent=err.message;}
    finally{list.querySelectorAll("button").forEach(x=>x.disabled=false);}
  });
  try{await load();}catch(err){status.textContent=err.message;}
});


// Temporary archive migration: never deletes existing messages or creates clinical records.
document.addEventListener("click", async event=>{
  if(!event.target.closest("[data-grouped-migration]")||!hpDirectionAccess||
    typeof HP_GROUPED_MIGRATION_AVAILABLE==="undefined"||!HP_GROUPED_MIGRATION_AVAILABLE)return;
  const overlay=documentControlModal("Migração de documentos","Conferência dos PDFs originais · Direção",
    '<p class="finance-muted">Conferir não publica. Registrar preserva o PDF original. Publicar cria ou atualiza o agrupamento, sem remover as mensagens antigas.</p><div class="finance-actions"><button type="button" class="finance-button" data-mig-all>Conferir todos</button></div><div role="status"></div><div data-mig-list></div>');
  const list=overlay.querySelector("[data-mig-list]"), status=overlay.querySelector("[role=status]");
  const all=overlay.querySelector("[data-mig-all]"), states=new Map();let busy=false;
  const dyllanOriginal="1587828684683878400";
  const labels={psicologia:"Psicologia",pediatria:"Pediatria",segunda_via:"Segunda via"};
  const rpc=async (action,fields={})=>(await documentControlRequest({action:"patient_grouped_migration_"+action,...fields})).json();
  function draw(){
    const button=(mid,op,label,primary=false)=>'<button type="button" class="finance-button'+(primary?' primary':'')+'" data-mig-op="'+op+'" data-mid="'+mid+'" '+(busy?"disabled":"")+'>'+label+'</button>';
    list.innerHTML=Array.from(states,([mid,x])=>'<article class="finance-card"><b>'+escapeHTML(labels[x.grupo]||x.grupo)+'</b><div class="finance-muted">'+escapeHTML(mid)+'</div>'+
      (x.doc?'<p><strong>'+escapeHTML(x.doc.patient)+' | '+escapeHTML(x.doc.patient_id)+'</strong> · '+escapeHTML(x.doc.kind)+'</p><p class="finance-muted">'+escapeHTML(x.doc.doctor)+' · '+escapeHTML(x.doc.file)+'</p>':"")+
      (x.error?'<p role="alert">'+escapeHTML(x.error)+'</p>':"")+
      (x.message?'<p role="status">'+escapeHTML(x.message)+'</p>':"")+
      (x.confirm?'<p>'+ (x.confirm==="register"?'Confirma que o PDF histórico corresponde a este paciente?':x.confirm==="repair"?'Republicar somente em Obstetrícia? O PDF original e a mensagem de segunda via permanecerão intactos. A publicação antiga será removida manualmente após conferência.':'Confirma a publicação agrupada? A mensagem antiga continuará intacta.')+'</p><div class="finance-actions">'+
        button(mid,"cancel","Voltar")+button(mid,"confirm-"+x.confirm,x.confirm==="register"?"Confirmar registro":x.confirm==="repair"?"Confirmar republicação":"Confirmar publicação",true)+'</div>':
        '<div class="finance-actions">'+button(mid,"inspect","Conferir")+
        (mid===dyllanOriginal?(x.doc&&x.match&&!x.repairDone&&!x.uncertain?button(mid,"repair","Republicar em Obstetrícia",true):"")+(x.repairDone?'<span>✓ Republicado</span>':""):
        (x.doc&&x.match&&!x.job?button(mid,"register","Registrar PDF"):"")+
        (x.job&&!x.published&&!x.uncertain?button(mid,"publish","Publicar agrupamento",true):""))+
        (x.published?'<span>✓ Publicado</span>':x.job?'<span>✓ PDF preservado</span>':"")+'</div>')+'</article>').join("");
    all.disabled=busy;
  }
  async function inspect(mid,x){
    x.confirm=null;
    try{const r=await rpc("inspect",{mensagem:mid});x.doc=r.documento;x.match=!!r.referencia;
      x.error=r.conferencia_necessaria?"Sem vínculo confirmado. Não será publicado.":"";if(!x.job)x.message="";}
    catch(err){x.error=err.message;x.doc=null;x.match=false;}
  }
  async function run(task,x){
    if(busy)return;busy=true;draw();
    try{await task();}catch(err){if(x){x.error=err.message;x.message="";}status.textContent=err.message;}
    finally{busy=false;draw();}
  }
  all.addEventListener("click",()=>run(async()=>{
    for(const [mid,x] of states){if(!overlay.isConnected)break;
      status.textContent="Conferindo "+mid+"…";await inspect(mid,x);draw();}
    status.textContent="Conferência terminada. Confira os registros antes de publicar.";
  }));
  list.addEventListener("click",e=>{
    const b=e.target.closest("[data-mig-op]");if(!b||busy)return;
    const mid=b.dataset.mid,op=b.dataset.migOp,x=states.get(mid);if(!x)return;
    if(op==="cancel"){x.confirm=null;draw();return;}
    if((op==="register"&&mid!==dyllanOriginal&&x.doc&&x.match&&!x.job)||(op==="publish"&&mid!==dyllanOriginal&&x.job&&!x.published&&!x.uncertain)||(op==="repair"&&mid===dyllanOriginal&&x.doc&&x.match&&!x.repairDone&&!x.uncertain)){
      for(const state of states.values())state.confirm=null;
      x.confirm=op;draw();return;
    }
    if(op==="inspect"){run(()=>inspect(mid,x),x);return;}
    if(op==="confirm-repair"&&mid===dyllanOriginal&&x.confirm==="repair"&&x.doc&&x.match&&!x.repairDone&&!x.uncertain){
      x.confirm=null;x.error="";x.message="Republicando em Obstetrícia…";
      run(async()=>{
        try{
          const r=await rpc("repair_dyllan",{conferido:true});
          x.repairDone=r.ok===true;x.uncertain=!x.repairDone&&r.retryable!==true;
          x.error=x.repairDone?"":r.message;x.message=x.repairDone?r.message:"";status.textContent=r.message;
        }catch(err){x.uncertain=true;throw new Error("Atualização não confirmada. Confira antes de tentar novamente. "+err.message);}
      },x);return;
    }
    if(op==="confirm-register"&&mid!==dyllanOriginal&&x.confirm==="register"&&x.doc&&x.match&&!x.job){
      x.confirm=null;x.error="";x.message="Registrando o PDF original…";
      run(async()=>{
        const r=await rpc("register",{mensagem:mid,sha256:x.doc.sha256,conferido:true});
        if(!r.registro?.id)throw new Error("Registro não confirmado. Confira antes de tentar novamente.");
        x.job=r.registro.id;x.message=r.message;status.textContent=r.message;
      },x);return;
    }
    if(op==="confirm-publish"&&mid!==dyllanOriginal&&x.confirm==="publish"&&x.job&&!x.published&&!x.uncertain){
      x.confirm=null;x.error="";x.message="Publicando agrupamento…";
      run(async()=>{
        try{
          const r=await rpc("publish",{envio:x.job,conferido:true});
          x.published=r.ok===true;x.uncertain=!x.published&&r.retryable!==true;
          x.error=x.published?"":r.message;x.message=x.published?r.message:"";status.textContent=r.message;
        }catch(err){x.uncertain=true;throw new Error("Publicação não confirmada. Verifique o Discord e a Direção antes de tentar novamente. "+err.message);}
      },x);
    }
  });
  try{const r=await rpc("list");for(const row of r.mensagens)states.set(row.id,{grupo:row.grupo});draw();}
  catch(err){status.textContent=err.message;all.disabled=true;}
});

// Discord infrastructure: a director-only encrypted preparation, never live routing.
document.addEventListener("click",async e=>{
  if(!e.target.closest("[data-discord-config]")||typeof HP_DISCORD_CONFIG_AVAILABLE==="undefined"||!HP_DISCORD_CONFIG_AVAILABLE)return;
  const overlay=documentControlModal("Configuração do Discord","Exclusivo do Diretor",'<div data-discord-config-body></div><p role="status" data-discord-config-status></p>');
  const body=overlay.querySelector("[data-discord-config-body]"),status=overlay.querySelector("[data-discord-config-status]");
  const req=async (action,extra={})=>(await documentControlRequest({action:"discord_config_"+action,...extra})).json();
  const esc=v=>escapeHTML(String(v??""));
  let model=null,scope="current",busy=false,dirty=false,opened=new Set();
  const activeChecks=new Map();
  function input(label,key,value,type="text",placeholder=""){
    return '<label class="hp-discord-field">'+esc(label)+'<input type="'+type+'" data-config-key="'+esc(key)+'" value="'+esc(value)+'" placeholder="'+esc(placeholder)+'" autocomplete="'+(type==="password"?"new-password":"off")+'" spellcheck="false"></label>';
  }
  function section(key,title,content){
    return '<details class="finance-card hp-discord-section" data-section="'+key+'" '+(opened.has(key)?"open":"")+'><summary><strong>'+esc(title)+'</strong></summary><div class="hp-discord-fields">'+content+'</div></details>';
  }
  function draw(){
    if(!overlay.isConnected||!model)return;
    const c=model.current,d=model.draft,prep=scope==="draft";
    const sections=[...new Set(c.channels.map(x=>x.section))];
    const controls='<div class="finance-actions hp-discord-tabs"><button type="button" class="finance-button '+(!prep?"primary":"")+'" data-config-tab="current">Configuração atual</button><button type="button" class="finance-button '+(prep?"primary":"")+'" data-config-tab="draft">Preparar novo servidor</button></div>';
    let roles=c.roles.map(r=>prep?input(r.name,"role."+r.key,d.roles[r.key]||""):'<div class="hp-discord-row"><span>'+esc(r.name)+'</span><span>'+esc(r.id||"Não configurado")+(r.consistent?"":' <small>Conferir vínculo</small>')+'</span></div>').join("");
    let channels=sections.map((group,i)=>section("channels"+i,group,c.channels.filter(r=>r.section===group).map(r=>{
      const q=d.channels[r.key],v=activeChecks.get(r.key);
      return '<div class="hp-discord-destination"><strong>'+esc(r.name)+'</strong>'+
        (prep?input("ID do canal","channel."+r.key,q.id)+input("Webhook","webhook."+r.key,"","password",q.has_webhook?"▫▫▫▫▫ — salvo; preencher para substituir":"URL do webhook do Discord")+(q.has_webhook?'<label class="hp-discord-remove"><input type="checkbox" data-config-clear="'+r.key+'"> Remover webhook deste rascunho</label>':""):'<p class="finance-muted">Canal: '+esc(v?.id||r.id||"Conferir para localizar")+'</p><p class="finance-muted">Webhook '+(r.configured?"configurado":"não configurado")+'</p>')+
        '<div class="finance-actions"><button type="button" class="finance-button" data-config-check="'+r.key+'">Verificar webhook</button><span class="finance-muted">'+(prep?(q.verified?"✓ Verificado":"Não verificado"):(v?"✓ Verificado":""))+'</span></div></div>';
    }).join(""))).join("");
    body.innerHTML=controls+
      '<div class="finance-card"><strong>'+(prep?"Configuração em preparação":"Servidor em uso")+'</strong><p class="finance-muted">'+(prep?"Salvar o rascunho não altera o servidor atual. A ativação será liberada após a integração dos vínculos.":esc(c.guild_id))+'</p></div>'+
      (prep&&!model.key_ready?'<p role="alert">Configure a chave de proteção no Vercel para salvar.</p>':"")+
      section("server","Servidor e autenticação",prep?input("Nome do servidor","server_name",d.server_name)+input("ID do servidor","guild_id",d.guild_id)+'<p class="finance-muted">A aplicação OAuth atual será reutilizada.</p>':'<p>ID do servidor: '+esc(c.guild_id)+'</p><p>Aplicação OAuth: '+esc(c.client_id)+'</p><p class="finance-muted">'+esc(c.redirect)+'</p>')+
      section("roles","Cargos e permissões",roles)+channels+
      section("emojis","Identidade visual e emojis",prep?input("Logo HP","emoji.hp",d.emojis.hp)+input("Logo Aeromédico","emoji.aero",d.emojis.aero):'<p>Logo HP: '+esc(c.emojis.hp||"Não configurado")+'</p><p>Logo Aeromédico: '+esc(c.emojis.aero||"Não configurado")+'</p>')+
      section("history","Histórico de configurações",model.history.map(h=>'<p class="finance-muted">'+esc(new Date(h.registrado_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"}))+' · '+esc(h.evento==="salvar"?"Rascunho salvo":"Webhook verificado")+' · v'+esc(h.versao)+'</p>').join("")||'<p class="finance-muted">Nenhuma alteração registrada.</p>')+
      (prep?'<div class="finance-actions"><button type="button" class="finance-button primary" data-config-save '+(!model.key_ready?"disabled":"")+'>Salvar rascunho</button></div>':"");
    body.querySelectorAll("[data-section]").forEach(el=>el.addEventListener("toggle",()=>{if(el.open)opened.add(el.dataset.section);else opened.delete(el.dataset.section);}));
    if(busy)body.querySelectorAll("button,input").forEach(el=>el.disabled=true);
  }
  async function run(fn){
    if(busy)return;
    busy=true;
    const disabled=new Map([...body.querySelectorAll("button,input")].map(x=>[x,x.disabled]));
    disabled.forEach((_,x)=>x.disabled=true);
    status.textContent="Aguarde…";
    try{await fn();}catch(error){status.textContent=error.message||"Não foi possível concluir.";}
    finally{busy=false;disabled.forEach((v,x)=>x.disabled=v);if(model&&!model.key_ready&&body.querySelector("[data-config-save]"))body.querySelector("[data-config-save]").disabled=true;}
  }
  body.addEventListener("input",()=>{if(scope==="draft")dirty=true;});
  body.addEventListener("click",ev=>{
    const b=ev.target.closest("button");if(!b||busy)return;
    if(b.dataset.configTab){
      if(dirty){status.textContent="Salve o rascunho antes de mudar de seção.";return;}
      scope=b.dataset.configTab;status.textContent="";draw();return;
    }
    if(b.hasAttribute("data-config-save")){
      const patch={roles:{},channels:{},emojis:{}};
      for(const f of body.querySelectorAll("[data-config-key]")){
        const [kind,key]=f.dataset.configKey.split("."),v=f.value.trim();
        if(kind==="role")patch.roles[key]=v;
        else if(kind==="emoji")patch.emojis[key]=v;
        else if(kind==="channel"||kind==="webhook"){patch.channels[key]??={};if(kind==="channel")patch.channels[key].id=v;else if(v)patch.channels[key].webhook=v;}
        else patch[kind]=v;
      }
      for(const f of body.querySelectorAll("[data-config-clear]:checked"))patch.channels[f.dataset.configClear].clear_webhook=true;
      run(async()=>{
        const r=await req("save",{version:model.version,patch});model.version=r.version;model.draft=r.draft;dirty=false;
        model=await req("get");status.textContent="Rascunho salvo. O servidor atual permanece inalterado.";draw();
        body.querySelectorAll("button,input").forEach(el=>{if(!el.hasAttribute("data-config-save")||model.key_ready)el.disabled=false;});
      });return;
    }
    if(b.dataset.configCheck){
      if(dirty){status.textContent="Salve o rascunho antes de verificar.";return;}
      const key=b.dataset.configCheck;
      run(async()=>{
        const r=await req("check",{scope,key,version:model.version});
        if(scope==="draft"){model.version=r.version;model.draft=r.draft;}else activeChecks.set(key,r);
        status.textContent="Webhook confirmado sem publicação.";draw();
        body.querySelectorAll("button,input").forEach(el=>{if(!el.hasAttribute("data-config-save")||model.key_ready)el.disabled=false;});
      });
    }
  });
  try{model=await req("get");draw();}catch(error){status.textContent=error.message;}
});

/* Protected director-only course publication migration. No native confirm dialogs. */
document.addEventListener("click",async e=>{
  if(!e.target.closest("[data-course-grouped-admin]")||typeof HP_COURSE_GROUPED_MIGRATION_AVAILABLE==="undefined"||!HP_COURSE_GROUPED_MIGRATION_AVAILABLE)return;
  const overlay=documentControlModal("Publicações de cursos","Exclusivo do Diretor",
    '<div data-course-grouped-summary></div><p role="status" aria-live="polite"></p><div data-course-grouped-confirm></div><div data-course-grouped-list></div>');
  const summary=overlay.querySelector("[data-course-grouped-summary]"),status=overlay.querySelector("[role=status]"),
    confirmation=overlay.querySelector("[data-course-grouped-confirm]"),list=overlay.querySelector("[data-course-grouped-list]");
  const rpc=async(op,extra={})=>(await documentControlRequest({action:"course_grouped_migration_"+op,...extra})).json();
  let busy=false,data=null,confirm=null,cleanup=null;const checked=new Map();
  const esc=escapeHTML;
  const button=(op,label,id="",disabled=false)=>'<button type="button" class="finance-button'+(op==="cleanup"?" hp-course-cleanup-danger":"")+'" data-cg-op="'+op+'" data-cg-id="'+esc(id)+'" '+(busy||disabled?"disabled":"")+'>'+esc(label)+'</button>';
  const labels={individual:"Publicações individuais",migracao:"Migração em andamento",agrupado:"Agrupamento ativo"};
  function draw(){
    if(!overlay.isConnected||!data)return;
    const done=data.solicitacoes.filter(x=>x.confirmado&&!x.incerto).length,locked=data.solicitacoes.some(x=>x.reserva_estado||x.incerto);
    const validated=data.solicitacoes.every(x=>checked.get(x.id)===x.revisao);
    summary.innerHTML='<div class="finance-card"><strong>'+esc(labels[data.modo]||data.modo)+'</strong><p>'+done+' / '+data.total+' solicitações confirmadas · '+data.funcionarios+' funcionários</p><div class="finance-actions">'+button("refresh","Atualizar")+
      (data.modo==="individual"?button("check","Conferir todas")+button("start","Iniciar migração","",!validated):data.modo==="migracao"?button("all","Publicar pendentes","",locked||done===data.total)+button("finish","Concluir migração","",locked||done!==data.total):"")+'</div></div>';
    if(data.modo==="agrupado"&&cleanup){
      const finished=cleanup.restantes===0;
      summary.innerHTML+='<div class="finance-card"><strong>Limpeza de publicações antigas</strong>'+
        '<p>'+cleanup.total+' mensagens antigas · '+cleanup.excluidas+' excluídas · '+cleanup.ausentes+' já ausentes · '+cleanup.restantes+' restantes</p>'+
        '<progress style="width:100%" max="'+cleanup.total+'" value="'+(cleanup.excluidas+cleanup.ausentes)+'" aria-label="Limpeza de mensagens antigas"></progress>'+
        '<div class="finance-actions">'+(finished?'✓ Limpeza concluída':cleanup.espera>0?'Aguarde '+cleanup.espera+' segundos e atualize.':button("cleanup","Limpar mensagens antigas"))+'</div></div>';
    }
    const groups=new Map();for(const x of data.solicitacoes){if(!groups.has(x.funcionario_discord_id))groups.set(x.funcionario_discord_id,[]);groups.get(x.funcionario_discord_id).push(x);}
    list.innerHTML=Array.from(groups.values(),rows=>{
      const latest=rows[rows.length-1],c=rows.filter(x=>x.confirmado&&!x.incerto).length;
      return '<article class="finance-card"><strong>'+esc(latest.nome)+' | '+esc(latest.cidade)+'</strong><p class="finance-muted">'+c+' / '+rows.length+' confirmadas</p>'+
      rows.map(x=>'<div class="finance-card"><b>'+esc(x.curso)+'</b><p>'+esc(x.situacao)+'</p>'+
        (x.agrupada?'<a target="_blank" rel="noopener noreferrer" href="https://discord.com/channels/1438686157268451420/1560380190507663360/'+esc(x.agrupada)+'">Consultar agrupamento</a>':'')+
        '<div class="finance-actions">'+(x.confirmado&&!x.incerto?'✓ Publicado':
        x.reserva_solicitacao===x.id&&x.reserva_estado==="reservado"?button("release","Conferir reserva",x.id):
        x.reserva_solicitacao===x.id&&["enviando","incerto"].includes(x.reserva_estado)?button("reconcile","Conferir entrega",x.id):
        x.incerto||x.reserva_estado?"Aguardando conferência":
        data.modo==="migracao"?button("publish","Publicar agrupamento",x.id):data.modo==="agrupado"&&x.regularizacao_importada?button("regularize_publish","Atualizar agrupamento",x.id):data.modo==="agrupado"&&x.cancelamento_automatico?button("expiry_publish","Atualizar agrupamento",x.id):"Pendente")+'</div></div>').join("")+'</article>';
    }).join("");
  }
  const prompts={expiry_publish:"Atualizar somente a mensagem existente com o cancelamento automático por prazo de sete dias?",regularize_publish:"Atualizar somente o agrupamento existente com o reconhecimento do certificado original? Nenhum novo certificado será emitido.",cleanup:"Excluir somente as mensagens individuais antigas ainda registradas? A exclusão é permanente. As mensagens agrupadas, solicitações, certificados e históricos serão preservados.",start:"Iniciar migração? Novos registros continuarão sendo salvos; seus comunicados aguardam o novo agrupamento.",all:"Publicar as solicitações pendentes em ordem cronológica? Nenhuma mensagem antiga será excluída.",finish:"Ativar o agrupamento definitivo? Confira as publicações no Discord antes de confirmar.",publish:"Publicar esta solicitação no agrupamento? O registro original será preservado.",reconcile:"Informe o ID ou link da mensagem agrupada encontrada no Discord. Nenhum novo envio será realizado.",release:"Liberar somente uma reserva anterior ao envio? Reservas que já possam ter enviado uma mensagem permanecem bloqueadas."};
  async function load(){
    data=await rpc("list");cleanup=null;
    if(data.modo==="agrupado"){
      try{cleanup=await rpc("cleanup_list");}
      catch(_){status.textContent="Controle de limpeza indisponível. Consulte o estado antes de continuar.";}
    }
    draw();
  }
  function ask(op,id){
    confirm={op,id};const row=data.solicitacoes.find(x=>x.id===id);
    confirmation.innerHTML='<div class="finance-card"><p>'+esc(prompts[op])+'</p>'+
      (op==="reconcile"?'<label>Mensagem agrupada<input data-cg-message type="text" value="'+esc(row?.agrupada||"")+'" autocomplete="off"></label>':"")+
      '<div class="finance-actions">'+button("back","Voltar")+button("confirm","Confirmar")+'</div></div>';
  }
  overlay.addEventListener("click",async ev=>{
    const b=ev.target.closest("[data-cg-op]");if(!b||busy)return;
    const op=b.dataset.cgOp,id=b.dataset.cgId;
    if(op==="back"){confirm=null;confirmation.innerHTML="";return;}
    if(prompts[op]){ask(op,id);return;}
    if(op!=="refresh"&&op!=="confirm"&&op!=="check")return;
    const choice=confirm;
    let mid=confirmation.querySelector("[data-cg-message]")?.value.trim();
    if(choice?.op==="reconcile"){
      const match=mid?.match(/^https:\/\/discord\.com\/channels\/1438686157268451420\/1560380190507663360\/([1-9][0-9]{16,19})$/);
      if(match)mid=match[1];
      if(!/^[1-9][0-9]{16,19}$/.test(mid||"")){status.textContent="Informe o ID ou link correto da mensagem agrupada.";return;}
    }
    if(op==="confirm"&&!choice)return;
    busy=true;confirm=null;confirmation.innerHTML="";draw();
    try{
      if(op==="refresh"){await load();return;}
      if(op==="check"){
        checked.clear();const target=data.solicitacoes;
        for(let i=0;i<target.length;i++){
          if(!overlay.isConnected)break;
          status.textContent="Conferindo "+(i+1)+" de "+target.length+"...";
          const result=await rpc("check",{id:target[i].id});
          if(!result.ok||result.id!==target[i].id||result.historico_identificado!==true){
            status.textContent="Histórico exige conferência: "+target[i].nome+" · "+target[i].curso;break;
          }
          checked.set(result.id,result.revisao);
          if(i===target.length-1)status.textContent="Todos os históricos conferidos. Nenhuma publicação realizada.";
        }
        await load();return;
      }

      if(choice.op==="cleanup"){
        const target=cleanup?.restantes||0;
        for(let i=0;i<target;i++){
          if(!overlay.isConnected)break;
          status.textContent="Conferindo e limpando "+(i+1)+" de "+target+"...";
          const result=await rpc("cleanup_step",{conferido:true});
          if(!result.ok){status.textContent=result.message||"Limpeza interrompida. Atualize antes de continuar.";break;}
          await load();
          if(result.concluido||cleanup?.restantes===0){status.textContent="Limpeza concluída. Confira o Discord.";break;}
          if(!cleanup||cleanup.espera>0)break;
        }
      }else if(choice.op==="all"){
        const target=data.solicitacoes.filter(x=>!x.confirmado&&!x.incerto&&!x.reserva_estado);
        for(let i=0;i<target.length;i++){
          if(!overlay.isConnected)break;
          status.textContent="Publicando "+(i+1)+" de "+target.length+"...";
          const result=await rpc("publish",{id:target[i].id,conferido:true});
          if(!result.ok){status.textContent=result.message||"Publicação aguardando conferência.";break;}
          await load();
          if(i===target.length-1)status.textContent="Publicações concluídas. Confira o Discord.";
        }
      }else{
        let extra={conferido:true};
        if(choice.id)extra.id=choice.id;
        if(choice.op==="reconcile")extra.mensagem=mid;
        const result=await rpc(choice.op,extra);status.textContent=result.message||"Operação concluída.";
      }
      if(overlay.isConnected)await load();
    }catch(err){status.textContent=err.message;try{if(overlay.isConnected)await load();}catch(_){}}
    finally{busy=false;draw();}
  });
  try{await load();}catch(err){status.textContent=err.message;}
});
