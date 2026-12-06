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

- Lê a planilha e a divisão em `data/` e grava o catálogo das OBFs na ordem da planilha, que é a ordem em que o prompt lista o catálogo, com os pares e a exclusão.
- A versão 1 da base traz os casos de desenvolvimento. A versão 2 tira da busca o caso 10, que tem o mesmo texto do 24 e outro rótulo; vale o rótulo do 24.
- Dos casos de teste, grava só o número do processo, na lista de processos bloqueados. O texto deles não é lido.
- Tudo numa transação só. Num banco que já tem as tabelas, o comando para com erro e não grava nada.

Depois da carga, a base só muda por versões novas, e nenhum caso gravado é alterado nem apagado:

- **Correção do analista:** entra na hora como caso novo, numa versão de motivo `correction`. É recusada sem número de processo, com processo bloqueado ou com código fora do catálogo.
- **Conflito:** se um caso ativo tem o mesmo texto e outras OBFs, a correção é recusada com um aviso. Confirmada, a mesma versão tira da busca os casos ativos com esse texto e outras OBFs.
- **Reversão:** desfaz a última versão ainda não desfeita, com as mudanças inversas. Repetida, volta mais um passo, até a versão 1, que nunca é desfeita. Desfazer a versão 2 devolve o caso 10 à busca.

Os testes do banco rodam num esquema próprio, desfeito ao fim de cada teste, e não mexem na carga gravada.

### API

A API usa a base gravada pela carga e o LLM configurado no `.env`, que o Compose repassa ao contêiner. A documentação interativa fica em `http://localhost:8000/docs`, e a descrição OpenAPI em `/openapi.json`.

A busca é montada a partir do banco na primeira indicação e remontada sempre que a versão da base muda, inclusive depois de uma correção. A API sobe mesmo com o banco vazio e responde no `/health`; as indicações e as correções precisam da carga.

**`POST /v1/indications`** recebe o dispositivo e, quando houver, o número do processo:

```json
{"ruling": "Determino que a ré restabeleça o fornecimento de energia.", "lawsuit": "0000000-00.2025.8.12.0001"}
```

- Busca os 5 precedentes na base ativa, fora do processo informado, chama o LLM e passa a resposta pela conferência.
- Grava a sugestão no histórico, com os precedentes, as OBFs, o modelo, os tokens, o custo e o tempo.
- Devolve o identificador da sugestão, as OBFs indicadas (código, descrição, justificativa, faixa, votos e trecho), as sugestões a conferir, a abstenção com o motivo, a versão da base e o modelo.
- Dispositivo vazio recebe 422. Se o LLM não responde, seja por conexão, tempo esgotado, limite de uso, erro do serviço, chave ausente ou inválida, ou por uma resposta fora do formato, a API devolve 503, e o fluxo manda a solicitação para análise humana. Nos dois casos, nada é gravado.

**`POST /v1/corrections`** recebe a revisão de uma sugestão:

```json
{"suggestion_id": 1, "obfs": ["208", "209"], "reviewer": "Ana"}
```

- Com as mesmas OBFs indicadas, registra o aceite. Nenhum caso entra na base.
- Com outras OBFs, grava a correção como caso novo, ligado à sugestão, numa versão nova da base. A indicação seguinte já pode usá-lo como precedente. Uma lista vazia grava o caso sem OBF, como os casos da planilha enviados para análise humana.
- `lawsuit` informa o processo quando a sugestão foi pedida sem ele. `supersedes_case_id` confirma um conflito e precisa ser um dos casos do aviso.
- Respostas de erro, sem gravar nada:

| Situação | Resposta |
| --- | --- |
| Sem processo, processo bloqueado ou código fora do catálogo | 422 |
| Mesmo texto de um caso ativo com outras OBFs | 409, com os casos em conflito |
| Sugestão já revisada | 409 |
| Sugestão inexistente | 404 |

### Avaliação final

Mede a solução nos casos de teste, com a base gravada no banco:

```bash
uv run python -m enovaia.final_evaluation --workers 8
```

- É o único comando que lê o dispositivo e as OBFs dos casos de teste na planilha em `data/`. A carga do banco lê deles só o número do processo, para a lista de processos bloqueados.
- Para com erro, sem medir nem registrar uso, se a planilha não tiver nenhum caso de teste da divisão.
- Antes de qualquer chamada ao LLM, confere se algum caso ativo do banco tem o processo ou o texto de um caso de teste. O texto é comparado pelo mesmo resumo do aviso de conflito das correções, que ignora caixa, acentos, espaços, número de processo e valores em reais; um texto com outra redação não é pego. Se achar algum, para com erro, aponta os casos ativos e o motivo, e não mede nem registra uso.
- Monta a busca, o catálogo e o prompt a partir da base ativa do banco, como a API, com o caso 10 fora da busca. Não lê da planilha os casos de desenvolvimento.
- Em cada caso de teste, busca os 5 precedentes, chama o LLM e passa a resposta pela conferência, com as mesmas métricas e as mesmas colunas **Modelo** e **Final** da medição. `--workers` funciona como na medição. Um caso em que o LLM falha conta como nada indicado, como na medição, e a rodada continua.
- O F2 por pares sai com intervalo de 95%, calculado reamostrando os processos, com semente fixa: a mesma semente dá o mesmo intervalo.
- Lê o banco numa transação só leitura e não grava nada nele.
- Usa a chave do `.env`: cada rodada manda os dispositivos de teste ao LLM configurado e tem custo.
- Cada rodada acrescenta uma linha a `results/final-evaluation-uses.jsonl`, fora do git, com data, modelo, resumo do prompt, versão da base, semente, casos, falhas, métricas, intervalo, tokens e custo. Uma rodada com falhas também conta como uso, e o número de falhas fica no resumo e no registro. O resumo impresso diz quantas vezes o teste já foi usado.

Regras de uso do conjunto de teste:

- Só vai ao teste uma solução pronta, já escolhida pelas medições no desenvolvimento, e a rodada é decisão da pessoa responsável.
- Do teste saem só números agregados. O resumo e o registro não trazem id de caso, texto, gabarito nem resposta por caso, e ninguém procura quais casos a solução errou para ajustar prompt, limiar ou base.
- Cada uso fica no registro, para quem lê o número saber quantas vezes o teste já foi usado.
- Os casos de teste nunca entram na base de busca.

Os testes automáticos do comando usam uma planilha inventada, um LLM falso e o Postgres do Compose.

## Como contribuir

- Uma branch por card, criada a partir da `develop`, com prefixo do tipo: `feat/`, `fix/`, `chore/`, `docs/`, `test/`, `refactor/`.
- Pull request sempre para a `develop`. A `main` só recebe as versões entregues.
- Mensagens de commit no padrão Conventional Commits, em inglês e no imperativo: `feat(data): add spreadsheet reader for dev cases`.
- Título do pull request no mesmo padrão, em inglês. A descrição do pull request é em português.
- Código em inglês, seguindo as convenções do Python (PEP 8). Documentação em português.
- Antes de abrir o pull request, rode as mesmas verificações do CI:

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest
```
