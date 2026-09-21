import { api } from "../api.js";
import { esc, fmtSize } from "../format.js";
import { confirmDialog, showError, toast } from "../ui.js";

export async function viewSettings(main) {
  const data = await api.get("/api/settings");
  main.innerHTML = `
    <div class="page-head"><div><h1>Configurações</h1><p>New Comex ${esc(data.version)} · tudo fica neste computador.</p></div></div>
    <div class="split">
      <section class="card"><div class="card-head"><h2>Dados locais</h2><button class="btn small" id="open" type="button">Abrir pasta</button></div>
        <div class="card-body">
          <div class="kv">
            <span>Pasta</span><strong>${esc(data.data_dir)}</strong>
            <span>Banco</span><strong>${esc(data.db_path)}</strong>
            <span>Tamanho</span><strong>${esc(fmtSize(data.db_size_bytes))}</strong>
            <span>Processos</span><strong>${data.counts.processes}</strong>
            <span>Demo</span><strong>${data.counts.demo_processes}</strong>
            <span>Clientes</span><strong>${data.counts.clients}</strong>
            <span>Viagens</span><strong>${data.counts.voyages}</strong>
            <span>Containers</span><strong>${data.counts.containers}</strong>
            <span>Documentos</span><strong>${data.counts.documents}</strong>
            <span>Pendências</span><strong>${data.counts.tasks}</strong>
          </div>
        </div>
      </section>
      <section class="card"><div class="card-head"><h2>Demonstração</h2></div><div class="card-body stack">
        <p class="muted">Os exemplos ficam marcados como demo e podem ser removidos sem apagar o que você cadastrou.</p>
        <div class="row">
          <button class="btn primary" id="load" type="button">Carregar demonstração</button>
          <button class="btn danger" id="clear" type="button">Remover demonstração</button>
        </div>
      </div></section>
    </div>
    <section class="card" style="margin-top:12px"><div class="card-head"><h2>Limites desta versão</h2></div><div class="card-body">
      <p>Um HBL e um MBL por processo. Sem financeiro, sem tracking de navio, sem integração externa e sem controle de usuários. A busca é local e não depende de internet.</p>
    </div></section>`;
  main.querySelector("#open").addEventListener("click", async () => {
    try { await api.post("/api/settings/open-folder"); } catch (error) { showError(error); }
  });
  main.querySelector("#load").addEventListener("click", async () => {
    try {
      const result = await api.post("/api/demo/load");
      toast(result.message);
      await viewSettings(main);
    } catch (error) {
      showError(error);
    }
  });
  main.querySelector("#clear").addEventListener("click", async () => {
    const accepted = await confirmDialog({
      title: "Remover demonstração",
      message: "Os processos, clientes e viagens marcados como demo serão apagados. Cadastros feitos por você permanecem.",
      confirmLabel: "Remover demo",
      danger: true,
    });
    if (!accepted) return;
    try {
      const result = await api.post("/api/demo/clear");
      toast(result.message);
      await viewSettings(main);
    } catch (error) {
      showError(error);
    }
  });
}
