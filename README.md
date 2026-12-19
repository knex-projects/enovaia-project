<div align="center">
  <img src=".github/assets/watt.webp" alt="Watt, o mascote do Enova AI, com a mão no queixo" width="160">
  <h1>Enova AI</h1>
  <p>Indicação das Obrigações de Fazer de cada decisão judicial recebida pela Energisa.</p>
  <p><a href="https://enovaia.fly.dev"><b>Abrir a demonstração</b></a></p>
  <a href="https://github.com/knex-projects/enovaia-project/actions/workflows/quality.yml"><img src="https://github.com/knex-projects/enovaia-project/actions/workflows/quality.yml/badge.svg?branch=develop" alt="Quality gates"></a>
</div>

## Contexto

A Energisa recebe decisões judiciais e precisa transformar cada uma em Obrigações de Fazer (OBFs): ações padronizadas, com código próprio, que viram ordens de serviço para as áreas da empresa. Hoje o analista cola o dispositivo da decisão num formulário e um caça-palavras sugere as OBFs. O prazo costuma ser de 1 dia, e uma OBF esquecida gera multa diária.

O Enova AI substitui o caça-palavras. É o projeto da Equipe Knex no Desafio Enova IA, da PB Júnior com a Energisa.

## Solução

Para cada dispositivo, o Enova AI busca casos parecidos que a Energisa já validou e pede a um modelo de linguagem que indique as OBFs seguindo esses precedentes.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/solution-flow-dark.svg">
    <img src=".github/assets/solution-flow-light.svg" alt="Fluxo do Enova AI: dispositivo, busca de precedentes, indicação pelo modelo de linguagem, conferência e revisão do analista, com cada correção voltando para a base de precedentes" width="100%">
  </picture>
</p>

- Cada OBF indicada traz justificativa, o trecho do dispositivo de onde saiu e uma confiança alta, média ou baixa, dada por quantos precedentes têm a mesma OBF.
- Sem base para indicar, a solução se abstém e o caso vai para análise humana.
- Cada correção do analista entra na base como uma versão nova, que pode ser revertida.

## Pesquisa

A Energisa rotulou 250 casos. Separamos 175 para desenvolver a solução e 75 para o teste final, sem que um mesmo processo apareça nos dois grupos. As alternativas foram comparadas no desenvolvimento pelo **F2 por pares**: a medida pesa mais a OBF esquecida do que a OBF a mais e conta como uma só cada par de OBFs que sempre anda junto (208/209, 617/618 e 619/679).

| Pergunta | Medido no desenvolvimento | Escolha |
| --- | --- | --- |
| Os precedentes ajudam? | Só o catálogo: 74,4. Com precedentes: 88,8 | Usar precedentes |
| Como instruir o modelo? | Precedentes só como evidência: 73,5. Repetir as OBFs do precedente quando a determinação é a mesma: 88,6 | A segunda instrução |
| Qual busca? | BM25: 88,6. Híbrida com embeddings: 89,5, diferença dentro da variação da medida | BM25, mais simples e 100 vezes mais rápida |
| E as OBFs raras? | Uma vaga reservada para a OBF rara mais provável: de 74 para 78 das 97 OBFs menos frequentes | Manter a vaga |
| Qual modelo? | `gpt-6-luna`: 88,8 a US$ 0,0007 por caso. Os melhores chegaram a 90,8, de 8 a 28 vezes mais caros | `gpt-6-luna` |
| O que entra na busca? | Caso inteiro: 94,7% das OBFs do gabarito nos 5 precedentes. Texto cortado em partes: de 92,0% a 94,3% | Caso inteiro |
| De onde sai a confiança? | Votos dos 5 precedentes: AUC de 0,851. Confiança declarada pelo modelo: 0,746. Jev, da TypeSafe AI: 0,678 | Votos, em três faixas |

A AUC é a chance de uma indicação certa receber nota maior que uma errada: 0,5 é sorteio e 1,0 é perfeito.

<details>
<summary><b>Modelos de linguagem</b></summary>
<br>

Mesmo prompt, mesmos precedentes e configuração padrão de cada provedor, nos 175 casos de desenvolvimento, com a busca da solução.

| Modelo | F2 por pares | Acerto exato | OBFs menos frequentes | Custo por 1.000 casos | Tempo por caso |
| --- | --- | --- | --- | --- | --- |
| `gpt-6-luna`, OpenAI | 88,8 | 60,6% | 78 de 97 | US$ 0,73 | 5,4 s |
| `gpt-6.1-terra`, OpenAI | 90,8 | 66,9% | 82 de 97 | US$ 5,65 | 6,4 s |
| `claude-sonnet-5-5`, Anthropic | 90,8 | 66,9% | 87 de 97 | US$ 20,29 | 5,0 s |
| `claude-haiku-5-5`, Anthropic | 80,8 | 51,4% | 85 de 97 | US$ 1,19 | 5,0 s |

A regra foi fixada antes da rodada: até 3 pontos do melhor F2 é empate, e entre os empatados vence o mais barato. O `gpt-6-luna` fica 2 pontos abaixo do melhor e custa de 8 a 28 vezes menos que os outros dois empatados. O `claude-haiku-5-5` esquece as OBFs mais comuns: 0,72 OBF esquecida por caso, contra 0,39 do `gpt-6-luna`.

Os quatro modelos responderam no formato estruturado pedido em todas as chamadas, sem nenhum código fora do catálogo. De 98% a 100% dos trechos citados existem literalmente no dispositivo.

O `deepseek-v4-pro` ficou no piloto: 10 casos sorteados, os mesmos para os cinco modelos. Com 10 casos, uma OBF a mais ou a menos muda o F2 em vários pontos, então o piloto serve para comparar custo e tempo.

| Piloto de 10 casos | F2 por pares | Custo por 1.000 casos | Tempo por caso |
| --- | --- | --- | --- |
| `gpt-6-luna` | 81,0 | US$ 0,80 | 6,7 s |
| `gpt-6.1-terra` | 88,7 | US$ 5,92 | 7,1 s |
| `claude-sonnet-5-5` | 87,4 | US$ 22,62 | 6,3 s |
| `claude-haiku-5-5` | 84,5 | US$ 1,38 | 6,6 s |
| `deepseek-v4-pro` | 81,6 | US$ 22,98 | 39,7 s |

O `deepseek-v4-pro` raciocina antes de responder: 88% dos tokens de saída foram raciocínio. Por isso levou cerca de 40 s por caso e custou 29 vezes o `gpt-6-luna`, a preço de horário de pico. A API dele garante só que a resposta é um JSON, sem validar o schema; o schema foi acrescentado à instrução e a resposta foi conferida no código.

</details>

<details>
<summary><b>Jev, da TypeSafe AI</b></summary>
<br>

O Jev é um modelo que não escreve texto: recebe um contexto e perguntas de sim ou não e devolve, para cada uma, a probabilidade de a resposta ser sim. Testamos o Jev em quatro pontos do fluxo, sobre as respostas do `gpt-6-luna` nos 175 casos.

| Uso do Jev | Medida | Sem o Jev | Com o Jev |
| --- | --- | --- | --- |
| Nota de confiança de cada OBF | AUC | Votos dos precedentes: 0,851 | 0,678 |
| Abstenção nos 3 casos sem OBF no gabarito | Casos achados | O próprio modelo: 3, com 2 alarmes falsos | 2, com 3 alarmes falsos |
| Acrescentar OBFs que o modelo esqueceu | F2 por pares | Votos dos precedentes: 91,0 | Média de Jev e votos: 91,4 |
| Pesar cada precedente pela semelhança com o caso | F2 por pares | Votos simples: 91,0 | Votos pesados pelo Jev: 92,7 |

O modelo sozinho tem 88,8 de F2 por pares. A regra, fixada antes de cada rodada, pedia mais de 3 pontos de ganho sobre a opção sem o Jev, e nenhum uso passou. O Jev lê o dispositivo ao pé da letra e dá nota baixa às OBFs que o especialista marca por costume, como 208, 209 e 692. O melhor uso foi comparar o caso com cada precedente, com ganho dentro da faixa de empate. Com ou sem o Jev, acrescentar OBFs troca OBF esquecida por OBF a mais e, caso a caso, empata com o modelo sozinho. Cada caso custou US$ 0,0002 no Jev, com resposta em 0,2 s.

</details>

<details>
<summary><b>Busca</b></summary>
<br>

Medida só da busca, sem modelo de linguagem: das OBFs do gabarito, quantas aparecem nos 5 precedentes.

| Busca | OBFs nos 5 precedentes | OBFs menos frequentes | Tempo por consulta |
| --- | --- | --- | --- |
| Sorteio, como referência | 79,2% | 30,5% | - |
| BM25 | 94,7% | 86,6% | 3 ms |
| Embeddings, `bge-m3` | 94,3% | 76,3% | 430 ms |
| Híbrida, BM25 e embeddings | 96,3% | 83,5% | 393 ms |
| Híbrida com reordenação (reranker) | 93,0% | 78,4% | 21 s |

O `bge-m3` foi o melhor de quatro modelos de embedding, de 3 a 4 pontos acima dos outros. Cortar o texto em partes não melhorou a busca, e extrair as determinações com um modelo de linguagem empatou com o caso inteiro (95,3%) ao custo de uma chamada a mais por caso.

</details>

<details>
<summary><b>Instrução e precedentes</b></summary>
<br>

Resposta final do `gpt-6-luna` nos 175 casos.

| Resposta | F2 por pares | Acerto exato | Correções por caso |
| --- | --- | --- | --- |
| Modelo só com o catálogo | 74,4 | 36,0% | 1,46 |
| Voto dos precedentes, sem modelo: OBF em 2 ou mais dos 5 | 85,9 | 53,1% | 1,42 |
| Modelo com precedentes, instrução estrita | 73,5 | 36,0% | 1,36 |
| Modelo com precedentes, instrução guiada | 88,6 | 60,0% | 0,78 |
| Instrução guiada e vaga para OBF rara | 88,8 | 60,6% | 0,75 |

Na instrução estrita, os precedentes valem só como evidência e cada OBF precisa de um trecho literal do dispositivo; o modelo deixa de indicar as OBFs que o especialista marca por costume. A guiada manda repetir as OBFs do precedente quando a determinação é a mesma. Repetir a mesma rodada mudou o F2 em até 1,5 ponto, e diferença menor que isso não se distingue do acaso.

</details>

<details>
<summary><b>Confiança</b></summary>
<br>

| Sinal | AUC |
| --- | --- |
| Confiança declarada pelo modelo | 0,746 |
| Votos dos 5 precedentes | 0,851 |
| Média dos dois | 0,880 |

A média fica 2,9 pontos acima dos votos, dentro do empate, e os votos são mais simples de explicar ao analista. A confiança declarada muda muito de um modelo para outro; as faixas de votos acertam parecido nos quatro modelos testados.

| Faixa | Precedentes com a OBF | Indicações | Acerto |
| --- | --- | --- | --- |
| Alta | 4 ou 5 de 5 | 264 | 98% |
| Média | 2 ou 3 de 5 | 95 | 76% |
| Baixa | 0 ou 1 de 5 | 59 | 54% |

</details>

## Resultados

| | Desenvolvimento, 175 casos | Teste, 75 casos |
| --- | --- | --- |
| F2 por pares | 89,2 | **83,4** (intervalo de 95%: 75,9 a 89,8) |
| Cobertura | 89,6% | 84,0% |
| Precisão | 86,9% | 82,4% |
| Acerto exato | 64,6% | 62,7% |
| OBFs menos frequentes encontradas | 88 de 97 | 36 de 41 |

O teste foi rodado uma única vez, com a solução já escolhida, e é a medida da solução. O número do desenvolvimento é otimista, porque as escolhas da tabela de pesquisa foram feitas com esses mesmos 175 casos. Com 75 casos, o intervalo do teste é largo e inclui o valor do desenvolvimento.

### Tamanho da base

Medimos a solução inteira no desenvolvimento com bases sorteadas de tamanhos diferentes, 3 sorteios por tamanho. Cada caso é respondido sem os precedentes do próprio processo.

| Casos na base | F2 por pares | Variação entre sorteios |
| --- | --- | --- |
| 0, só o catálogo | 74,4 | - |
| 25 | 84,9 | 82,2 a 87,0 |
| 50 | 87,2 | 86,4 a 88,0 |
| 100 | 89,0 | 88,4 a 89,5 |
| 175, todos | 89,2 | - |

O F2 por pares sobe rápido até cerca de 100 casos. De 100 para 175, a diferença fica dentro da variação entre rodadas do mesmo modelo. As OBFs menos frequentes continuam subindo nesse trecho, de 85 para 88 das 97. As frequentes já têm exemplos suficientes, e é nas raras que mais casos ainda fazem diferença. No gabarito da Energisa, 16 das 26 OBFs têm até 9 exemplos e 5 não têm nenhum.

Numa simulação em que os casos entram na base um a um, o que decide é quantos exemplos da OBF já estão lá. Na busca da solução, uma OBF com 1 exemplo aparece nos precedentes em 78% das vezes; com 2 ou 3, em 90%; com 10 a 19, em 98%.

A planilha da Energisa tem 500 dispositivos, e só 250 estão rotulados. Em produção, cada correção do analista entra na base.

## Interface

O analista usa o Enova AI por uma tela servida pela própria API. Ele cola o dispositivo, informa o número do processo, confere as OBFs indicadas, corrige o que for preciso e salva com o próprio nome. A tela faz uma análise por vez e foi desenhada para computador.

A demonstração está no ar em [enovaia.fly.dev](https://enovaia.fly.dev). O primeiro acesso depois de um tempo parado espera a máquina subir.

Para abrir na própria máquina, pelo Docker Compose:

```bash
cp .env.example .env
docker compose up -d --build --wait
uv run python -m enovaia.seed
```

- No `.env`, preencher `LLM_API_KEY` antes de subir.
- A carga (`enovaia.seed`) roda uma vez, com a planilha da Energisa na pasta `data/`. Sem ela a API não tem precedentes.
- A tela abre em `http://localhost:8000`. A documentação da API continua em `http://localhost:8000/docs`.

Sem resposta do modelo em 60 segundos, a tela avisa que não há sugestão automática e o caso segue para análise humana. O navegador guarda só o tema e o último nome digitado; o texto do dispositivo não é guardado.

## Watt

O Watt é o mascote do Enova AI. O nome vem da unidade de potência elétrica, e ele não tira o capacete. É ele quem acompanha o analista na tela, do dispositivo colado até a análise salva.

- **É curioso.** Enquanto procura os casos parecidos, pega a lupa.
- **Pensa antes de responder.** Se a resposta demora, leva a mão ao queixo e avisa que está demorando mais que o normal.
- **Não finge que sabe.** Se a IA sai do ar, leva um choque e diz na hora que não tem sugestão. O caso segue para análise humana.
- **Deixa a decisão com o analista.** Mostra de onde tirou cada OBF e quanta confiança tem nela. Quem confere, corrige e salva é o analista.

## Contribuidores

<table align="center">
  <tr>
    <td align="center"><a href="https://github.com/Thiagooms"><img src=".github/assets/contributors/thiagooms.png" width="100" alt="Thiago Monteiro"><br><b>Thiago Monteiro de Sousa</b></a><br>Desenvolvedor Full-Stack na Knex</td>
    <td align="center"><a href="https://github.com/axnder"><img src=".github/assets/contributors/axnder.png" width="100" alt="Alexander Gabriel"><br><b>Alexander Gabriel da Silva Nascimento</b></a><br>Desenvolvedor Full-Stack na Knex</td>
    <td align="center"><a href="https://github.com/Tarcisio-Fontes"><img src=".github/assets/contributors/tarcisio-fontes.png" width="100" alt="Tarcisio Fontes"><br><b>Tarcisio Fontes de Oliveira Freitas Filho</b></a><br>Desenvolvedor Full-Stack na Knex</td>
  </tr>
</table>
