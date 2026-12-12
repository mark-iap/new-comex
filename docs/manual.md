# Manual de uso

A apresentação do projeto, para quem está avaliando o repositório, está no [README](../README.md). Este texto é o manual da operação.

Programa desktop para a operação de um agente de carga / NVOCC. A unidade do sistema é o **processo** marítimo: HBL, MBL, booking, navio, voyage, container, cliente, datas, frete prepaid/collect, documentos, pendências e status.

A V1 responde, na mesma tela, o que o operador precisa saber ao abrir um processo: qual é o processo, qual o HBL/MBL, que navio e voyage, qual o container, quando chega, se o frete é prepaid ou collect, o que está pendente e onde estão os documentos.

## Instalação

Requisitos: Python 3.11 ou superior e, no Windows, o WebView2 (já presente no Windows 10/11 atualizado). Não é necessária internet depois que as dependências estão instaladas.

No PowerShell, na pasta do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

Ou apenas:

```powershell
.\run.ps1
```

O script cria o ambiente virtual na primeira execução e abre o programa.

## Execução

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m newcomex
```

Atalhos:

```powershell
.\.venv\Scripts\python -m newcomex --server-only
.\.venv\Scripts\python -m newcomex --seed
.\.venv\Scripts\python -m newcomex --data .\dados
```

- Sem argumentos, abre a janela desktop.
- `--server-only` sobe a interface em `http://127.0.0.1:8756` (ou na próxima porta livre) para uso no navegador desta máquina.
- `--seed` carrega os dados de demonstração e encerra.
- `--data` define a pasta onde ficam o banco e os arquivos. O exemplo `.\dados` é só uma pasta local; o padrão é `data`, ao lado do projeto.

O servidor escuta apenas em `127.0.0.1`. As funções básicas não chamam rede.

A janela usa pywebview (WebView2). Se o componente gráfico não abrir, o programa tenta o Edge ou o Chrome em modo aplicativo, na mesma URL local.

## Estrutura do projeto

```text
src/newcomex/     API, regras, banco, importação e janela
ui/               interface (HTML, CSS e JavaScript)
tests/            testes de fluxo, validação, busca e importação
data/             criado na execução; não vai para o Git
docs/             manual e capturas da interface
```

Pastas de runtime:

```text
data/
  comex.db
  processes/
    PROC-2026-0001/
      documents/
```

## Banco

SQLite, arquivo `data/comex.db`, com estas tabelas:

- `clients`
- `voyages`
- `processes`
- `containers`
- `documents`
- `pending_items`
- `process_history`
- `counters` (sequência anual do código `PROC-AAAA-0001`)

O processo guarda um HBL e um MBL. Vários processos podem apontar para a mesma viagem (navio + voyage + POL + POD). Containers, documentos, pendências e histórico pertencem ao processo.

Status do processo: Rascunho, Reservado, Embarcado, Em trânsito, Chegou, Liberado, Entregue, Encerrado. A troca é manual.

Status do container: Reservado, Carregado, No mar, Chegou, Liberado, Entregue.

O número do container é validado no padrão ISO 6346 (4 letras, 7 números e dígito verificador). HBL e MBL já preenchidos só mudam depois de uma confirmação explícita. Alterar uma viagem ligada a mais de um processo também pede confirmação, porque a data vale para todos.

Datas são gravadas como `AAAA-MM-DD`. O frete é gravado em centavos.

Registros criados pela demonstração ficam com origem `demo` e podem ser apagados sem levar os cadastros feitos pelo operador. A importação marca origem `import`. O restante fica como `user`.

## Importação e exportação

Na lista de processos:

- **Importar** lê XLSX ou CSV (vírgula ou ponto e vírgula, UTF-8 ou Windows-1252).
- A primeira linha é o cabeçalho. O modelo em branco sai pelo botão **Baixar modelo**.
- Colunas reconhecidas: Processo, Cliente, HBL, MBL, Booking, Navio, Voyage, POL, POD, ETD, ETA, ATD, ATA, Container, Freight, Moeda, Valor, Status, Tipo, Responsável e Carrier.
- A pré-visualização mostra o que será criado, atualizado ou rejeitado. Nada é gravado antes do botão **Importar**.
- Linhas com o mesmo código de processo se juntam e somam containers.
- Um código vazio cria um processo novo. Um código existente atualiza só as colunas preenchidas e não apaga container que não veio na planilha.
- Viagem já existente é reaproveitada. Data que já estava preenchida não é sobrescrita pela planilha.
- **Exportar CSV** usa `;` e UTF-8 com BOM, para o Excel em português. **Exportar XLSX** usa as mesmas colunas. Os dois respeitam o filtro e a pesquisa da lista.

## Testes

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m pytest
```

Os testes cobrem o fluxo operacional (cliente, viagem, processo, HBL/MBL, container, documento, pendência, status, busca, exportação, encerramento e duplicação), a confirmação de alteração de HBL/MBL, a viagem compartilhada, a separação entre demo e dado real, a importação com pré-visualização e uma busca em 1.500 processos.

No GitHub Actions o mesmo `pytest` roda em Ubuntu, sem janela. O extra `desktop` (pywebview) não entra nessa instalação.

## Build desktop

Com as dependências instaladas:

```powershell
.\.venv\Scripts\python -m pip install pyinstaller
.\.venv\Scripts\pyinstaller --noconfirm --windowed --name "New Comex" --paths src --add-data "ui;ui" src\newcomex\__main__.py
```

O executável sai em `dist\New Comex\`. A pasta `data` é criada ao lado dele na primeira execução. O computador de destino precisa do WebView2.

Foi escolhida uma janela WebView2 com o backend Python no mesmo processo, em vez de Tauri ou Electron. O Tauri está disponível na máquina, mas empacotar o Python como sidecar deixaria a V1 mais pesada sem mudar o que o operador faz. Electron seria um navegador inteiro a mais. A interface e a API continuam locais e podem ser envolvidas por outro shell depois.

## Limitações conhecidas

- Um HBL e um MBL por processo. Não há consolidação de vários houses no mesmo master.
- Não há módulo financeiro, emissão fiscal, contabilidade nem ERP.
- Não há rastreio automático de navio, integração com terminal, Receita Federal ou outras APIs.
- Não há usuários, senha nem permissão. Quem abre o programa vê toda a base local.
- Documento é arquivo guardado e aberto no programa padrão. Não há OCR nem leitura do conteúdo.
- A exportação de uma vez vai até 10.000 processos do filtro atual.
- A lista de clientes e de viagens no formulário carrega até 200 registros; a pesquisa global continua achando o processo pelos nomes.

## Próximos passos

- Vários HBLs ligados ao mesmo MBL, sem mudar o identificador do processo.
- Consolidação e desconsolidação.
- Mais de um responsável com login simples, se a operação passar de uma mesa.
- Alertas de ETA e de pendência vencida na própria máquina.
- Sincronizar, se fizer sentido, o status do container com o status do processo.
- Empacotar o mesmo backend num shell Tauri quando a distribuição pedir um instalador sem Python aparente.
