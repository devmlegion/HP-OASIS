const data = [
  { category: "Itens de Cura", icon: "bandage", items: [
    ["Bandagem", 410], ["Atadura", 530], ["Kit Médico", 1170]
  ]},
  { category: "Medicamentos", icon: "pill", items: [
    ["Sinkaulmy", 470], ["Analgésico", 585], ["Ritmoneury", 530], ["Antialérgico", 585]
  ]},
  { category: "Itens Médicos", icon: "clipboard", items: [
    ["Relógio HP", 7500],
    /* HP_ADMIN_ITEMS_BEGIN */
    ["Teste de Gravidez", 500],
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
    ]},
    { title: "Obstetrícia", icon: "pregnant", items: [
      ["Consulta ( Obstetra )", 10000], ["Pré-Natal", 5000], ["Teste Beta HCG ( gravidez )", 10000],
      ["Parto Normal", 50000], ["Parto Cesárea", 40000], ["Parto Fora do Hospital", 65000]
    ]},
    { title: "Pediatria", icon: "baby", items: [
      ["Consulta ( Pediatra )", 10000], ["Carteira de Vacinação", 10000], ["Vacina (cada)", 1500]
    ]}
  ]},
  { category: "Documentos HP", icon: "fileText", access: "Apenas médicos", items: [
    ["2ª Via Laudo de Nascimento", 30000],
    ["2ª Via Laudo Psicológico – Jovem Aprendiz", 40000],
    ["2ª Via Laudo Psicológico – Adoção", 60000],
    ["2ª Via Carteira de Vacinação", 40000]
  ]}
  /* HP_ADMIN_END */
];

const hpCourses = typeof HP_COURSES === "undefined" ? [] : HP_COURSES;
if (hpCourses.length) data.push({category:"Formação e Certificação",icon:"graduationCap",access:"APENAS INSTRUTORES",courses:hpCourses,items:[]});
const quantities = {};
let financeSaleBusy = false;
const catalog = document.getElementById("catalog");
const categorySidebar = document.getElementById("categorySidebar");
const categoryWorkspace = document.getElementById("categoryWorkspace");
const totalElement = document.getElementById("total");
const summaryOverlay = document.getElementById("summaryOverlay");
const discountInput = document.getElementById("discountPercent");
const themeToggle = document.getElementById("themeToggle");

let selectedCategoryIndex = 0;
let selectedSpecialtyIndex = null;

const money = value => Number(value).toLocaleString("pt-BR", {
  style: "currency", currency: "BRL", minimumFractionDigits: 2
});

const escapeHTML = value => String(value).replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[c]);

function allItems() {
  return data.flatMap(category => {
    const groups = category.groups || [{ items: category.items || [] }];
    return groups.flatMap(group => group.items.map(([name, price, tag]) => ({
      name, price, tag, category: category.category, group: group.title || null
    })));
  });
}

function quantityOf(name) {
  return quantities[name] || 0;
}

function changeQuantity(name, amount) {
  if (financeSaleBusy) return;
  quantities[name] = Math.max(0, quantityOf(name) + amount);
  render();
}

function clearAll() {
  if (financeSaleBusy) return;
  Object.keys(quantities).forEach(name => quantities[name] = 0);
  discountInput.value = "30";
  render();
}

function updateTotal() {
  const total = allItems().reduce((sum, item) => sum + item.price * quantityOf(item.name), 0);
  totalElement.textContent = money(total);
}

function categoryIcon(type) {
  const paths = {
    bandage: '<rect x="3" y="7" width="18" height="10" rx="2.5"/><path d="M7 7v10M17 7v10"/><rect x="9" y="9" width="6" height="6" rx=".7"/><path d="M10.5 10.5h.01M13.5 10.5h.01M10.5 13.5h.01M13.5 13.5h.01"/>',
    pill: '<path d="M10.5 20.5a5 5 0 0 1-7.07-7.07l7.07-7.07a5 5 0 0 1 7.07 7.07L10.5 20.5Z"/><path d="m8 10 6 6"/>',
    stethoscope: '<path d="M6 3v6a6 6 0 0 0 12 0V3M4 3h4M16 3h4M12 15v2a4 4 0 0 0 8 0v-1"/><circle cx="20" cy="14" r="1.5"/>',
    clipboard: '<rect x="5" y="4" width="14" height="18" rx="2"/><rect x="9" y="2" width="6" height="4" rx="1"/><path d="M9 11h6M9 15h6M9 19h3"/>',
    microscope: '<path d="m6 18 6-6M9 5l4-3 3 4-4 3zM13 9l3 3M5 21h14M8 18a6 6 0 0 0 11-3v-1M17 14h3"/>',
    brain: '<path d="M12 18V5a3 3 0 0 0-5.8-1A4 4 0 0 0 4 11a4 4 0 0 0 3 7h5ZM12 18V5a3 3 0 0 1 5.8-1A4 4 0 0 1 20 11a4 4 0 0 1-3 7h-5Z"/>',
    pregnant: '<circle cx="13" cy="4.5" r="2"/><path d="M11 8c-2 2-2 5-1 7l-2 6M12 9c4 0 6 3 6 6 0 2-1 4-3 5M11 12c2 1 5 1 7 0M10 15c2 2 5 2 8 1M8 21h9"/>',
    baby: '<path d="M9 5a3 3 0 0 1 6 0M7 9a5 5 0 0 0-2 4v2a7 7 0 0 0 14 0v-2a5 5 0 0 0-2-4M9 14h.01M15 14h.01M10 18c1.2 1 2.8 1 4 0M7 9l-2-2M17 9l2-2"/>',
    graduationCap: '<path d="M2 10l10-5 10 5-10 5-10-5z"/><path d="M6 12v5c3.5 3 8.5 3 12 0v-5M22 10v7"/>',
    helicopter: '<path d="M4 4h16M12 4v5M8 9h6a6 6 0 0 1 6 6H9a5 5 0 0 1-5-5v-1h4ZM4 10 1 8v5l5 1M14 9v6M8 15l-1 4m9-4 1 4M5 19h14"/>',
    ambulance: '<path d="M2 5h13v12H2zM15 9h4l3 4v4h-7M6 8v6M3 11h6M16 10v3h5"/><circle cx="6" cy="18" r="2"/><circle cx="18" cy="18" r="2"/>',
    fileText: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8"/>'
  };
  return `<svg class="category-icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${paths[type] || paths.stethoscope}</svg>`;
}

function renderSidebar() {
  categorySidebar.innerHTML = data.map((category, index) => {
    const count = category.groups
      ? category.groups.reduce((sum, group) => sum + group.items.length, 0)
      : (category.items || []).length;
    return `<button type="button" class="category-nav-item ${index === selectedCategoryIndex ? "active" : ""}"
      data-category-index="${index}" aria-current="${index === selectedCategoryIndex ? "page" : "false"}">
      <span class="category-nav-icon">${categoryIcon(category.icon)}</span>
      <span class="category-nav-copy"><span class="category-nav-name">${escapeHTML(category.category)}</span>
      <span class="category-nav-meta">${category.courses ? `Apenas instrutores · ${category.courses.length} ${category.courses.length === 1 ? "curso" : "cursos"}` : `${category.access ? `${escapeHTML(category.access)} · ` : ""}${count} itens`}</span></span>
      <span class="category-nav-arrow" aria-hidden="true">›</span>
    </button>`;
  }).join("");
}

function renderItem([name, price, tag]) {
  const quantity = quantityOf(name);
  const safeName = escapeHTML(name);
  return `<article class="service ${quantity > 0 ? "selected" : ""}">
    <div class="service-info">
      <div class="service-name">${safeName}${tag ? ` <span class="service-tag">${escapeHTML(tag)}</span>` : ""}</div>
      <div class="service-price">${money(price)} <span>/ unidade</span></div>
      <div class="service-subtotal">Subtotal: <strong>${money(price * quantity)}</strong></div>
    </div>
    ${quantity === 0
      ? `<button type="button" class="add-btn" data-action="increase" data-name="${safeName}" aria-label="Adicionar ${safeName}">+</button>`
      : `<div class="quantity-control" aria-label="Quantidade de ${safeName}">
          <button type="button" data-action="decrease" data-name="${safeName}" aria-label="Diminuir ${safeName}">−</button>
          <span class="quantity" aria-live="polite">${quantity}</span>
          <button type="button" data-action="increase" data-name="${safeName}" aria-label="Adicionar ${safeName}">+</button>
        </div>`}
  </article>`;
}

function renderWorkspace() {
  const category = data[selectedCategoryIndex];
  if (!category) return;
  if (category.courses) {
    categoryWorkspace.innerHTML = `<div class="workspace-heading"><div><h1>${categoryIcon(category.icon)}${escapeHTML(category.category)}</h1><small class="category-access">APENAS INSTRUTORES</small></div><span class="workspace-count">${category.courses.length} curso(s)</span></div><div class="specialty-grid">${category.courses.map(trainingCourseCard).join("")}</div>`;
    return;
  }

  const count = category.groups
    ? category.groups.reduce((sum, group) => sum + group.items.length, 0)
    : (category.items || []).length;

  if (category.groups && selectedSpecialtyIndex === null) {
    categoryWorkspace.innerHTML = `
      <div class="workspace-heading">
        <div><span class="workspace-eyebrow">CATÁLOGO HOSPITALAR</span>
          <h1>${categoryIcon(category.icon)}${escapeHTML(category.category)}</h1>
          <p>Selecione uma especialidade para visualizar os serviços disponíveis.</p></div>
        <span class="workspace-count">${category.groups.length} especialidades</span>
      </div>
      <div class="specialty-grid">${category.groups.map((group, index) => `
        <button type="button" class="specialty-card" data-specialty-index="${index}">
          <span class="specialty-card-icon">${categoryIcon(group.icon)}</span>
          <span class="specialty-card-copy"><strong>${escapeHTML(group.title)}</strong><small>${group.items.length} serviços disponíveis</small></span>
          <span class="specialty-card-arrow" aria-hidden="true">→</span>
        </button>`).join("")}</div>`;
    return;
  }

  if (category.groups) {
    const group = category.groups[selectedSpecialtyIndex];
    if (!group) {
      selectedSpecialtyIndex = null;
      renderWorkspace();
      return;
    }
    categoryWorkspace.innerHTML = `
      <div class="workspace-heading">
        <div><button type="button" class="workspace-back" data-action="back-specialties">← Todas as especialidades</button>
          <span class="workspace-eyebrow">${escapeHTML(category.category)}</span>
          <h1>${categoryIcon(group.icon)}${escapeHTML(group.title)}</h1>
          <p>Selecione os serviços e ajuste as quantidades desejadas.</p></div>
        <span class="workspace-count">${group.items.length} serviços</span>
      </div>
      <div class="services-grid">${group.items.map(renderItem).join("")}</div>`;
    return;
  }

  categoryWorkspace.innerHTML = `
    <div class="workspace-heading">
      <div><span class="workspace-eyebrow">CATÁLOGO HOSPITALAR</span>
        <h1>${categoryIcon(category.icon)}${escapeHTML(category.category)}</h1>
        <p>${category.access ? `${escapeHTML(category.access)} · ` : ""}Selecione os itens e ajuste as quantidades desejadas.</p></div>
      <span class="workspace-count">${count} itens</span>
    </div>
    <div class="services-grid">${(category.items || []).map(renderItem).join("")}</div>`;
}

function renderMobileCatalog() {
  categorySidebar.hidden = true;
  categoryWorkspace.classList.add("mobile-catalog");
  categoryWorkspace.innerHTML = data.map((category, index) => {
    let itemsHTML;
    if (category.courses) {
      itemsHTML=category.courses.map(trainingCourseCard).join("");
    } else if (category.groups) {
      itemsHTML = category.groups.map(group => `
        <div class="specialty-group">
          <h3 class="specialty-title">${categoryIcon(group.icon)}<span>${escapeHTML(group.title)}</span></h3>
          ${group.items.map(renderItem).join("")}
        </div>`).join("");
    } else {
      itemsHTML = (category.items || []).map(renderItem).join("");
    }
    const itemCount = category.groups
      ? category.groups.reduce((sum, group) => sum + group.items.length, 0)
      : (category.items || []).length;
    return `
      <section class="category">
        <h2 class="category-toggle" data-mobile-category-index="${index}" aria-expanded="false" role="button" tabindex="0">
          <span class="category-heading-name">${categoryIcon(category.icon)}<span class="category-heading-text">${escapeHTML(category.category)}${category.access ? `<small class="category-access">${escapeHTML(category.access)}</small>` : ""}</span></span>
          <span class="category-count">${category.courses ? category.courses.length+" curso(s)" : itemCount+" itens"}</span>
        </h2>
        <div class="category-items">${itemsHTML}</div>
      </section>`;
  }).join("");
}

function renderCatalog() {
  if (window.innerWidth <= 600) {
    renderMobileCatalog();
    return;
  }
  categorySidebar.hidden = false;
  categoryWorkspace.classList.remove("mobile-catalog");
  renderSidebar();
  renderWorkspace();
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
        <div class="summary-category-title">${escapeHTML(category.category)}</div>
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
  return allItems().reduce((sum, item) => sum + item.price * quantityOf(item.name), 0);
}

function updateSummaryTotals() {
  const subtotal = getGrossTotal();
  const percent = 30;
  const repasse = subtotal * percent / 100;
  const finalTotal = subtotal - repasse;
  discountInput.value = "30";
  document.getElementById("summarySubtotal").textContent = money(subtotal);
  document.getElementById("summaryDiscountValue").textContent = `− ${money(repasse)}`;
  document.getElementById("summaryTotal").textContent = money(finalTotal);
}


/* HP_ADMIN_BEGIN */
const patientOverlay = document.getElementById("patientOverlay");
let activePatientDocument = null;
let patientHistoryState = null;
let patientHistoryLoading = false;
let historyRequestId = 0;
let generatedPatientFiles = [];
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
    ], extraFields: [["Parecer", "parecer", "select", ["APTOS", "INAPTOS"]], ["Observações", "observacoes", "textarea", 50]]
  },
  weapons: {
    title: "Laudo Psicológico – Porte de Armas", template: "psicologia-porte-armas.jpg", validity: 15, kind: "psychology",
    fields: [["Nome do paciente", "nome"], ["ID do paciente", "id"], ["Data de nascimento", "nascimento", "date"], ["Sexo", "sexo", "select", ["Masculino", "Feminino"]], ["Idade", "idade", "number"], ["Telefone", "telefone", "tel"], ["Endereço", "endereco"]],
    extraFields: [["Parecer", "parecer", "select", ["APTO", "INAPTO"]], ["Observações", "observacoes", "textarea", 50]]
  },
  apprentice: {
    title: "Laudo Psicológico – Jovem Aprendiz", template: "psicologia-jovem-aprendiz.jpg", validity: 15, kind: "psychology",
    fields: [["Nome completo", "nome"], ["Data de nascimento", "nascimento", "date"], ["Sexo", "sexo", "select", ["Masculino", "Feminino"]], ["ID", "id"], ["Responsável legal", "responsavel"], ["ID do responsável", "id_responsavel"], ["Telefone do responsável", "telefone_responsavel", "tel"]],
    extraFields: [["Parecer", "parecer", "select", ["APTO", "INAPTO"]], ["Observações", "observacoes", "textarea", 50]]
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
    fields: [["Nome da paciente", "nome"], ["ID da paciente", "id"], ["Telefone", "telefone", "tel"], ["Data do exame", "data_exame", "date"], ["Ultrassonografia", "ultrassom", "select", ["3 meses", "6 meses"]], ["Gerar ou atualizar a Carteirinha da Gestante?", "carteirinha_gestante", "select", ["Não", "Sim"]]]
  },
  vaccination: {
    title: "Carteira de Vacinação Infantil", template: "pediatria-carteira-vacina.png", validity: null, kind: "vaccination",
    fields: [["Nome da criança", "nome_crianca"], ["ID da criança", "id_crianca"], ["Data de nascimento", "nascimento_crianca", "date"], ["Sexo", "sexo_crianca", "select", ["Feminino", "Masculino"]], ["Responsável legal", "responsavel"], ["ID do responsável", "id_responsavel"], ["Parentesco", "parentesco"], ["Telefone do responsável", "telefone_responsavel", "tel"]]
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
  }
  if (has("2ª Via Laudo Psicológico – Adoção")) add("adoption",true);
  if (has("2ª Via Laudo Psicológico – Jovem Aprendiz")) add("apprentice",true);
  if (has("2ª Via Laudo de Nascimento")) add("birth",true);
  if (has("2ª Via Carteira de Vacinação")) add("vaccination",true);
  if (has("Carteira de Vacinação")) add("vaccination");
  if (has("Teste Beta HCG ( gravidez )")) add("pregnancyTest");
  if (has("Pré-Natal")) add("prenatal");
  for (const type of ["Parto Normal","Parto Cesárea","Parto Fora do Hospital"]) if (has(type)) add("birth",false,type);
  return out;
}
function getSelectedPatientDocument(items) {
  const docs=getSelectedPatientDocuments(items);
  return docs.length===1 ? docs[0] : null;
}

function updatePatientAction(items) {
  const button = document.getElementById("insertPatientData");
  const hint = document.getElementById("patientActionHint");
  const candidates = getSelectedPatientDocuments(items);
  const selected = candidates.length===1 ? candidates[0] : null;
  button.disabled = candidates.length===0;
  button.title = selected ? `Preencher: ${selected.definition.title}` : candidates.length ? "Escolher um documento selecionado" : "Selecione o serviço ou documento correspondente.";
  button.style.opacity = candidates.length ? "1" : ".55";
  hint.textContent = selected ? `Documento identificado: ${selected.definition.title}${selected.second ? " (segunda via)" : ""}.` : candidates.length ? "Mais de um documento selecionado. Escolha qual deseja emitir." : "Selecione uma consulta, documento ou serviço para inserir os dados do paciente.";
}

function patientFieldMarkup([label, name, type = "text", optionsOrLimit, settings = {}]) {
  const id = `patient-${name}`;
  const required = settings.required === false || type === "textarea" ? "" : "required";
  const val = settings.value || "";
  if (type === "select") return `<div class="patient-field"><label for="${id}">${label}</label><select id="${id}" name="${name}" ${required}><option value="">Selecione</option>${optionsOrLimit.map(option => `<option value="${escapeHTML(option)}">${escapeHTML(option)}</option>`).join("")}</select></div>`;
  if (type === "textarea") return `<div class="patient-field patient-field-wide" style="grid-column:1/-1"><label for="${id}">${label} (máximo ${optionsOrLimit} caracteres)</label><textarea id="${id}" name="${name}" maxlength="${optionsOrLimit}" rows="3" style="width:100%;min-height:78px;border:1px solid var(--border);border-radius:8px;background:var(--bg);color:var(--text);padding:9px 11px;font:inherit;font-size:13px"></textarea></div>`;
  return `<div class="patient-field"><label for="${id}">${label}</label><input id="${id}" name="${name}" type="${type}" ${type === "number" ? 'min="0" max="120"' : ""} ${settings.readonly ? "readonly" : ""} ${val ? `value="${escapeHTML(val)}"` : ""} ${required}></div>`;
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

function applyHistoryFields(form, fields) {
  Object.entries(fields || {}).forEach(([name,value]) => {
    const input = form.elements.namedItem(name);
    if (input) input.value = value ?? "";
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
    applyHistoryFields(form,data.fields);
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
  return await requestHistory(kind,{action:"save",values:submission});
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
  const candidates=getSelectedPatientDocuments();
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
    document.querySelector(".patient-submit-btn").hidden=true;
    patientOverlay.classList.add("visible");patientOverlay.setAttribute("aria-hidden","false");document.body.classList.add("modal-open");
    return;
  }
  selected=selected || candidates[0];
  if (!selected) { alert("Selecione o serviço ou documento correspondente antes de inserir os dados."); return; }
  clearGeneratedPatientFiles();
  activePatientDocument = { ...selected.definition, key: selected.key, second: selected.second, sourceName:selected.sourceName };
  document.querySelector(".patient-submit-btn").hidden=false;
  patientHistoryState = null; patientHistoryLoading = false; historyRequestId++;
  document.getElementById("patientFormTitle").textContent = activePatientDocument.title + (activePatientDocument.second ? " — 2ª VIA" : "");
  if (activePatientDocument.second) {openSecondCopyFields();return;}
  document.querySelector(".patient-submit-btn").disabled=false;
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
  document.getElementById("patientFields").innerHTML = fields + validity;
  document.querySelector(".patient-submit-btn").textContent = "Gerar PDF";
  document.getElementById("patientForm").reset();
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
      section.querySelectorAll("input, select, textarea").forEach(input => input.disabled = section.hidden);
    };
    choice.addEventListener("change", update);
    document.getElementById("loadPregnancyRecord").addEventListener("click", () => loadPatientHistory("pregnancy"));
    update();
  }
  patientOverlay.classList.add("visible"); patientOverlay.setAttribute("aria-hidden", "false"); document.body.classList.add("modal-open");
  if (activePatientDocument.kind === "vaccination") {
    document.getElementById("loadVaccinationRecord").addEventListener("click", () => loadPatientHistory("vaccination"));
  }
}

function closePatientForm() {
  clearGeneratedPatientFiles();
  patientOverlay.classList.remove("visible"); patientOverlay.setAttribute("aria-hidden", "true");
  document.getElementById("patientForm").reset(); document.getElementById("patientFields").innerHTML = "";
  activePatientDocument = null; patientHistoryState = null; patientHistoryLoading = false; historyRequestId++; document.querySelector(".patient-submit-btn").textContent = "Gerar PDF"; document.querySelector(".patient-submit-btn").disabled = false; document.querySelector(".patient-submit-btn").hidden=false; document.body.classList.toggle("modal-open",summaryOverlay.classList.contains("visible"));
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
}

async function generatePatientPDF() {
  if (!activePatientDocument) return;
  const form = document.getElementById("patientForm");
  if (patientHistoryLoading || !form.reportValidity()) return;
  clearGeneratedPatientFiles();
  const emissionId = patientEmissionId;
  let values = Object.fromEntries(new FormData(form).entries());
  const definition = activePatientDocument;
  if (definition.second && (patientHistoryState?.kind!=="second" || patientHistoryState.id!==values.id_paciente.trim() || patientHistoryState.key!==definition.key || !patientHistoryState.documents.some(doc=>doc.id===values.document_id))) {
    alert("Busque e selecione o documento original antes de gerar a segunda via.");return;
  }
  const button = form.querySelector(".patient-submit-btn");
  const priorText = button.textContent;
  const jobs = definition.key === "prenatal"
    ? [
        { key: values.ultrassom === "3 meses" ? "ultra3" : "ultra6", title: `Ultrassom - ${values.ultrassom}`, second: false },
        ...(values.carteirinha_gestante === "Sim" ? [{key: "gestante", title: "Carteirinha da Gestante", second: false}] : [])
      ]
    : [{key: definition.key, title: definition.title, second: definition.second}];
  button.disabled = true; button.textContent = "Gerando PDF…";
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
      applyHistoryFields(form,result.fields);
      historyStatus(historyKind,"Histórico atualizado com sucesso.");
      button.textContent="Gerando PDF…";
    }
    for (const job of jobs) {
      const response = await fetch("/api/documents/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(job.second ? {key:job.key,second:true,id_paciente:values.id_paciente.trim(),document_id:values.document_id} : { key: job.key, second: false, values })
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
    const actions = document.createElement("div");
    actions.id = "patientPdfActions";
    actions.className = "patient-form-actions";
    actions.style.flexWrap = "wrap";
    for (const file of generatedPatientFiles) {
      const link = document.createElement("a");
      link.className = "patient-cancel-btn";
      link.href = file.url; link.download = file.filename;
      link.textContent = generatedPatientFiles.length > 1 ? `Baixar ${file.title}` : "Baixar PDF";
      actions.appendChild(link);
      if(file.ticket) {
        const send=document.createElement("button");
        send.type="button"; send.className="patient-submit-btn";
        send.textContent=generatedPatientFiles.length>1 ? `Enviar ${file.title} ao Discord` : "Enviar ao Discord";
        send.addEventListener("click",async()=>{
          if(send.disabled)return;
          send.disabled=true; const label=send.textContent; send.textContent="Enviando…";
          try {
            const response=await fetch("/api/documents/send",{
              method:"POST",headers:{"Content-Type":"application/pdf","X-HP-PDF-Ticket":file.ticket},body:file.blob
            });
            const result=await response.json().catch(()=>null);
            if(!response.ok || !result?.ok)throw new Error(result?.message || "O envio não foi confirmado. Verifique o canal antes de reenviar.");
            send.textContent="Enviado ao Discord ✓";
          } catch(error) {
            send.textContent=label;send.disabled=false;alert(error.message);
          }
        });
        actions.appendChild(send);
      }
    }
    form.appendChild(actions);
  } catch (error) {
    prepared.forEach(file => URL.revokeObjectURL(file.url));
    if (emissionId === patientEmissionId) alert(error.message);
  } finally {
    if (emissionId === patientEmissionId) { button.disabled = false; button.textContent = priorText; }
  }
}
/* HP_ADMIN_END */
function openSummary() {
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
  const openCategories = [...document.querySelectorAll(".category.open")]
    .map(category => Number(category.querySelector(".category-toggle")?.dataset.mobileCategoryIndex));
  renderCatalog();
  updateTotal();

  if (window.innerWidth <= 600) {
    document.querySelectorAll(".category").forEach((category, index) => {
      if (openCategories.includes(index)) category.classList.add("open");
      const heading = category.querySelector(".category-toggle");
      heading.setAttribute("aria-expanded", category.classList.contains("open"));
    });
  }
  if (summaryOverlay.classList.contains("visible")) updateSummary();
}

catalog.addEventListener("click", event => {
  const courseButton=event.target.closest("[data-training-course]");
  if(courseButton){openTrainingForm(courseButton.dataset.trainingCourse);return;}
  const actionButton = event.target.closest("[data-action]");
  if (actionButton) {
    if (actionButton.dataset.action === "back-specialties") {
      selectedSpecialtyIndex = null;
      renderWorkspace();
      return;
    }
    const name = actionButton.dataset.name;
    if (name) changeQuantity(name, actionButton.dataset.action === "increase" ? 1 : -1);
    return;
  }

  if (window.innerWidth <= 600) {
    const mobileHeading = event.target.closest(".category-toggle");
    if (mobileHeading) {
      const section = mobileHeading.closest(".category");
      section.classList.toggle("open");
      mobileHeading.setAttribute("aria-expanded", section.classList.contains("open"));
      return;
    }
  }

  const categoryButton = event.target.closest("[data-category-index]");
  if (categoryButton) {
    const nextIndex = Number(categoryButton.dataset.categoryIndex);
    if (Number.isInteger(nextIndex) && data[nextIndex]) {
      selectedCategoryIndex = nextIndex;
      selectedSpecialtyIndex = null;
      renderCatalog();
    }
    return;
  }

  const specialtyButton = event.target.closest("[data-specialty-index]");
  if (specialtyButton) {
    const nextIndex = Number(specialtyButton.dataset.specialtyIndex);
    const category = data[selectedCategoryIndex];
    if (category?.groups?.[nextIndex]) {
      selectedSpecialtyIndex = nextIndex;
      renderWorkspace();
    }
  }
});

catalog.addEventListener("keydown", event => {
  if (window.innerWidth > 600) return;
  const heading = event.target.closest(".category-toggle");
  if (heading && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    heading.click();
  }
});

let lastMobileMode = window.innerWidth <= 600;
window.addEventListener("resize", () => {
  const mobileMode = window.innerWidth <= 600;
  if (mobileMode !== lastMobileMode) {
    lastMobileMode = mobileMode;
    render();
  }
});

document.addEventListener("keydown", event => {
  if (event.key === "Escape") { if (typeof closePatientForm === "function") closePatientForm(); closeSummary(); }
});
/* HP_ADMIN_BEGIN */
patientOverlay.addEventListener("click", event => { if (event.target === patientOverlay) closePatientForm(); });
/* HP_ADMIN_END */

function trainingCourseCard(course){
  return `<button type="button" class="specialty-card training-course-card" data-training-course="${escapeHTML(course.key)}"><span class="specialty-card-icon">${categoryIcon(course.key === "trainingAero" ? "helicopter" : "ambulance")}</span><span class="specialty-card-copy"><strong>${escapeHTML(course.title)}</strong><small>Certificado ou parecer</small></span><span class="specialty-card-arrow" aria-hidden="true">→</span></button>`;
}
let trainingOverlay=null,trainingBusy=false,trainingFile=null,trainingRevision=0;
function clearTrainingFile(){
  if(trainingFile)URL.revokeObjectURL(trainingFile.url);
  trainingFile=null;
  trainingOverlay?.querySelector(".training-actions")?.replaceChildren();
}
function closeTrainingForm(){
  if(!trainingOverlay||trainingBusy)return;
  trainingRevision++;clearTrainingFile();trainingOverlay.remove();trainingOverlay=null;
  document.body.classList.toggle("modal-open",summaryOverlay.classList.contains("visible")||document.getElementById("patientOverlay")?.classList.contains("visible"));
}
function openTrainingForm(key){
  const course=hpCourses.find(c=>c.key===key);
  if(!course||trainingBusy)return;
  closeTrainingForm();
  const overlay=document.createElement("div");overlay.className="patient-overlay visible";overlay.id="trainingOverlay";
  overlay.innerHTML=`<section class="patient-modal" role="dialog" aria-modal="true" aria-labelledby="trainingTitle"><header class="patient-modal-header"><div><h2 id="trainingTitle">${escapeHTML(course.title)}</h2><p>Informe o resultado do curso.</p></div><button type="button" class="summary-close" data-training-close aria-label="Fechar formulário">×</button></header>
  <form class="patient-form"><div class="patient-fields">
  <div class="patient-field"><label for="training-student">Nome do aluno</label><input id="training-student" name="nome" required maxlength="110"></div>
  <div class="patient-field"><label for="training-id">ID do aluno</label><input id="training-id" name="id" required maxlength="40"></div>
  <div class="patient-field"><label for="training-instructor">Nome do instrutor</label><input id="training-instructor" name="medico_nome" required maxlength="100"></div>
  <div class="patient-field"><label for="training-font">Fonte da assinatura</label><select id="training-font" name="medico_fonte" required><option value="">Selecione</option>${course.fonts.map(f=>`<option value="${escapeHTML(f)}">${escapeHTML(f)}</option>`).join("")}</select></div>
  <div class="patient-field"><label for="training-result">Resultado</label><select id="training-result" name="resultado" required><option value="">Selecione</option><option>APROVADO</option><option>REPROVADO</option></select></div>
  <div class="patient-field patient-field-wide training-reason" style="grid-column:1/-1;display:none"><label for="training-reason">Parecer (máximo 500 caracteres)</label><textarea id="training-reason" name="parecer" maxlength="500" rows="3" disabled></textarea></div></div>
  <div class="training-status" role="status"></div><div class="patient-form-actions"><button type="button" data-training-close class="patient-cancel-btn">Cancelar</button><button type="submit" class="patient-submit-btn">Gerar certificado</button></div><div class="patient-form-actions training-actions"></div></form></section>`;
  trainingOverlay=overlay;document.body.append(overlay);document.body.classList.add("modal-open");
  const form=overlay.querySelector("form"),result=form.elements.resultado,reason=form.elements.parecer,submit=form.querySelector("[type=submit]"),status=overlay.querySelector(".training-status"),actions=overlay.querySelector(".training-actions");
  let sent=false;
  const update=()=>{const failed=result.value==="REPROVADO";reason.disabled=!failed;reason.required=failed;reason.closest(".training-reason").style.display=failed?"":"none";submit.textContent=failed?"Enviar parecer ao Discord":"Gerar certificado";};
  update();
  form.addEventListener("input",()=>{if(trainingBusy)return;sent=false;submit.disabled=false;status.textContent="";clearTrainingFile();update();});
  overlay.querySelectorAll("[data-training-close]").forEach(b=>b.addEventListener("click",closeTrainingForm));overlay.addEventListener("click",e=>{if(e.target===overlay)closeTrainingForm();});
  form.addEventListener("submit",async e=>{
    e.preventDefault();if(trainingBusy||sent||!form.reportValidity())return;
    clearTrainingFile();const values=Object.fromEntries(new FormData(form).entries()),revision=trainingRevision;
    trainingBusy=true;submit.disabled=true;status.textContent=values.resultado==="REPROVADO"?"Enviando parecer…":"Gerando certificado…";
    const fields=[...form.querySelectorAll("input,select,textarea")];fields.forEach(f=>f.disabled=true);
    try{
      const response=await fetch("/api/documents/generate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({key,second:false,values})});
      if(!response.ok)throw new Error((await response.json().catch(()=>({}))).message||"Não foi possível concluir.");
      if(revision!==trainingRevision)return;
      if(values.resultado==="REPROVADO"){
        const r=await response.json();if(!r.ok)throw new Error(r.message||"Envio não confirmado.");sent=true;status.textContent=r.message;return;
      }
      const blob=await response.blob();if(blob.type!=="application/pdf")throw new Error("Certificado inválido.");
      const ticket=response.headers.get("X-HP-PDF-Ticket");if(!ticket)throw new Error("Certificado não autorizado.");
      trainingFile={blob,ticket,url:URL.createObjectURL(blob)};
      const link=document.createElement("a");link.className="patient-cancel-btn";link.href=trainingFile.url;link.download=key==="trainingAero"?"certificado-aeromedico.pdf":"certificado-socorrista.pdf";link.textContent="Baixar PDF";
      const send=document.createElement("button");send.type="button";send.className="patient-submit-btn";send.textContent="Enviar ao Discord";
      send.addEventListener("click",async()=>{
        if(trainingBusy||!trainingFile)return;trainingBusy=true;submit.disabled=true;send.disabled=true;fields.forEach(f=>f.disabled=true);status.textContent="Enviando certificado…";
        try{const r=await fetch("/api/documents/send",{method:"POST",headers:{"Content-Type":"application/pdf","X-HP-PDF-Ticket":trainingFile.ticket},body:trainingFile.blob});const d=await r.json().catch(()=>({}));if(!r.ok||!d.ok)throw new Error(d.message||"Envio não confirmado.");send.textContent="Enviado ao Discord ✓";status.textContent=d.message;sent=true;}
        catch(error){status.textContent=error.message;send.disabled=false;}
        finally{trainingBusy=false;fields.forEach(f=>f.disabled=false);update();submit.disabled=sent;}
      });actions.append(link,send);status.textContent="Certificado gerado.";
    }catch(error){status.textContent=error.message;}
    finally{trainingBusy=false;fields.forEach(f=>f.disabled=false);update();submit.disabled=sent;}
  });
}
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&trainingOverlay)closeTrainingForm();});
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
      if (typeof clearGeneratedPatientFiles === "function") clearGeneratedPatientFiles();
      window.location.replace("/?erro=acesso");
      return;
    }
    if (response.ok) {
      const data = await response.json();
      if (typeof HP_ACCESS_LEVEL !== "undefined" && (data.access !== HP_ACCESS_LEVEL || JSON.stringify(data.signature_roles || []) !== JSON.stringify(HP_SIGNATURE_ROLES))) {
        if (typeof clearGeneratedPatientFiles === "function") clearGeneratedPatientFiles();
        window.location.replace("/painel");
        return;
      }
      if (hpSessionTimer) clearTimeout(hpSessionTimer);
      const remaining = Math.max(0, data.expires * 1000 - Date.now());
      hpSessionTimer = setTimeout(() => window.location.replace("/?erro=acesso"), remaining);
    } else if (response.status === 503 || response.status === 429) {
      const seconds = Number(response.headers.get("Retry-After"));
      if (Number.isFinite(seconds) && seconds > 0) {
        hpNextSessionCheck = Math.max(hpNextSessionCheck, Date.now() + seconds * 1000);
      }
    }
  } catch (_) { /* Protected requests still check Discord membership. */ }
  finally { hpCheckingSession = false; }
}
if (location.pathname === "/painel") {
  let started = true;
  try { started = sessionStorage.getItem("hpSessionStarted") === "1"; } catch (_) {}
  if (!started) location.replace("/");
  else {
    checkHpSession();
    setInterval(checkHpSession, HP_SESSION_CHECK_MS);
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) checkHpSession();
    });
  }
}

// Financeiro HP: independent from the existing summary and medical documents.
(() => {
  const button=document.createElement("button");
  button.type="button";button.className="header-action repasse-btn";button.title="Registrar venda / Controle de repasses";
  button.setAttribute("aria-label",button.title);
  button.innerHTML='<svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>';
  document.querySelector(".total-panel").append(button);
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
    if(!r.ok){const d=await r.json().catch(()=>({}));throw new Error(d.message||"Não foi possível concluir. Tente novamente.");}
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
    return '<div class="finance-card finance-sale"><div class="finance-muted">'+esc(date(r.registrado_em))+'</div><strong>'+fmt(r.valor_venda)+'</strong><div class="finance-row"><span>Repasse (30%)</span><span>'+fmt(r.valor_repasse)+'</span></div><div class="finance-muted">'+(r.itens||[]).map(i=>esc(i.quantidade+" × "+i.nome)).join(" · ")+'</div></div>';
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
        card("Vendas realizadas",r.vendas_realizadas)+card("Total comercializado",fmt(r.total_comercializado))+card("Seu Lucro (70%)",fmt(r.lucro_funcionario),"finance-green")+card("Seu Repasse (30%)",fmt(r.repasse_total))+card("Seus Depósitos confirmados",fmt(r.depositos_confirmados),"finance-green")+card("Seus repasses que retornaram",fmt(r.repasses_retornados),"finance-gold")+'</div>'+
        card("Saldo a regularizar no fechamento",fmt(r.saldo_a_regularizar))+card("Repasses retornados regularizados",fmt(r.retornados_regularizados),"finance-green")+card("Saldo pendente atual deste mês",fmt(r.saldo_pendente_atual),"finance-gold");
      return;
    }
    salesMonth="";
    const {start,end}=period();
    let html='<div class="finance-month-heading"><h3>'+esc(monthLabel(state.mes_atual))+'</h3><div class="finance-muted">Vendas do mês vigente</div></div><label for="finance-sales-filter">Período</label><select id="finance-sales-filter">'+[["month","Mês atual"],["today","Hoje"],["week","Semana atual"],["previous","Semana anterior"],["custom","Personalizado"]].map(([v,l])=>'<option value="'+v+'" '+(salesFilter===v?'selected':'')+'>'+l+'</option>').join("")+'</select>';
    if(salesFilter==="custom")html+='<div class="finance-grid finance-date-filter"><label>De<input id="finance-start" type="date" min="'+esc(state.mes_atual)+'" max="'+esc(state.hoje)+'" value="'+esc(start)+'"></label><label>Até<input id="finance-end" type="date" min="'+esc(state.mes_atual)+'" max="'+esc(state.hoje)+'" value="'+esc(end)+'"></label></div>'+action("Aplicar filtro","apply-filter");
    if(start<=end){
      const r=await request({action:"days",start,end});if(turn!==revision)return;
      html+='<div class="finance-grid finance-period-total">'+card("Vendas no período",r.total_vendas)+card("Total comercializado",fmt(r.total_comercializado))+card("Repasse (30%)",fmt(r.total_repasse))+card("Lucro (70%)",fmt(r.total_lucro),"finance-green")+'</div>';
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
    body.innerHTML='<h3>Desempenho dos funcionários</h3><label for="finance-ranking-month">Mês de referência</label><input type="month" id="finance-ranking-month" value="'+esc(month.slice(0,7))+'" max="'+esc(state.mes_atual.slice(0,7))+'"><div class="finance-grid finance-period-total">'+card("Total comercializado",fmt(r.total_comercializado))+card("Funcionários com vendas",r.total_funcionarios)+'</div>'+
      (r.ranking||[]).map((v,i)=>'<div class="finance-card finance-rank"><span class="finance-rank-position">'+(["🥇","🥈","🥉"][i]||esc(v.posicao_geral)+"º")+'</span><div><b>'+esc(v.funcionario_nome)+'</b> <span class="finance-muted">('+esc(v.funcionario_cargo)+')</span><div class="finance-muted">'+esc(v.vendas_realizadas)+' vendas</div></div><strong>'+fmt(v.total_comercializado)+'</strong></div>').join("")+((r.ranking||[]).length?"":'<p class="finance-muted">Nenhum funcionário com vendas neste mês.</p>');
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
        body.innerHTML='<div class="finance-month-heading"><h3>'+esc(monthLabel(state.mes_atual))+'</h3></div><div class="finance-grid">'+card("Total comercializado",fmt(r.comercializado))+card("Lucro do funcionário",fmt(r.lucro),"finance-green")+card("Repasse total (30%)",fmt(r.repasse))+card("Vendas registradas",r.vendas)+'</div>'+card("Disponível deste mês",fmt(r.disponivel_mes),"finance-gold")+card("Saldo anterior disponível",fmt(r.disponivel_anterior),"finance-gold")+card("Disponível para depositar",fmt(r.disponivel),"finance-gold")+card("Aguardando confirmação",fmt(r.pendente),"finance-gold")+card("Repasse deste mês confirmado",fmt(r.confirmado),"finance-green")+action("Registrar depósito","prepare-deposit",Number(r.disponivel)>0?"":"disabled","primary");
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
    const items=allItems().filter(i=>quantityOf(i.name)>0).map(i=>({name:i.name,quantity:quantityOf(i.name)}));
    if(!items.length){overlay.hidden=false;await render();return;}
    if(financeSaleBusy)return;
    const fingerprint=JSON.stringify(items);
    if(!pendingSale||pendingSale.fingerprint!==fingerprint)pendingSale={fingerprint,key:crypto.randomUUID()};
    financeSaleBusy=true;button.disabled=true;
    try{
      const r=await request({action:"sale",items,operation:pendingSale.key});
      financeSaleBusy=false;clearAll();pendingSale=null;toast("Venda registrada com sucesso! Repasse: "+fmt(r.venda.valor_repasse));
    }catch(e){toast(e.message+" Pedido mantido. Tente novamente.");}
    finally{financeSaleBusy=false;button.disabled=false;}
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
