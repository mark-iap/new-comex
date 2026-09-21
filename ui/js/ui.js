import { ApiError } from "./api.js";
import { esc } from "./format.js";

export function go(hash) {
  if (location.hash === hash) {
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    return;
  }
  location.hash = hash;
}

export function toast(message, type = "ok") {
  const root = document.getElementById("toasts");
  const item = document.createElement("div");
  item.className = `toast ${type === "error" ? "error" : ""}`;
  item.textContent = message;
  root.appendChild(item);
  setTimeout(() => item.remove(), 3600);
}

export function closeModal() {
  document.getElementById("modal-root").innerHTML = "";
}

export function openModal({ title, content, footer }) {
  const root = document.getElementById("modal-root");
  root.innerHTML = `
    <div class="modal-root">
      <div class="backdrop" data-close="1"></div>
      <div class="modal" role="dialog" aria-modal="true">
        <header>
          <h3>${esc(title)}</h3>
          <button class="btn ghost small" data-close="1" type="button">Fechar</button>
        </header>
        <div class="content">${content}</div>
        ${footer ? `<footer>${footer}</footer>` : ""}
      </div>
    </div>`;
  root.querySelectorAll("[data-close]").forEach((element) => {
    element.addEventListener("click", closeModal);
  });
  const field = root.querySelector("input, select, textarea");
  if (field) field.focus();
  return root.querySelector(".modal");
}

export function confirmDialog({ title, message, confirmLabel = "Confirmar", danger = false }) {
  return new Promise((resolve) => {
    const modal = openModal({
      title,
      content: `<p style="margin:0; white-space:pre-wrap">${esc(message)}</p>`,
      footer: `
        <button class="btn" type="button" data-answer="0">Cancelar</button>
        <button class="btn ${danger ? "danger" : "primary"}" type="button" data-answer="1">${esc(confirmLabel)}</button>`,
    });
    modal.parentElement.querySelectorAll("[data-close]").forEach((element) => {
      element.addEventListener("click", () => resolve(false));
    });
    modal.querySelectorAll("[data-answer]").forEach((button) => {
      button.addEventListener("click", () => {
        const accepted = button.dataset.answer === "1";
        closeModal();
        resolve(accepted);
      });
    });
  });
}

export async function saveProcess(path, payload, request) {
  try {
    return await request(path, payload);
  } catch (error) {
    if (!(error instanceof ApiError) || error.code !== "document_change_confirmation_required") throw error;
    const changes = (error.payload.changes || []).map((change) => `${change.field}: ${change.from} → ${change.to}`).join("\n");
    const accepted = await confirmDialog({
      title: "Alterar HBL ou MBL?",
      message: `Esses documentos já estavam preenchidos.\n\n${changes}`,
      confirmLabel: "Confirmar alteração",
      danger: true,
    });
    if (!accepted) return null;
    return request(path, { ...payload, confirm_document_change: true });
  }
}

export async function saveVoyage(id, payload) {
  const { api } = await import("./api.js");
  try {
    return await api.put(`/api/voyages/${id}`, payload);
  } catch (error) {
    if (!(error instanceof ApiError) || error.code !== "voyage_shared_confirmation_required") throw error;
    const count = error.payload.process_count || "outros";
    const accepted = await confirmDialog({
      title: "Viagem compartilhada",
      message: `Esta viagem está ligada a ${count} processos. A alteração vale para todos eles.`,
      confirmLabel: "Alterar a viagem",
    });
    if (!accepted) return null;
    return api.put(`/api/voyages/${id}`, { ...payload, confirm_shared: true });
  }
}

export function formValues(form) {
  return Object.fromEntries(new FormData(form).entries());
}

export function showError(error) {
  toast(error?.message || "Não foi possível concluir a operação.", "error");
}
