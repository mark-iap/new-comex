import { api } from "../api.js";
import { clientName, esc, fmtDate, labelProcess, labelTask, statusClass, taskClass } from "../format.js";
import { go } from "../ui.js";

const CARDS = [
  ["total", "Total", "all"],
  ["in_transit", "Em trânsito", "in_transit"],
  ["arriving", "Chegando", "arriving"],
  ["with_pending", "Com pendência", "pending"],
  ["closed", "Encerrados", "closed"],
];

export async function viewDashboard(main) {
  const data = await api.get("/api/dashboard");
  const arrivals = data.arrivals.length
    ? `<table class="data"><thead><tr><th>Processo</th><th>Cliente</th><th>Navio</th><th>POD</th><th>ETA</th><th>Status</th></tr></thead><tbody>
      ${data.arrivals.map((item) => `<tr class="click" data-href="#/processes/${esc(item.code)}">
        <td class="mono">${esc(item.code)}</td>
        <td>${esc(clientName(item))}</td>
        <td>${esc(item.vessel_name || "—")}</td>
        <td>${esc(item.pod || "—")}</td>
        <td>${fmtDate(item.eta)}</td>
        <td><span class="badge ${statusClass(item.status)}">${esc(labelProcess(item.status))}</span></td>
      </tr>`).join("")}
    </tbody></table>`
    : `<div class="empty"><strong>Nenhuma chegada à frente</strong>Processos com ETA a partir de hoje aparecem aqui.</div>`;
  const tasks = data.tasks.length
    ? `<table class="data"><thead><tr><th>Pendência</th><th>Processo</th><th>Prazo</th><th>Status</th></tr></thead><tbody>
      ${data.tasks.map((task) => `<tr class="click" data-href="#/processes/${esc(task.process_code)}">
        <td>${esc(task.title)}</td>
        <td class="mono">${esc(task.process_code)}</td>
        <td>${fmtDate(task.due_date)}</td>
        <td><span class="badge ${taskClass(task.status)}">${esc(labelTask(task.status))}</span></td>
      </tr>`).join("")}
    </tbody></table>`
    : `<div class="empty"><strong>Nenhuma pendência aberta</strong>As pendências em aberto entram aqui, da mais próxima para a mais distante.</div>`;
  const empty = data.counts.total === 0
    ? `<div class="banner">A base ainda está vazia. Crie um processo ou carregue os dados de demonstração em Configurações.</div>`
    : "";
  main.innerHTML = `
    <div class="page-head"><div><h1>Operação</h1><p>Hoje, ${fmtDate(data.today)}</p></div></div>
    ${empty}
    <div class="stats">
      ${CARDS.map(([key, label, filter]) => `<button class="stat" data-href="#/processes?filter=${filter}"><span>${label}</span><strong>${data.counts[key]}</strong></button>`).join("")}
    </div>
    <div class="split">
      <section class="card"><div class="card-head"><h2>Próximas chegadas</h2></div>${arrivals}</section>
      <section class="card"><div class="card-head"><h2>Pendências</h2></div>${tasks}</section>
    </div>`;
  main.querySelectorAll("[data-href]").forEach((element) => {
    element.addEventListener("click", () => go(element.dataset.href));
  });
}
