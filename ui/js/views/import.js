import { api, saveFile } from "../api.js";
import { esc, fmtDate, labelProcess } from "../format.js";
import { go, showError, toast } from "../ui.js";

export async function viewImport(main) {
  main.innerHTML = `
    <div class="page-head">
      <div><h1>Importar processos</h1><p>A gravação só acontece depois da pré-visualização.</p></div>
      <button class="btn" id="template" type="button">Baixar modelo</button>
    </div>
    <section class="card"><div class="card-body">
      <form id="import-form" class="row">
        <input type="file" name="file" accept=".xlsx,.csv" required />
        <button class="btn primary" type="submit">Pré-visualizar</button>
      </form>
      <p class="help">Colunas: Processo, Cliente, HBL, MBL, Booking, Navio, Voyage, POL, POD, ETD, ETA, Container, Freight e Status. CSV com ponto e vírgula ou vírgula.</p>
    </div></section>
    <div id="preview"></div>`;
  main.querySelector("#template").addEventListener("click", async () => {
    try {
      saveFile(await api.download("/api/import/template"));
    } catch (error) {
      showError(error);
    }
  });
  main.querySelector("#import-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const file = event.target.file.files[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      const preview = await api.upload("/api/import/preview", form);
      renderPreview(main.querySelector("#preview"), preview);
    } catch (error) {
      showError(error);
    }
  });
}

function renderPreview(host, preview) {
  const rows = preview.items.length
    ? preview.items.map((item, index) => {
      const process = item.process || {};
      const tone = item.action === "error" ? "error-text" : "";
      return `<tr>
        <td>${item.lines.join(", ")}</td>
        <td class="${tone}">${esc(actionLabel(item.action))}</td>
        <td class="mono">${esc(process.code || "novo")}</td>
        <td>${esc(process.client_name || "—")}</td>
        <td class="mono">${esc(process.hbl || "—")}</td>
        <td class="mono">${esc(process.mbl || "—")}</td>
        <td>${esc(process.vessel_name || "—")} ${esc(process.voyage_number || "")}</td>
        <td>${fmtDate(process.eta)}</td>
        <td class="mono">${esc((process.containers || []).join(", ") || "—")}</td>
        <td>${esc(process.freight_type || "—")}</td>
        <td>${esc(labelProcess(process.status))}</td>
        <td>${[...(item.errors || []), ...(item.warnings || [])].map((text) => esc(text)).join("<br>")}</td>
      </tr>`;
    }).join("")
    : `<tr><td colspan="12"><div class="empty">${esc(preview.message || "Nenhuma linha.")}</div></td></tr>`;
  const valid = preview.items.filter((item) => item.action !== "error");
  host.innerHTML = `
    <section class="card" style="margin-top:12px">
      <div class="card-head">
        <h2>${preview.summary.create} novos · ${preview.summary.update} atualizações · ${preview.summary.error} com erro</h2>
        <button class="btn primary" id="commit" type="button" ${valid.length ? "" : "disabled"}>Importar ${valid.length} válido${valid.length === 1 ? "" : "s"}</button>
      </div>
      <table class="data"><thead><tr><th>Linha</th><th>Ação</th><th>Processo</th><th>Cliente</th><th>HBL</th><th>MBL</th><th>Navio</th><th>ETA</th><th>Container</th><th>Freight</th><th>Status</th><th>Avisos</th></tr></thead>
      <tbody>${rows}</tbody></table>
    </section>`;
  host.querySelector("#commit").addEventListener("click", async () => {
    try {
      const result = await api.post("/api/import/commit", { items: valid });
      toast(`${result.created} criado(s) e ${result.updated} atualizado(s).`);
      go("#/processes");
    } catch (error) {
      showError(error);
    }
  });
}

function actionLabel(action) {
  if (action === "create") return "Criar";
  if (action === "update") return "Atualizar";
  return "Erro";
}
