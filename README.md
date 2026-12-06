# enovaia

Projeto Energisa - Equipe I. Indicação de OBFs a partir de dispositivos de decisões judiciais.

## Como rodar

### Pré-requisitos

- Docker com Docker Compose
- [uv](https://docs.astral.sh/uv/getting-started/installation/)

### Do clone aos testes

```bash
uv sync
cp .env.example .env
docker compose up -d --build --wait
uv run pytest
```

A API fica em `http://localhost:8000` e responde em `/health`.

### Dados

Planilhas e decisões são confidenciais. Ficam na pasta `data/`, que não entra no git. Para rodar com os dados reais, copie para lá:

- `enovaia-500-casos.xlsx`: a planilha da Energisa;
- `split.json`: a divisão fixa entre desenvolvimento e teste, feita por processo.

Os testes automáticos não usam esses arquivos.

### LLM

A geração chama o LLM pela API de respostas da OpenAI. A configuração vem do `.env`:

- `LLM_MODEL`: o modelo, `gpt-6-luna` por padrão;
- `LLM_API_KEY`: a chave da API;
- `LLM_BASE_URL`: o endereço, só quando não for o da OpenAI, como uma implantação no Azure.

### Medição

Mede a solução inteira nos casos de desenvolvimento, com as mesmas métricas do desenho:

```bash
uv run python -m enovaia.measure --workers 8
```

- Lê só os casos de desenvolvimento da planilha em `data/`. Os casos de teste ficam de fora.
- Em cada caso, busca os 5 precedentes fora do próprio processo, chama o LLM e passa a resposta pela conferência. `--workers` é o número de chamadas ao mesmo tempo, 8 por padrão.
- Usa a chave do `.env`: cada rodada manda os dispositivos ao LLM configurado e tem custo.
- Grava em `results/`, que não entra no git, um JSON com data, modelo, respostas por caso, métricas, falhas, tokens e custo em dólar.
- O resumo impresso tem duas colunas. **Modelo** é o que o LLM indicou, comparável aos números do desenho. **Final** é a resposta depois da conferência, com os pares completados.

Os testes automáticos não chamam o LLM.

### Banco

A base de precedentes fica no Postgres do Compose. Para criar as tabelas e gravar a carga inicial num banco vazio:

```bash
uv run python -m enovaia.seed
```

- Lê a planilha e a divisão em `data/` e grava o catálogo das OBFs, com os pares e a exclusão.
- A versão 1 da base traz os casos de desenvolvimento. A versão 2 tira da busca o caso 10, que tem o mesmo texto do 24 e outro rótulo; vale o rótulo do 24.
- Dos casos de teste, grava só o número do processo, na lista de processos bloqueados. O texto deles não é lido.
- Tudo numa transação só. Num banco que já tem as tabelas, o comando para com erro e não grava nada.

Depois da carga, a base só muda por versões novas, e nenhum caso gravado é alterado nem apagado:

- **Correção do analista:** entra na hora como caso novo, numa versão de motivo `correction`. É recusada sem número de processo, com processo bloqueado ou com código fora do catálogo.
- **Conflito:** se um caso ativo tem o mesmo texto e outras OBFs, a correção é recusada com um aviso. Confirmada, a mesma versão tira da busca os casos ativos com esse texto e outras OBFs.
- **Reversão:** desfaz a última versão ainda não desfeita, com as mudanças inversas. Repetida, volta mais um passo, até a versão 1, que nunca é desfeita. Desfazer a versão 2 devolve o caso 10 à busca.

Os testes do banco rodam num esquema próprio, desfeito ao fim de cada teste, e não mexem na carga gravada.

## Como contribuir

- Uma branch por card, criada a partir da `develop`, com prefixo do tipo: `feat/`, `fix/`, `chore/`, `docs/`, `test/`, `refactor/`.
- Pull request sempre para a `develop`. A `main` só recebe as versões entregues.
- Mensagens de commit no padrão Conventional Commits, em português: `tipo(escopo): descrição`.
- Código em inglês, seguindo as convenções do Python (PEP 8). Documentação em português.
- Antes de abrir o pull request, rode as mesmas verificações do CI:

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest
```
