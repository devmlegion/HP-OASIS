const data = [
  { category: "Itens de Cura", icon: "bandage", items: [
    ["Bandagem", 410], ["Atadura", 530], ["Kit Médico", 1170]
  ]},
  { category: "Medicamentos", icon: "pill", items: [
    ["Sinkaulmy", 470], ["Analgésico", 585], ["Ritmoneury", 530], ["Antialérgico", 585]
  ]},
  { category: "Itens Médicos", icon: "clipboard", items: [
    ["Relógio HP", 7500], ["Teste de Gravidez", 500],
    ["Balão Azul", 100000, "NÃO VENDER"], ["Balão Rosa", 100000, "NÃO VENDER"]
  ]},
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
      ["Consulta ( Obstetra )", 10000], ["Pré-Natal", 5000], ["Teste Beta HCG", 10000],
      ["Parto Normal", 50000], ["Parto Cesárea", 40000], ["Parto Fora do Hospital", 65000]
    ]},
    { title: "Pediatria", icon: "baby", items: [
      ["Consulta ( Pediatra )", 10000], ["Carteira de Vacinação", 10000], ["Vacina (cada)", 1500]
    ]}
  ]},
  { category: "Documentos HP", icon: "fileText", access: "Apenas médicos", items: [
    ["2ª Via Laudo de Nascimento", 30000],
    ["2ª Via Laudo Psicológico – Jovem Aprendiz", 40000],
    ["2ª Via Laudo Psicológico – Adoção", 70000]
  ]}
];

const quantities = {};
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
  quantities[name] = Math.max(0, quantityOf(name) + amount);
  render();
}

function clearAll() {
  Object.keys(quantities).forEach(name => quantities[name] = 0);
  discountInput.value = "";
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
      <span class="category-nav-meta">${category.access ? `${escapeHTML(category.access)} · ` : ""}${count} itens</span></span>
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
    if (category.groups) {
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
          <span class="category-count">${itemCount} itens</span>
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
  const units = items.reduce((sum, item) => sum + quantityOf(item.name), 0);
  document.getElementById("summaryTypes").textContent = items.length;
  document.getElementById("summaryUnits").textContent = units;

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
  const rawPercent = discountInput.value.trim();
  let percent = rawPercent === "" ? 0 : Number(rawPercent);
  if (!Number.isFinite(percent)) percent = 0;
  percent = Math.min(100, Math.max(0, percent));
  if (rawPercent !== "" && Number(rawPercent) !== percent) discountInput.value = String(percent);
  const discount = subtotal * percent / 100;
  const finalTotal = subtotal - discount;
  document.getElementById("summarySubtotal").textContent = money(subtotal);
  document.getElementById("summaryDiscountValue").textContent = `− ${money(discount)}`;
  document.getElementById("summaryTotal").textContent = money(finalTotal);
}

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

discountInput.addEventListener("input", updateSummaryTotals);
discountInput.addEventListener("change", () => {
  const value = discountInput.value.trim();
  if (value !== "") {
    const numeric = Number(value);
    discountInput.value = Number.isFinite(numeric) ? String(Math.min(100, Math.max(0, numeric))) : "";
  }
  updateSummaryTotals();
});

catalog.addEventListener("click", event => {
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
  if (event.key === "Escape") closeSummary();
});

try {
  applyTheme(localStorage.getItem("hospitalSulTheme") || "dark");
} catch (error) {
  applyTheme("dark");
}

render();
