import { api } from "../api.js";
import {
  CONTAINER_STATUSES,
  clientName,
  esc,
  fmtDate,
  fmtDateTime,
  fmtSize,
  labelContainer,
  labelTask,
  labelType,
  options,
  queryString,
  statusClass,
  taskClass,
} from "../format.js";
import { formValues, go, openModal, saveVoyage, showError, toast } from "../ui.js";

function pager(data) {
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  return `<div class="pager"><span>${data.total} registro${data.total === 1 ? "" : "s"}</span><span>Página ${data.page} de ${pages}</span></div>`;
}

function bindRows(main) {
  main.querySelectorAll("[data-href]").forEach((row) => row.addEventListener("click", (event) => {
    if (event.target.closest("button")) return;
    go(row.dataset.href);
  }));
}

export async function viewClients(main) {
  const data = await api.get("/api/clients?page_size=200");
  main.innerHTML = `
    <div class="page-head"><div><h1>Clientes</h1><p>Cadastro simples, sem CRM.</p></div>
      <button class="btn primary" id="new" type="button">Novo cliente</button></div>
    <section class="card"><table class="data"><thead><tr><th>Razão social</th><th>Fantasia</th><th>CNPJ</th><th>Contato</th><th>E-mail</th><th class="num">Processos</th><th></th></tr></thead>
      <tbody>${data.items.length ? data.items.map((item) => `<tr>
        <td>${esc(item.legal_name)}${item.origin === "demo" ? '<span class="origin">demo</span>' : ""}</td>
        <td>${esc(item.trade_name || "—")}</td>
        <td class="mono">${esc(item.tax_id || "—")}</td>
        <td>${esc(item.contact_name || "—")}</td>
        <td>${esc(item.email || "—")}</td>
        <td class="num">${item.process_count}</td>
        <td class="num"><button class="btn small" data-edit="${item.id}" type="button">Editar</button></td>
      </tr>`).join("") : `<tr><td colspan="7"><div class="empty"><strong>Nenhum cliente</strong></div></td></tr>`}
      </tbody></table>${pager(data)}</section>`;
  main.querySelector("#new").addEventListener("click", () => clientModal(null, async () => viewClients(main)));
  main.querySelectorAll("[data-edit]").forEach((button) => button.addEventListener("click", () => {
    clientModal(data.items.find((item) => item.id === button.dataset.edit), async () => viewClients(main));
  }));
}

function clientModal(current, refresh) {
  openModal({
    title: current ? "Editar cliente" : "Novo cliente",
    content: `<form id="client-form" class="form-grid">
      <label class="field span-2">Razão social<input name="legal_name" value="${esc(current?.legal_name || "")}" required /></label>
      <label class="field">Nome fantasia<input name="trade_name" value="${esc(current?.trade_name || "")}" /></label>
      <label class="field">CNPJ<input name="tax_id" value="${esc(current?.tax_id || "")}" /></label>
      <label class="field">Contato<input name="contact_name" value="${esc(current?.contact_name || "")}" /></label>
      <label class="field">E-mail<input name="email" value="${esc(current?.email || "")}" /></label>
      <label class="field">Telefone<input name="phone" value="${esc(current?.phone || "")}" /></label>
      <label class="field span-2">Observações<textarea name="notes">${esc(current?.notes || "")}</textarea></label>
      <div class="span-2 row">
        <button class="btn primary" type="submit">Salvar</button>
        ${current && !current.process_count ? '<button class="btn danger" id="delete-client" type="button">Excluir</button>' : ""}
      </div>
    </form>`,
  });
  document.getElementById("client-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const payload = formValues(event.target);
    try {
      if (current) await api.put(`/api/clients/${current.id}`, payload);
      else await api.post("/api/clients", payload);
      toast("Cliente salvo.");
      document.getElementById("modal-root").innerHTML = "";
      await refresh();
    } catch (error) {
      showError(error);
    }
  });
  document.getElementById("delete-client")?.addEventListener("click", async () => {
    if (!window.confirm("Excluir este cliente?")) return;
    try {
      await api.del(`/api/clients/${current.id}`);
      document.getElementById("modal-root").innerHTML = "";
      await refresh();
    } catch (error) {
      showError(error);
    }
  });
}

export async function viewVoyages(main) {
  const data = await api.get("/api/voyages?page_size=200");
  main.innerHTML = `
    <div class="page-head"><div><h1>Viagens</h1><p>Navio e voyage reutilizados pelos processos.</p></div>
      <button class="btn primary" id="new" type="button">Nova viagem</button></div>
    <section class="card"><table class="data"><thead><tr><th>Navio</th><th>Voyage</th><th>Carrier</th><th>Rota</th><th>ETD</th><th>ETA</th><th class="num">Processos</th><th></th></tr></thead>
      <tbody>${data.items.length ? data.items.map((item) => `<tr>
        <td>${esc(item.vessel_name)}${item.origin === "demo" ? '<span class="origin">demo</span>' : ""}</td>
        <td class="mono">${esc(item.voyage_number)}</td>
        <td>${esc(item.carrier || "—")}</td>
        <td>${esc(item.pol || "?")} → ${esc(item.pod || "?")}</td>
        <td>${fmtDate(item.etd)}</td>
        <td>${fmtDate(item.eta)}</td>
        <td class="num">${item.process_count}</td>
        <td class="num"><button class="btn small" data-edit="${item.id}" type="button">Editar</button></td>
      </tr>`).join("") : `<tr><td colspan="8"><div class="empty"><strong>Nenhuma viagem</strong></div></td></tr>`}
      </tbody></table>${pager(data)}</section>`;
  const refresh = () => viewVoyages(main);
  main.querySelector("#new").addEventListener("click", () => voyageModal(null, refresh));
  main.querySelectorAll("[data-edit]").forEach((button) => button.addEventListener("click", () => {
    voyageModal(data.items.find((item) => item.id === button.dataset.edit), refresh);
  }));
}

function voyageModal(current, refresh) {
  openModal({
    title: current ? "Editar viagem" : "Nova viagem",
    content: `<form id="voyage-form" class="form-grid">
      <label class="field">Navio<input name="vessel_name" value="${esc(current?.vessel_name || "")}" required /></label>
      <label class="field">Voyage<input name="voyage_number" value="${esc(current?.voyage_number || "")}" required /></label>
      <label class="field">Carrier<input name="carrier" value="${esc(current?.carrier || "")}" /></label>
      <label class="field">POL<input name="pol" value="${esc(current?.pol || "")}" /></label>
      <label class="field">POD<input name="pod" value="${esc(current?.pod || "")}" /></label>
      <label class="field">ETD<input name="etd" type="date" value="${esc(current?.etd || "")}" /></label>
      <label class="field">ETA<input name="eta" type="date" value="${esc(current?.eta || "")}" /></label>
      <label class="field">ATD<input name="atd" type="date" value="${esc(current?.atd || "")}" /></label>
      <label class="field">ATA<input name="ata" type="date" value="${esc(current?.ata || "")}" /></label>
      <label class="field span-2">Observações<textarea name="notes">${esc(current?.notes || "")}</textarea></label>
      <div class="span-2 row">
        <button class="btn primary" type="submit">Salvar</button>
        ${current && !current.process_count ? '<button class="btn danger" id="delete-voyage" type="button">Excluir</button>' : ""}
      </div>
    </form>`,
  });
  document.getElementById("voyage-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = formValues(event.target);
    const payload = { ...values, etd: values.etd || null, eta: values.eta || null, atd: values.atd || null, ata: values.ata || null };
    try {
      if (current) {
        const saved = await saveVoyage(current.id, payload);
        if (!saved) return;
      } else {
        await api.post("/api/voyages", payload);
      }
      toast("Viagem salva.");
      document.getElementById("modal-root").innerHTML = "";
      await refresh();
    } catch (error) {
      showError(error);
    }
  });
  document.getElementById("delete-voyage")?.addEventListener("click", async () => {
    if (!window.confirm("Excluir esta viagem?")) return;
    try {
      await api.del(`/api/voyages/${current.id}`);
      document.getElementById("modal-root").innerHTML = "";
      await refresh();
    } catch (error) {
      showError(error);
    }
  });
}

export async function viewContainers(main, route) {
  const q = route.params.get("q") || "";
  const status = route.params.get("status") || "";
  const data = await api.get(`/api/containers${queryString({ q, status, page_size: 100 })}`);
  main.innerHTML = `
    <div class="page-head"><div><h1>Containers</h1><p>Consulta por número, processo ou lacre.</p></div></div>
    <div class="list-toolbar">
      <input id="q" value="${esc(q)}" placeholder="Número, processo ou lacre" />
      <select id="status">${options(CONTAINER_STATUSES, status, "Todos os status")}</select>
    </div>
    <section class="card"><table class="data"><thead><tr><th>Número</th><th>Tipo</th><th>Status</th><th>Processo</th><th>Cliente</th><th>Navio</th><th>ETA</th></tr></thead>
      <tbody>${data.items.length ? data.items.map((item) => `<tr class="click" data-href="#/processes/${esc(item.process_code)}">
        <td class="mono">${esc(item.number)}</td><td>${esc(labelType(item.type))}</td>
        <td><span class="badge ${statusClass(item.status)}">${esc(labelContainer(item.status))}</span></td>
        <td class="mono">${esc(item.process_code)}</td><td>${esc(clientName(item))}</td>
        <td>${esc(item.vessel_name || "—")}</td><td>${fmtDate(item.eta)}</td>
      </tr>`).join("") : `<tr><td colspan="7"><div class="empty"><strong>Nenhum container</strong></div></td></tr>`}
      </tbody></table>${pager(data)}</section>`;
  const apply = () => go(`#/containers${queryString({ q: main.querySelector("#q").value.trim(), status: main.querySelector("#status").value })}`);
  main.querySelector("#q").addEventListener("change", apply);
  main.querySelector("#status").addEventListener("change", apply);
  bindRows(main);
}

export async function viewTasks(main, route) {
  const q = route.params.get("q") || "";
  const status = route.params.get("status") || "active";
  const data = await api.get(`/api/tasks${queryString({ q, status, page_size: 100 })}`);
  const filters = [["active", "Abertas"], ["Open", "Só abertas"], ["In Progress", "Em andamento"], ["Done", "Concluídas"], ["all", "Todas"]];
  main.innerHTML = `
    <div class="page-head"><div><h1>Pendências</h1><p>O que ainda precisa de ação.</p></div></div>
    <div class="chips">${filters.map(([key, label]) => `<button class="chip ${status === key ? "active" : ""}" data-status="${key}" type="button">${label}</button>`).join("")}</div>
    <section class="card"><table class="data"><thead><tr><th>Título</th><th>Processo</th><th>Cliente</th><th>Responsável</th><th>Prazo</th><th>Status</th><th></th></tr></thead>
      <tbody>${data.items.length ? data.items.map((item) => `<tr class="click" data-href="#/processes/${esc(item.process_code)}">
        <td>${esc(item.title)}</td><td class="mono">${esc(item.process_code)}</td><td>${esc(clientName(item))}</td>
        <td>${esc(item.responsible || "—")}</td><td>${fmtDate(item.due_date)}</td>
        <td><span class="badge ${taskClass(item.status)}">${esc(labelTask(item.status))}</span></td>
        <td class="num">${item.status === "Done" ? "" : `<button class="btn small" data-done="${item.id}" type="button">Concluir</button>`}</td>
      </tr>`).join("") : `<tr><td colspan="7"><div class="empty"><strong>Nenhuma pendência</strong></div></td></tr>`}
      </tbody></table>${pager(data)}</section>`;
  main.querySelectorAll("[data-status]").forEach((button) => button.addEventListener("click", () => go(`#/tasks?status=${button.dataset.status}`)));
  main.querySelectorAll("[data-done]").forEach((button) => button.addEventListener("click", async (event) => {
    event.stopPropagation();
    try {
      await api.put(`/api/tasks/${button.dataset.done}`, { status: "Done" });
      toast("Pendência concluída.");
      await viewTasks(main, route);
    } catch (error) {
      showError(error);
    }
  }));
  bindRows(main);
}

export async function viewDocuments(main, route) {
  const q = route.params.get("q") || "";
  const data = await api.get(`/api/documents${queryString({ q, page_size: 100 })}`);
  main.innerHTML = `
    <div class="page-head"><div><h1>Documentos</h1><p>Arquivos guardados na pasta de cada processo.</p></div></div>
    <div class="list-toolbar"><input id="q" value="${esc(q)}" placeholder="Nome, tipo ou processo" /></div>
    <section class="card"><table class="data"><thead><tr><th>Nome</th><th>Tipo</th><th>Processo</th><th>Cliente</th><th>Data</th><th></th></tr></thead>
      <tbody>${data.items.length ? data.items.map((item) => `<tr class="click" data-href="#/processes/${esc(item.process_code)}">
        <td>${esc(item.name)}<div class="help">${esc(fmtSize(item.size_bytes))}</div></td>
        <td>${esc(item.doc_type || "—")}</td><td class="mono">${esc(item.process_code)}</td>
        <td>${esc(item.client_name)}</td><td>${fmtDateTime(item.created_at)}</td>
        <td class="num"><button class="btn small" data-open="${item.id}" type="button">Abrir</button></td>
      </tr>`).join("") : `<tr><td colspan="6"><div class="empty"><strong>Nenhum documento</strong></div></td></tr>`}
      </tbody></table>${pager(data)}</section>`;
  main.querySelector("#q").addEventListener("change", (event) => go(`#/documents${queryString({ q: event.target.value.trim() })}`));
  main.querySelectorAll("[data-open]").forEach((button) => button.addEventListener("click", async (event) => {
    event.stopPropagation();
    try {
      await api.post(`/api/documents/${button.dataset.open}/open`);
    } catch (error) {
      showError(error);
    }
  }));
  bindRows(main);
}
