import { api } from "./api.js";
import { esc, labelProcess } from "./format.js";
import { go, showError } from "./ui.js";
import { viewDashboard } from "./views/dashboard.js";
import { viewImport } from "./views/import.js";
import { viewProcessDetail } from "./views/process_detail.js";
import { viewProcessNew } from "./views/process_form.js";
import { viewProcesses } from "./views/processes.js";
import { viewClients, viewContainers, viewDocuments, viewTasks, viewVoyages } from "./views/records.js";
import { viewSettings } from "./views/settings.js";

const NAV = [
  ["dashboard", "Operação", icon("grid")],
  ["processes", "Processos", icon("file")],
  ["voyages", "Viagens", icon("ship")],
  ["containers", "Containers", icon("box")],
  ["clients", "Clientes", icon("people")],
  ["tasks", "Pendências", icon("check")],
  ["documents", "Documentos", icon("paper")],
  ["settings", "Configurações", icon("gear")],
];

const views = {
  dashboard: viewDashboard,
  processes: viewProcesses,
  "process-new": viewProcessNew,
  "process-detail": viewProcessDetail,
  voyages: viewVoyages,
  containers: viewContainers,
  clients: viewClients,
  tasks: viewTasks,
  documents: viewDocuments,
  import: viewImport,
  settings: viewSettings,
};

function icon(name) {
  const paths = {
    grid: '<rect x="3" y="3" width="8" height="8" rx="1.5"/><rect x="13" y="3" width="8" height="5" rx="1.5"/><rect x="13" y="10" width="8" height="11" rx="1.5"/><rect x="3" y="13" width="8" height="8" rx="1.5"/>',
    file: '<path d="M7 3h7l5 5v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M14 3v6h6"/>',
    ship: '<path d="M3 16l2-6h14l2 6"/><path d="M4 16h16l-1.5 4h-13z"/><path d="M12 4v6"/>',
    box: '<path d="M3 8l9-4 9 4-9 4-9-4z"/><path d="M3 8v8l9 4 9-4V8"/><path d="M12 12v8"/>',
    people: '<circle cx="9" cy="8" r="3"/><path d="M3 19c1-3 3-4.5 6-4.5S14 16 15 19"/><circle cx="17" cy="9" r="2"/><path d="M16 14.5c2 .3 3.5 1.5 4.2 3.5"/>',
    check: '<path d="M5 12l4 4 10-10"/>',
    paper: '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v5h5"/><path d="M8 13h8M8 17h6"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4"/>',
  };
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">${paths[name]}</svg>`;
}

function parseRoute() {
  const hash = location.hash || "#/dashboard";
  const [path, query = ""] = hash.slice(1).split("?");
  const parts = path.split("/").filter(Boolean).map((part) => {
    try { return decodeURIComponent(part); } catch { return part; }
  });
  let name = "dashboard";
  if (parts[0] === "processes" && parts[1] === "new") name = "process-new";
  else if (parts[0] === "processes" && parts[1]) name = "process-detail";
  else if (views[parts[0]]) name = parts[0];
  return { name, parts, params: new URLSearchParams(query) };
}

function renderNav(name) {
  const active = name.startsWith("process") ? "processes" : name;
  document.getElementById("nav").innerHTML = NAV.map(([id, label, picture]) => `
    <button type="button" data-nav="${id}" class="${active === id ? "active" : ""}">${picture}${esc(label)}</button>
  `).join("");
  document.querySelectorAll("[data-nav]").forEach((button) => {
    button.addEventListener("click", () => go(`#/${button.dataset.nav}`));
  });
}

async function render() {
  const route = parseRoute();
  renderNav(route.name);
  const main = document.getElementById("main");
  main.innerHTML = `<div class="empty">Carregando…</div>`;
  try {
    await views[route.name](main, route);
  } catch (error) {
    main.innerHTML = `<div class="empty"><strong>Não foi possível abrir esta tela</strong>${esc(error.message || "")}</div>`;
    showError(error);
  }
}

function setupSearch() {
  const input = document.getElementById("global-search");
  const results = document.getElementById("search-results");
  let timer = 0;
  let items = [];
  const hide = () => results.classList.add("hidden");
  const show = (list) => {
    items = list;
    if (!list.length) {
      results.innerHTML = `<div class="empty">Nenhum processo encontrado.</div>`;
    } else {
      results.innerHTML = list.map((item, index) => `<button type="button" data-index="${index}">
        <strong class="mono">${esc(item.code)}</strong> · ${esc(item.client_trade_name || item.client_name)}
        <small>${esc([item.hbl, item.mbl, item.container_numbers, item.vessel_name, item.voyage_number].filter(Boolean).join(" · "))} · ${esc(labelProcess(item.status))}</small>
      </button>`).join("");
      results.querySelectorAll("button").forEach((button) => button.addEventListener("click", () => {
        const item = items[Number(button.dataset.index)];
        hide();
        input.value = "";
        go(`#/processes/${item.code}`);
      }));
    }
    results.classList.remove("hidden");
  };
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) {
      hide();
      return;
    }
    timer = setTimeout(async () => {
      try {
        const data = await api.get(`/api/search?q=${encodeURIComponent(q)}`);
        show(data.items);
      } catch (error) {
        showError(error);
      }
    }, 180);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && items[0]) {
      hide();
      const code = items[0].code;
      input.value = "";
      go(`#/processes/${code}`);
    }
    if (event.key === "Escape") hide();
  });
  document.addEventListener("click", (event) => {
    if (!event.target.closest(".search")) hide();
  });
}

document.getElementById("new-process").addEventListener("click", () => go("#/processes/new"));
window.addEventListener("hashchange", render);
setupSearch();
if (!location.hash) location.hash = "#/dashboard";
else render();
