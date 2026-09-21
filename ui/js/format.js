export const PROCESS_STATUSES = [
  ["Draft", "Rascunho"],
  ["Booked", "Reservado"],
  ["Shipped", "Embarcado"],
  ["In Transit", "Em trânsito"],
  ["Arrived", "Chegou"],
  ["Released", "Liberado"],
  ["Delivered", "Entregue"],
  ["Closed", "Encerrado"],
];

export const CONTAINER_STATUSES = [
  ["Booked", "Reservado"],
  ["Loaded", "Carregado"],
  ["On Water", "No mar"],
  ["Arrived", "Chegou"],
  ["Released", "Liberado"],
  ["Delivered", "Entregue"],
];

export const CONTAINER_TYPES = [
  ["20GP", "20GP"],
  ["40GP", "40GP"],
  ["40HC", "40HC"],
  ["20RF", "20RF"],
  ["40RF", "40RF"],
  ["Other", "Outros"],
];

export const TASK_STATUSES = [
  ["Open", "Aberta"],
  ["In Progress", "Em andamento"],
  ["Done", "Concluída"],
];

export const FILTERS = [
  ["all", "Todos"],
  ["today", "Hoje"],
  ["next7", "Próximos 7 dias"],
  ["in_transit", "Em trânsito"],
  ["arriving", "Chegando"],
  ["pending", "Pendências"],
  ["closed", "Encerrados"],
];

export const CURRENCIES = ["USD", "EUR", "BRL", "CNY", "GBP"];

const PROCESS_LABELS = Object.fromEntries(PROCESS_STATUSES);
const CONTAINER_LABELS = Object.fromEntries(CONTAINER_STATUSES);
const TASK_LABELS = Object.fromEntries(TASK_STATUSES);
const TYPE_LABELS = Object.fromEntries(CONTAINER_TYPES);

export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[char]));
}

export function labelProcess(status) {
  return PROCESS_LABELS[status] || status || "—";
}

export function labelContainer(status) {
  return CONTAINER_LABELS[status] || status || "—";
}

export function labelTask(status) {
  return TASK_LABELS[status] || status || "—";
}

export function labelType(type) {
  return TYPE_LABELS[type] || type || "—";
}

export function labelOperation(value) {
  return value === "export" ? "Exportação" : value === "import" ? "Importação" : "—";
}

export function statusClass(status) {
  return "st-" + String(status || "draft").toLowerCase().replace(/\s+/g, "");
}

export function taskClass(status) {
  if (status === "Done") return "task-done";
  if (status === "In Progress") return "task-progress";
  return "task-open";
}

export function fmtDate(value) {
  if (!value) return "—";
  const [year, month, day] = String(value).slice(0, 10).split("-");
  if (!year || !month || !day) return esc(value);
  return `${day}/${month}/${year}`;
}

export function fmtDateTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

export function fmtMoney(amount, currency) {
  if (amount === null || amount === undefined || amount === "") return "";
  const formatted = Number(amount).toLocaleString("pt-BR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${currency || ""} ${formatted}`.trim();
}

export function moneyInput(amount) {
  if (amount === null || amount === undefined || amount === "") return "";
  return Number(amount).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function fmtQty(value, suffix) {
  if (value === null || value === undefined || value === "") return "—";
  const formatted = Number(value).toLocaleString("pt-BR", { maximumFractionDigits: 3 });
  return suffix ? `${formatted} ${suffix}` : formatted;
}

export function fmtSize(bytes) {
  if (bytes === null || bytes === undefined) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function clientName(item) {
  return item?.client_trade_name || item?.trade_name || item?.client_name || item?.legal_name || "—";
}

export function freightText(item) {
  if (!item?.freight_type && !item?.freight_amount) return "—";
  const amount = fmtMoney(item.freight_amount, item.freight_currency);
  return amount ? `${item.freight_type} · ${amount}` : item.freight_type || "—";
}

export function options(pairs, selected, placeholder) {
  const head = placeholder !== undefined ? `<option value="">${esc(placeholder)}</option>` : "";
  return head + pairs.map(([value, label]) => {
    const current = selected === value ? " selected" : "";
    return `<option value="${esc(value)}"${current}>${esc(label)}</option>`;
  }).join("");
}

export function queryString(params) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, value);
  });
  const text = search.toString();
  return text ? `?${text}` : "";
}
