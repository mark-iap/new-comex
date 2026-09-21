import { api } from "../api.js";
import {
  CONTAINER_STATUSES,
  CONTAINER_TYPES,
  CURRENCIES,
  PROCESS_STATUSES,
  esc,
  options,
} from "../format.js";
import { formValues, go, showError, toast } from "../ui.js";

export async function viewProcessNew(main) {
  const [clients, voyages, suggestions] = await Promise.all([
    api.get("/api/clients?page_size=200"),
    api.get("/api/voyages?page_size=200"),
    api.get("/api/suggestions"),
  ]);
  const clientOptions = clients.items.map((item) => [item.id, item.trade_name ? `${item.trade_name} · ${item.legal_name}` : item.legal_name]);
  const voyageOptions = voyages.items.map((item) => [item.id, `${item.vessel_name} · ${item.voyage_number} · ${item.pol || "?"} → ${item.pod || "?"}`]);
  main.innerHTML = `
    <div class="page-head"><div><h1>Novo processo</h1><p>O código PROC é gerado ao salvar.</p></div></div>
    <form id="process-form" class="stack">
      <section class="card"><div class="card-head"><h2>Identificação</h2></div><div class="card-body form-grid">
        <label class="field">Cliente
          <select name="client_id">${options([["__new__", "Cadastrar novo cliente"], ...clientOptions], "", "Selecione")}</select>
        </label>
        <label class="field">Tipo de operação
          <select name="operation_type">${options([["import", "Importação"], ["export", "Exportação"]], "import")}</select>
        </label>
        <div id="new-client" class="span-2 form-grid hidden">
          <label class="field">Razão social<input name="legal_name" /></label>
          <label class="field">Nome fantasia<input name="trade_name" /></label>
          <label class="field">CNPJ<input name="tax_id" /></label>
          <label class="field">Contato<input name="contact_name" /></label>
          <label class="field">E-mail<input name="email" type="email" /></label>
          <label class="field">Telefone<input name="phone" /></label>
        </div>
        <label class="field">Status inicial
          <select name="status">${options(PROCESS_STATUSES, "Draft")}</select>
        </label>
        <label class="field">Responsável
          <input name="responsible" list="responsibles" />
        </label>
        <label class="field span-2">Observações<textarea name="notes"></textarea></label>
      </div></section>
      <section class="card"><div class="card-head"><h2>Documentação</h2></div><div class="card-body form-grid">
        <label class="field">HBL<input name="hbl" class="mono" /></label>
        <label class="field">MBL<input name="mbl" class="mono" /></label>
        <label class="field">Booking<input name="booking" class="mono" /></label>
      </div></section>
      <section class="card"><div class="card-head"><h2>Embarque</h2></div><div class="card-body form-grid">
        <label class="field span-2">Viagem
          <select name="voyage_id">${options([["__new__", "Cadastrar nova viagem"], ...voyageOptions], "", "Sem viagem por enquanto")}</select>
        </label>
        <div id="new-voyage" class="span-2 form-grid hidden">
          <label class="field">Navio<input name="vessel_name" /></label>
          <label class="field">Voyage<input name="voyage_number" class="mono" /></label>
          <label class="field">Carrier<input name="carrier" /></label>
          <label class="field">POL<input name="pol" /></label>
          <label class="field">POD<input name="pod" /></label>
          <label class="field">ETD<input name="etd" type="date" /></label>
          <label class="field">ETA<input name="eta" type="date" /></label>
        </div>
      </div></section>
      <section class="card"><div class="card-head"><h2>Freight</h2></div><div class="card-body form-grid">
        <label class="field">Tipo
          <select name="freight_type">${options([["Prepaid", "Prepaid"], ["Collect", "Collect"]], "", "Não informado")}</select>
        </label>
        <label class="field">Moeda<select name="freight_currency">${options(CURRENCIES.map((item) => [item, item]), "USD", "—")}</select></label>
        <label class="field">Valor<input name="freight_amount" placeholder="0,00" /></label>
        <label class="field">Observações do frete<input name="freight_notes" /></label>
      </div></section>
      <section class="card"><div class="card-head"><h2>Container inicial</h2><span class="help">Opcional. Outros containers entram no processo.</span></div><div class="card-body form-grid">
        <label class="field">Número<input name="container_number" class="mono" placeholder="MSCU1234567" /></label>
        <label class="field">Tipo<select name="container_type">${options(CONTAINER_TYPES, "40HC")}</select></label>
        <label class="field">Peso (kg)<input name="weight_kg" /></label>
        <label class="field">Volume (m³)<input name="volume_cbm" /></label>
        <label class="field">Lacre<input name="seal" /></label>
        <label class="field">Status<select name="container_status">${options(CONTAINER_STATUSES, "Booked")}</select></label>
      </div></section>
      <div class="row">
        <button class="btn primary" type="submit">Salvar processo</button>
        <button class="btn" type="button" id="cancel">Cancelar</button>
      </div>
      <datalist id="responsibles">${suggestions.responsibles.map((name) => `<option value="${esc(name)}"></option>`).join("")}</datalist>
    </form>`;
  const form = main.querySelector("#process-form");
  const clientSelect = form.client_id;
  const voyageSelect = form.voyage_id;
  const toggle = () => {
    main.querySelector("#new-client").classList.toggle("hidden", clientSelect.value !== "__new__");
    main.querySelector("#new-voyage").classList.toggle("hidden", voyageSelect.value !== "__new__");
  };
  clientSelect.addEventListener("change", toggle);
  voyageSelect.addEventListener("change", toggle);
  main.querySelector("#cancel").addEventListener("click", () => go("#/processes"));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = formValues(form);
    const payload = {
      operation_type: values.operation_type,
      status: values.status,
      responsible: values.responsible,
      notes: values.notes,
      hbl: values.hbl,
      mbl: values.mbl,
      booking: values.booking,
      freight_type: values.freight_type || null,
      freight_currency: values.freight_currency,
      freight_amount: values.freight_amount || null,
      freight_notes: values.freight_notes,
    };
    if (values.client_id === "__new__") {
      if (!values.legal_name.trim()) {
        toast("Informe a razão social do cliente.", "error");
        return;
      }
      payload.client = {
        legal_name: values.legal_name,
        trade_name: values.trade_name,
        tax_id: values.tax_id,
        contact_name: values.contact_name,
        email: values.email,
        phone: values.phone,
      };
    } else if (values.client_id) {
      payload.client_id = values.client_id;
    } else {
      toast("Selecione ou cadastre o cliente.", "error");
      return;
    }
    if (values.voyage_id === "__new__") {
      if (!values.vessel_name.trim() || !values.voyage_number.trim()) {
        toast("Informe navio e voyage.", "error");
        return;
      }
      payload.voyage = {
        vessel_name: values.vessel_name,
        voyage_number: values.voyage_number,
        carrier: values.carrier,
        pol: values.pol,
        pod: values.pod,
        etd: values.etd || null,
        eta: values.eta || null,
      };
    } else if (values.voyage_id) {
      payload.voyage_id = values.voyage_id;
    }
    if (values.container_number.trim()) {
      payload.containers = [{
        number: values.container_number,
        type: values.container_type,
        weight_kg: values.weight_kg || null,
        volume_cbm: values.volume_cbm || null,
        seal: values.seal,
        status: values.container_status,
      }];
    }
    try {
      const created = await api.post("/api/processes", payload);
      toast(`${created.code} criado.`);
      go(`#/processes/${created.code}`);
    } catch (error) {
      showError(error);
    }
  });
}
