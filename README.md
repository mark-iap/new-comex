# New Comex

**English summary.** Portfolio project for junior roles in Python, data, automation and AI. New Comex is a local desktop app for a freight forwarder / NVOCC: one maritime file holds the house and master B/L, booking, vessel and voyage, containers, prepaid or collect freight, documents and pending items. The sample data is fictional. Built with help from Cursor; the trade-domain rules are Marcelio de Freitas's. MIT license.

Programa de portfólio para uma vaga júnior em Python, dados, automação ou IA. O caso vem da mesa de um agente de carga: o processo marítimo precisa estar inteiro numa tela, e a planilha que chega do operacional não pode gravar nada antes de alguém ver o que vai mudar.

![Operação do New Comex com a demonstração fictícia: totais, próximas chegadas e pendências](docs/dashboard.png)

## O problema

Num NVOCC, o processo junta o que o operador pergunta ao abrir a pasta: qual é o HBL, qual é o MBL, que navio e voyage, qual container, quando chega, se o frete é prepaid ou collect, o que está pendente e onde está o documento. Isso hoje vive em planilha, e-mail e pasta de arquivo. Dá para operar, mas não dá para achar, e uma linha errada na planilha atualiza o processo sem avisar.

O New Comex guarda esse processo num SQLite local e trata a planilha como uma prévia: a tela mostra o que seria criado, atualizado ou rejeitado, e só grava no botão Importar.

## O que o projeto faz

- Valida o número do container no padrão ISO 6346 (4 letras, 7 números e dígito verificador).
- Valida CNPJ, com os dois dígitos, e recusa sequência repetida.
- Importa XLSX e CSV (vírgula ou ponto e vírgula, UTF-8 ou Windows-1252) e exporta nos dois formatos. A pré-visualização acontece antes de gravar.
- Busca por processo, HBL, MBL, booking, container, cliente, navio ou voyage.
- Mantém a demonstração separada do dado real. Limpar a demo apaga só o que tem origem `demo`. Importação fica como `import`, e o que o operador cadastrou fica como `user`.

A amostra sai de `src/newcomex/seed.py`. Clientes, BLs e navios são fictícios. O banco `data/comex.db` não vai para o Git.

![Processo da demonstração: HBL, MBL, navio, voyage, frete prepaid e containers](docs/processo.png)

## Arquitetura

A interface é HTML, CSS e JavaScript. Ela fala com uma API FastAPI na própria máquina. A janela, no Windows, é o pywebview com WebView2. Sem o componente gráfico, o mesmo endereço abre no navegador (`--server-only`). O servidor escuta só em `127.0.0.1`.

```mermaid
flowchart LR
  U[HTML local] --> A[FastAPI]
  A --> R[Regras]
  R --> Q[(SQLite)]
  P[Planilha XLSX/CSV] --> I[Prévia]
  I --> A
  Q --> X[Exportação]
  W[pywebview] --> U
```

| Módulo | Responsabilidade |
| --- | --- |
| `api.py` | Rotas locais: processo, busca, importação, exportação, demo |
| `processes.py` | Processo, status, histórico e duplicação |
| `voyages.py` | Navio, voyage, POL, POD e datas compartilhadas |
| `containers.py` | Container ligado ao processo |
| `validate.py` | ISO 6346, CNPJ, data, moeda e frete |
| `importer.py` | Cabeçalho, agrupamento, prévia e gravação |
| `exporter.py` | CSV com `;` e BOM, e XLSX, respeitando o filtro |
| `seed.py` | Demonstração fictícia, marcada como `demo` |
| `desktop.py` | Porta local e janela. Não entra nos testes |
| `ui/` | Telas de operação, processo, lista e importação |

O manual da mesa, com status, colunas da planilha, limitações e build, está em [docs/manual.md](docs/manual.md).

## Como instalar e rodar

Precisa de Python 3.11 ou mais novo. No Windows, a janela usa o WebView2, que já vem no Windows 10/11 atualizado.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src
python -m newcomex --seed
python -m newcomex --server-only
```

No Windows, o ambiente virtual é ativado com `.venv\Scripts\activate`, e o atalho `.\run.ps1` cria o ambiente, instala as dependências e abre a janela. `PYTHONPATH` no PowerShell é `$env:PYTHONPATH = "src"`.

`--seed` carrega a demonstração e encerra. `--server-only` sobe a interface em [http://127.0.0.1:8756](http://127.0.0.1:8756), ou na próxima porta livre, e o uvicorn mostra o endereço. Sem argumentos, o programa tenta a janela. A demo também pode ser carregada em Configurações, e removida de lá sem levar o restante da base.

`--data` escolhe a pasta do banco e dos documentos. O padrão é `data/` na raiz do projeto.

## Testes

```bash
pip install -e ".[dev]"
pytest
```

O workflow em `.github/workflows/tests.yml` roda a mesma suíte no GitHub Actions, em Ubuntu, com Python 3.12. Essa instalação não inclui o pywebview: nenhum teste abre janela nem depende de WebView2. A suíte cobre o fluxo do processo, a confirmação de HBL/MBL, a viagem compartilhada, a separação entre demo e dado real, a busca e as regras da importação (container inválido, linhas do mesmo processo, conflito, atualização que não apaga data nem container, cabeçalho em Windows-1252).

`requirements.txt` continua instalando o pywebview, porque é o caminho da janela no Windows. Quem for empacotar só o núcleo pode usar `pip install -e ".[desktop]"` quando quiser a janela, e `.[dev]` para os testes.

## Como foi feito

O código foi escrito com ajuda de IA, no Cursor. Marcelio de Freitas trouxe o domínio: o que o operador precisa ver no processo, o que a planilha pode atualizar, e o que a demonstração não pode apagar junto com o dado real. A ferramenta acelerou a implementação. O critério de comex é dele.

## Licença

[MIT](LICENSE). Copyright (c) 2026 Marcelio de Freitas. A demonstração é fictícia.
