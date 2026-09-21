import { api, saveFile } from "../api.js";
import { FILTERS, clientName, esc, fmtDate, freightText, labelProcess, queryString, statusClass } from "../format.js";
import { go, showError } from "../ui.js";

export async function viewProcesses(main, route) {
  const filter = route.params.get("filter") || "all";
  const q = route.params.get("q") || "";
  const sort = route.params.get("sort") || "";
  const direction = route.params.get("dir") || "";
  const page = route.params.get("page") || "1";
  const data = await api.get(`/api/processes${queryString({ filter, q, sort, direction, page, page_size: 50 })}`);
  sessionStorage.setItem("processes-back", location.hash || "#/processes");
  const head = (key, label, numeric = false) => {
    const active = sort === key;
    const next = active && direction !== "desc" ? "desc" : "asc";
    const mark = active ? (direction === "desc" ? " ↓" : " ↑") : "";
    return `<th class="${numeric ? "num" : ""}"><button data-sort="${key}" data-dir="${next}">${label}${mark}</button></th>`;
  };
  const rows = data.items.length
    ? data.items.map((item) => `<tr class="click" data-href="#/processes/${esc(item.code)}">
        <td class="mono">${item.open_tasks ? '<i class="pending-dot" title="Pendência aberta"></i>' : ""}${esc(item.code)}${item.origin === "demo" ? '<span class="origin">demo</span>' : ""}</td>
        <td>${esc(clientName(item))}</td>
        <td class="mono">${esc(item.hbl || "—")}</td>
        <td class="mono">${esc(item.mbl || "—")}</td>
        <td>${esc(item.vessel_name || "—")}</td>
        <td class="mono">${esc(item.voyage_number || "—")}</td>
        <td>${fmtDate(item.eta)}</td>
        <td class="num">${item.container_count || "—"}</td>
        <td>${esc(freightText(item))}</td>
        <td><span class="badge ${statusClass(item.status)}">${esc(labelProcess(item.status))}</span></td>
      </tr>`).join("")
    : `<tr><td colspan="10"><div class="empty"><strong>Nenhum processo neste filtro</strong>Ajuste a pesquisa ou crie um processo.</div></td></tr>`;
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  main.innerHTML = `
    <div class="page-head">
      <div><h1>Processos</h1><p>${data.total} registro${data.total === 1 ? "" : "s"}</p></div>
      <div class="row">
        <button class="btn" id="import" type="button">Importar</button>
        <button class="btn" id="csv" type="button">Exportar CSV</button>
        <button class="btn" id="xlsx" type="button">Exportar XLSX</button>
      </div>
    </div>
    <div class="chips">${FILTERS.map(([key, label]) => `<button class="chip ${filter === key ? "active" : ""}" data-filter="${key}" type="button">${label}</button>`).join("")}</div>
    <section class="card">
      <div class="list-toolbar" style="padding:12px 12px 0">
        <input id="list-search" value="${esc(q)}" placeholder="Filtrar nesta lista" />
      </div>
      <table class="data">
        <thead><tr>
          ${head("code", "Processo")}
          ${head("client", "Cliente")}
          ${head("hbl", "HBL")}
          ${head("mbl", "MBL")}
          ${head("vessel", "Navio")}
          ${head("voyage", "Voyage")}
          ${head("eta", "ETA")}
          ${head("containers", "Containers", true)}
          ${head("freight", "Freight")}
          ${head("status", "Status")}
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <div class="pager">
        <span>${data.total ? `Página ${data.page} de ${pages}` : ""}</span>
        <div class="row">
          <button class="btn small" type="button" data-page="${data.page - 1}" ${data.page <= 1 ? "disabled" : ""}>Anterior</button>
          <button class="btn small" type="button" data-page="${data.page + 1}" ${data.page >= pages ? "disabled" : ""}>Próxima</button>
        </div>
      </div>
    </section>`;

  const href = (changes) => {
    const next = { filter, q, sort, direction, page, ...changes };
    if (!next.sort) delete next.sort;
    if (!next.direction) delete next.direction;
    return `#/processes${queryString(next)}`;
  };
  main.querySelectorAll("[data-filter]").forEach((button) => button.addEventListener("click", () => go(href({ filter: button.dataset.filter, page: 1 }))));
  main.querySelectorAll("[data-sort]").forEach((button) => button.addEventListener("click", () => go(href({ sort: button.dataset.sort, direction: button.dataset.dir, page: 1 }))));
  main.querySelectorAll("[data-page]").forEach((button) => button.addEventListener("click", () => {
    if (!button.disabled) go(href({ page: button.dataset.page }));
  }));
  main.querySelectorAll("[data-href]").forEach((row) => row.addEventListener("click", () => go(row.dataset.href)));
  main.querySelector("#import").addEventListener("click", () => go("#/import"));
  main.querySelector("#list-search").addEventListener("change", (event) => go(href({ q: event.target.value.trim(), page: 1 })));
  const exportFile = async (format) => {
    try {
      saveFile(await api.download(`/api/export${queryString({ format, filter, q, sort, direction })}`));
    } catch (error) {
      showError(error);
    }
  };
  main.querySelector("#csv").addEventListener("click", () => exportFile("csv"));
  main.querySelector("#xlsx").addEventListener("click", () => exportFile("xlsx"));
}
