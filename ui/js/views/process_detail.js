import { api } from "../api.js";
import {
  CONTAINER_STATUSES,
  CONTAINER_TYPES,
  CURRENCIES,
  PROCESS_STATUSES,
  TASK_STATUSES,
  clientName,
  esc,
  fmtDate,
  fmtDateTime,
  fmtMoney,
  fmtQty,
  fmtSize,
  labelContainer,
  labelOperation,
  labelProcess,
  labelTask,
  labelType,
  moneyInput,
  options,
  statusClass,
  taskClass,
} from "../format.js";
import { confirmDialog, formValues, go, openModal, saveProcess, saveVoyage, showError, toast } from "../ui.js";

const DOC_TYPES = ["HBL", "MBL", "Booking", "Commercial Invoice", "Packing List", "Arrival Notice", "Outros"];

export async function viewProcessDetail(main, route) {
  const code = decodeURIComponent(route.parts[1]);
  let editing = false;
  let process = await api.get(`/api/processes/${encodeURIComponent(code)}`);
  const [clients, voyages, suggestions] = await Promise.all([
    api.get("/api/clients?page_size=200"),
    api.get("/api/voyages?page_size=200"),
    api.get("/api/suggestions"),
  ]);

  const draw = () => {
    const back = sessionStorage.getItem("processes-back") || "#/processes";
    const stepper = PROCESS_STATUSES.map(([value, label], index) => {
      const current = PROCESS_STATUSES.findIndex(([item]) => item === process.status);
      const klass = index < current ? "done" : index === current ? "current" : "";
      return `<button class="step ${klass}" type="button" data-status="${value}">${esc(label)}</button>`;
    }).join("");
    const banner = process.origin === "demo"
      ? `<div class="banner">Este processo é de demonstração. Ele sai da base quando os dados de demo são limpos. Duplique se quiser preservá-lo.</div>`
      : "";
    const voyage = process.voyage;
    const shared = voyage && voyage.process_count > 1
      ? `<p class="help">Viagem compartilhada com ${voyage.process_count} processos. Uma alteração de data vale para todos.</p>`
      : "";
    const containers = process.containers.length
      ? `<table class="data"><thead><tr><th>Número</th><th>Tipo</th><th>Peso</th><th>Volume</th><th>Lacre</th><th>Status</th><th></th></tr></thead><tbody>
        ${process.containers.map((item) => `<tr>
          <td class="mono">${esc(item.number)}</td>
          <td>${esc(labelType(item.type))}</td>
          <td>${fmtQty(item.weight_kg, "kg")}</td>
          <td>${fmtQty(item.volume_cbm, "m³")}</td>
          <td>${esc(item.seal || "—")}</td>
          <td><span class="badge ${statusClass(item.status)}">${esc(labelContainer(item.status))}</span></td>
          <td class="num"><button class="btn small" data-edit-container="${item.id}" type="button">Editar</button></td>
        </tr>`).join("")}
      </tbody></table>`
      : `<div class="empty"><strong>Nenhum container</strong>Inclua o número, o tipo e o lacre.</div>`;
    const documents = process.documents.length
      ? `<table class="data"><thead><tr><th>Nome</th><th>Tipo</th><th>Data</th><th></th></tr></thead><tbody>
        ${process.documents.map((item) => `<tr>
          <td>${esc(item.name)}${item.missing ? ' <span class="error-text">arquivo ausente</span>' : ""}<div class="help">${esc(item.notes || "")}</div></td>
          <td>${esc(item.doc_type || "—")}</td>
          <td>${fmtDateTime(item.created_at)}<div class="help">${esc(fmtSize(item.size_bytes))}</div></td>
          <td class="num"><button class="btn small" data-open-doc="${item.id}" type="button">Abrir</button></td>
        </tr>`).join("")}
      </tbody></table>`
      : `<div class="empty"><strong>Nenhum documento</strong>Anexe PDF, JPG, PNG, XLSX, CSV ou DOCX.</div>`;
    const tasks = process.tasks.length
      ? `<table class="data"><thead><tr><th>Título</th><th>Responsável</th><th>Prazo</th><th>Status</th><th></th></tr></thead><tbody>
        ${process.tasks.map((item) => `<tr>
          <td>${esc(item.title)}<div class="help">${esc(item.description || "")}</div></td>
          <td>${esc(item.responsible || "—")}</td>
          <td>${fmtDate(item.due_date)}</td>
          <td><span class="badge ${taskClass(item.status)}">${esc(labelTask(item.status))}</span></td>
          <td class="num"><button class="btn small" data-edit-task="${item.id}" type="button">Editar</button></td>
        </tr>`).join("")}
      </tbody></table>`
      : `<div class="empty"><strong>Nenhuma pendência</strong>Registre o que ainda falta neste processo.</div>`;
    const history = process.history.length
      ? `<ul class="history">${process.history.map((item) => `<li><time>${esc(fmtDateTime(item.created_at))}</time>${esc(item.message)}</li>`).join("")}</ul>`
      : `<div class="empty">Sem histórico.</div>`;
    const editor = editing ? editForm() : viewBlocks(voyage, shared);
    main.innerHTML = `
      <div class="page-head">
        <div>
          <button class="btn ghost small" id="back" type="button">← Processos</button>
          <h1 class="mono" style="margin-top:8px">${esc(process.code)}</h1>
          <p>${esc(clientName(process))} · ${esc(process.responsible || "Sem responsável")}</p>
        </div>
        <div class="row">
          ${editing ? "" : `<button class="btn" id="edit" type="button">Editar</button>`}
          <button class="btn" id="duplicate" type="button">Duplicar</button>
          ${process.status === "Closed" ? "" : `<button class="btn danger" id="close" type="button">Encerrar</button>`}
        </div>
      </div>
      ${banner}
      <div class="stepper" style="margin-bottom:14px">${stepper}</div>
      ${editor}
      <section class="card" style="margin-top:12px">
        <div class="card-head"><h2>Containers</h2><button class="btn small" id="add-container" type="button">Adicionar</button></div>
        ${containers}
      </section>
      <div class="split" style="margin-top:12px">
        <section class="card"><div class="card-head"><h2>Documentos</h2><button class="btn small" id="add-doc" type="button">Anexar</button></div>${documents}</section>
        <section class="card"><div class="card-head"><h2>Pendências</h2><button class="btn small" id="add-task" type="button">Nova</button></div>${tasks}</section>
      </div>
      <section class="card" style="margin-top:12px"><div class="card-head"><h2>Histórico</h2></div><div class="card-body">${history}</div></section>`;
    bind();
  };

  function viewBlocks(voyage, shared) {
    return `
      <div class="split">
        <section class="card"><div class="card-head"><h2>Embarque</h2>${voyage ? `<button class="btn small" id="edit-voyage" type="button">Editar viagem</button>` : ""}</div>
          <div class="card-body">
            <div class="kv">
              <span>HBL</span><strong class="mono">${esc(process.hbl || "—")}</strong>
              <span>MBL</span><strong class="mono">${esc(process.mbl || "—")}</strong>
              <span>Booking</span><strong class="mono">${esc(process.booking || "—")}</strong>
              <span>Navio</span><strong>${esc(process.vessel_name || "—")}</strong>
              <span>Voyage</span><strong class="mono">${esc(process.voyage_number || "—")}</strong>
              <span>Carrier</span><strong>${esc(process.carrier || "—")}</strong>
              <span>POL</span><strong>${esc(process.pol || "—")}</strong>
              <span>POD</span><strong>${esc(process.pod || "—")}</strong>
              <span>ETD</span><strong>${fmtDate(process.etd)}</strong>
              <span>ETA</span><strong>${fmtDate(process.eta)}</strong>
              <span>ATD</span><strong>${fmtDate(process.atd)}</strong>
              <span>ATA</span><strong>${fmtDate(process.ata)}</strong>
            </div>
            ${process.pol || process.pod ? `<p class="route">${esc(process.pol || "?")} → ${esc(process.pod || "?")}</p>` : ""}
            ${shared}
          </div>
        </section>
        <div class="stack">
          <section class="card"><div class="card-head"><h2>Freight</h2></div><div class="card-body">
            <p class="freight-type">${esc(process.freight_type || "Não informado")}</p>
            <p>${esc(fmtMoney(process.freight_amount, process.freight_currency) || "Valor não informado")}</p>
            <p class="muted">${esc(process.freight_notes || "")}</p>
          </div></section>
          <section class="card"><div class="card-body">
            <div class="kv">
              <span>Operação</span><strong>${esc(labelOperation(process.operation_type))}</strong>
              <span>Status</span><strong><span class="badge ${statusClass(process.status)}">${esc(labelProcess(process.status))}</span></strong>
              <span>Cliente</span><strong>${esc(process.client_name)}</strong>
            </div>
            ${process.notes ? `<p class="muted" style="margin-bottom:0">${esc(process.notes)}</p>` : ""}
          </div></section>
        </div>
      </div>`;
  }

  function editForm() {
    const clientOptions = clients.items.map((item) => [item.id, item.legal_name]);
    if (!clientOptions.some(([id]) => id === process.client_id)) {
      clientOptions.unshift([process.client_id, process.client_name]);
    }
    const voyageOptions = voyages.items.map((item) => [item.id, `${item.vessel_name} · ${item.voyage_number} · ${item.pol || "?"} → ${item.pod || "?"}`]);
    if (process.voyage && !voyageOptions.some(([id]) => id === process.voyage.id)) {
      voyageOptions.unshift([process.voyage.id, `${process.voyage.vessel_name} · ${process.voyage.voyage_number}`]);
    }
    return `
      <form id="edit-form" class="card"><div class="card-head"><h2>Editar processo</h2></div><div class="card-body form-grid">
        <label class="field">Cliente<select name="client_id">${options(clientOptions, process.client_id)}</select></label>
        <label class="field">Tipo<select name="operation_type">${options([["import", "Importação"], ["export", "Exportação"]], process.operation_type)}</select></label>
        <label class="field">Responsável<input name="responsible" value="${esc(process.responsible)}" list="responsibles" /></label>
        <label class="field">Viagem<select name="voyage_id">${options(voyageOptions, process.voyage_id || "", "Sem viagem")}</select></label>
        <label class="field">HBL<input name="hbl" class="mono" value="${esc(process.hbl)}" /></label>
        <label class="field">MBL<input name="mbl" class="mono" value="${esc(process.mbl)}" /></label>
        <label class="field">Booking<input name="booking" class="mono" value="${esc(process.booking)}" /></label>
        <label class="field">Freight<select name="freight_type">${options([["Prepaid", "Prepaid"], ["Collect", "Collect"]], process.freight_type || "", "Não informado")}</select></label>
        <label class="field">Moeda<select name="freight_currency">${options(CURRENCIES.map((item) => [item, item]), process.freight_currency || "USD", "—")}</select></label>
        <label class="field">Valor<input name="freight_amount" value="${esc(moneyInput(process.freight_amount))}" /></label>
        <label class="field span-2">Observações do frete<input name="freight_notes" value="${esc(process.freight_notes)}" /></label>
        <label class="field span-2">Observações<textarea name="notes">${esc(process.notes)}</textarea></label>
        <div class="span-2 row">
          <button class="btn primary" type="submit">Salvar</button>
          <button class="btn" id="cancel-edit" type="button">Cancelar</button>
        </div>
      </div><datalist id="responsibles">${suggestions.responsibles.map((name) => `<option value="${esc(name)}"></option>`).join("")}</datalist></form>`;
  }

  function bind() {
    main.querySelector("#back").addEventListener("click", () => go(sessionStorage.getItem("processes-back") || "#/processes"));
    main.querySelector("#edit")?.addEventListener("click", () => { editing = true; draw(); });
    main.querySelector("#cancel-edit")?.addEventListener("click", () => { editing = false; draw(); });
    main.querySelectorAll("[data-status]").forEach((button) => button.addEventListener("click", () => changeStatus(button.dataset.status)));
    main.querySelector("#duplicate").addEventListener("click", duplicate);
    main.querySelector("#close")?.addEventListener("click", closeProcess);
    main.querySelector("#edit-voyage")?.addEventListener("click", editVoyage);
    main.querySelector("#add-container").addEventListener("click", () => containerModal());
    main.querySelectorAll("[data-edit-container]").forEach((button) => button.addEventListener("click", () => {
      containerModal(process.containers.find((item) => item.id === button.dataset.editContainer));
    }));
    main.querySelector("#add-task").addEventListener("click", () => taskModal());
    main.querySelectorAll("[data-edit-task]").forEach((button) => button.addEventListener("click", () => {
      taskModal(process.tasks.find((item) => item.id === button.dataset.editTask));
    }));
    main.querySelector("#add-doc").addEventListener("click", documentModal);
    main.querySelectorAll("[data-open-doc]").forEach((button) => button.addEventListener("click", async () => {
      try {
        await api.post(`/api/documents/${button.dataset.openDoc}/open`);
      } catch (error) {
        showError(error);
      }
    }));
    main.querySelector("#edit-form")?.addEventListener("submit", saveEdit);
  }

  async function reload() {
    process = await api.get(`/api/processes/${encodeURIComponent(process.code)}`);
    editing = false;
    draw();
  }

  async function changeStatus(status) {
    if (status === process.status) return;
    if (editing) {
      toast("Salve ou cancele a edição antes de mudar o status.", "error");
      return;
    }
    const accepted = await confirmDialog({
      title: "Alterar status",
      message: `Mudar de ${labelProcess(process.status)} para ${labelProcess(status)}?`,
      confirmLabel: "Alterar status",
    });
    if (!accepted) return;
    try {
      await api.put(`/api/processes/${process.code}`, { status });
      toast("Status atualizado.");
      await reload();
    } catch (error) {
      showError(error);
    }
  }

  async function saveEdit(event) {
    event.preventDefault();
    const values = formValues(event.target);
    const payload = {
      client_id: values.client_id,
      operation_type: values.operation_type,
      responsible: values.responsible,
      notes: values.notes,
      hbl: values.hbl,
      mbl: values.mbl,
      booking: values.booking,
      voyage_id: values.voyage_id || null,
      freight_type: values.freight_type || null,
      freight_currency: values.freight_currency,
      freight_amount: values.freight_amount || null,
      freight_notes: values.freight_notes,
    };
    try {
      const saved = await saveProcess(`/api/processes/${process.code}`, payload, (path, body) => api.put(path, body));
      if (!saved) return;
      toast("Processo salvo.");
      process = saved;
      editing = false;
      draw();
    } catch (error) {
      showError(error);
    }
  }

  async function duplicate() {
    const accepted = await confirmDialog({
      title: "Duplicar processo",
      message: "O novo processo nasce em rascunho, com o mesmo cliente, a mesma viagem e o mesmo frete. HBL, MBL, booking, containers, documentos e pendências não são copiados.",
      confirmLabel: "Duplicar",
    });
    if (!accepted) return;
    try {
      const copy = await api.post(`/api/processes/${process.code}/duplicate`);
      toast(`${copy.code} criado a partir de ${process.code}.`);
      go(`#/processes/${copy.code}`);
    } catch (error) {
      showError(error);
    }
  }

  async function closeProcess() {
    const accepted = await confirmDialog({
      title: "Encerrar processo",
      message: `Encerrar ${process.code}? O status passa para Encerrado. Você ainda pode reabri-lo pelo fluxo de status.`,
      confirmLabel: "Encerrar",
      danger: true,
    });
    if (!accepted) return;
    try {
      await api.post(`/api/processes/${process.code}/close`);
      toast("Processo encerrado.");
      await reload();
    } catch (error) {
      showError(error);
    }
  }

  function editVoyage() {
    const voyage = process.voyage;
    openModal({
      title: "Editar viagem",
      content: `<form id="voyage-form" class="form-grid">
        <label class="field">Navio<input name="vessel_name" value="${esc(voyage.vessel_name)}" required /></label>
        <label class="field">Voyage<input name="voyage_number" value="${esc(voyage.voyage_number)}" required /></label>
        <label class="field">Carrier<input name="carrier" value="${esc(voyage.carrier)}" /></label>
        <label class="field">POL<input name="pol" value="${esc(voyage.pol)}" /></label>
        <label class="field">POD<input name="pod" value="${esc(voyage.pod)}" /></label>
        <label class="field">ETD<input name="etd" type="date" value="${esc(voyage.etd || "")}" /></label>
        <label class="field">ETA<input name="eta" type="date" value="${esc(voyage.eta || "")}" /></label>
        <label class="field">ATD<input name="atd" type="date" value="${esc(voyage.atd || "")}" /></label>
        <label class="field">ATA<input name="ata" type="date" value="${esc(voyage.ata || "")}" /></label>
        <label class="field span-2">Observações<textarea name="notes">${esc(voyage.notes || "")}</textarea></label>
        <div class="span-2"><button class="btn primary" type="submit">Salvar viagem</button></div>
      </form>`,
    });
    document.getElementById("voyage-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const values = formValues(event.target);
      try {
        const saved = await saveVoyage(voyage.id, {
          ...values,
          etd: values.etd || null,
          eta: values.eta || null,
          atd: values.atd || null,
          ata: values.ata || null,
        });
        if (!saved) return;
        toast("Viagem atualizada.");
        document.getElementById("modal-root").innerHTML = "";
        await reload();
      } catch (error) {
        showError(error);
      }
    });
  }

  function containerModal(current) {
    openModal({
      title: current ? "Editar container" : "Adicionar container",
      content: `<form id="container-form" class="form-grid">
        <label class="field">Número<input name="number" class="mono" value="${esc(current?.number || "")}" required /></label>
        <label class="field">Tipo<select name="type">${options(CONTAINER_TYPES, current?.type || "40HC")}</select></label>
        <label class="field">Peso (kg)<input name="weight_kg" value="${esc(current?.weight_kg ?? "")}" /></label>
        <label class="field">Volume (m³)<input name="volume_cbm" value="${esc(current?.volume_cbm ?? "")}" /></label>
        <label class="field">Lacre<input name="seal" value="${esc(current?.seal || "")}" /></label>
        <label class="field">Status<select name="status">${options(CONTAINER_STATUSES, current?.status || "Booked")}</select></label>
        <label class="field">Retirada<input name="pickup_date" type="date" value="${esc(current?.pickup_date || "")}" /></label>
        <label class="field">Devolução<input name="return_date" type="date" value="${esc(current?.return_date || "")}" /></label>
        <label class="field span-2">Observações<textarea name="notes">${esc(current?.notes || "")}</textarea></label>
        <div class="span-2 row">
          <button class="btn primary" type="submit">Salvar</button>
          ${current ? '<button class="btn danger" id="delete-container" type="button">Remover</button>' : ""}
        </div>
      </form>`,
    });
    document.getElementById("container-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const values = formValues(event.target);
      const payload = {
        ...values,
        weight_kg: values.weight_kg || null,
        volume_cbm: values.volume_cbm || null,
        pickup_date: values.pickup_date || null,
        return_date: values.return_date || null,
      };
      try {
        if (current) await api.put(`/api/containers/${current.id}`, payload);
        else await api.post(`/api/processes/${process.code}/containers`, payload);
        toast("Container salvo.");
        document.getElementById("modal-root").innerHTML = "";
        await reload();
      } catch (error) {
        showError(error);
      }
    });
    document.getElementById("delete-container")?.addEventListener("click", async () => {
      const accepted = window.confirm(`Remover o container ${current.number}?`);
      if (!accepted) return;
      try {
        await api.del(`/api/containers/${current.id}`);
        toast("Container removido.");
        document.getElementById("modal-root").innerHTML = "";
        await reload();
      } catch (error) {
        showError(error);
      }
    });
  }

  function taskModal(current) {
    openModal({
      title: current ? "Editar pendência" : "Nova pendência",
      content: `<form id="task-form" class="form-grid">
        <label class="field span-2">Título<input name="title" value="${esc(current?.title || "")}" required /></label>
        <label class="field span-2">Descrição<textarea name="description">${esc(current?.description || "")}</textarea></label>
        <label class="field">Status<select name="status">${options(TASK_STATUSES, current?.status || "Open")}</select></label>
        <label class="field">Responsável<input name="responsible" value="${esc(current?.responsible || process.responsible || "")}" list="task-people" /></label>
        <label class="field">Prazo<input name="due_date" type="date" value="${esc(current?.due_date || "")}" /></label>
        <div class="span-2 row">
          <button class="btn primary" type="submit">Salvar</button>
          ${current ? '<button class="btn danger" id="delete-task" type="button">Remover</button>' : ""}
        </div>
        <datalist id="task-people">${suggestions.responsibles.map((name) => `<option value="${esc(name)}"></option>`).join("")}</datalist>
      </form>`,
    });
    document.getElementById("task-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const values = formValues(event.target);
      const payload = { ...values, due_date: values.due_date || null };
      try {
        if (current) await api.put(`/api/tasks/${current.id}`, payload);
        else await api.post(`/api/processes/${process.code}/tasks`, payload);
        toast("Pendência salva.");
        document.getElementById("modal-root").innerHTML = "";
        await reload();
      } catch (error) {
        showError(error);
      }
    });
    document.getElementById("delete-task")?.addEventListener("click", async () => {
      if (!window.confirm(`Remover a pendência "${current.title}"?`)) return;
      try {
        await api.del(`/api/tasks/${current.id}`);
        document.getElementById("modal-root").innerHTML = "";
        await reload();
      } catch (error) {
        showError(error);
      }
    });
  }

  function documentModal() {
    openModal({
      title: "Anexar documento",
      content: `<form id="doc-form" class="form-grid">
        <label class="field span-2">Arquivo<input name="file" type="file" required /></label>
        <label class="field">Tipo<select name="doc_type">${options(DOC_TYPES.map((item) => [item, item]), "Outros")}</select></label>
        <label class="field">Nome<input name="name" placeholder="Usa o nome do arquivo se ficar vazio" /></label>
        <label class="field span-2">Observação<input name="notes" /></label>
        <div class="span-2"><button class="btn primary" type="submit">Anexar</button></div>
      </form>`,
    });
    document.getElementById("doc-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.target;
      const file = form.file.files[0];
      if (!file) return;
      const data = new FormData();
      data.append("file", file);
      data.append("doc_type", form.doc_type.value);
      data.append("name", form.name.value);
      data.append("notes", form.notes.value);
      try {
        await api.upload(`/api/processes/${process.code}/documents`, data);
        toast("Documento anexado.");
        document.getElementById("modal-root").innerHTML = "";
        await reload();
      } catch (error) {
        showError(error);
      }
    });
  }

  draw();
}
