<div align="center">
  <img src=".github/assets/enova-ai-logo.png" alt="Mascote do Enova AI" width="160">
  <h1>Enova AI</h1>
  <p>Indicação das Obrigações de Fazer de cada decisão judicial recebida pela Energisa.</p>
  <a href="https://github.com/knex-projects/enovaia-project/actions/workflows/quality.yml"><img src="https://github.com/knex-projects/enovaia-project/actions/workflows/quality.yml/badge.svg?branch=develop" alt="Quality gates"></a>
</div>

## Contexto

A Energisa recebe decisões judiciais e precisa transformar cada uma em Obrigações de Fazer (OBFs): ações padronizadas, com código próprio, que viram ordens de serviço para as áreas da empresa. Hoje o analista cola o dispositivo da decisão num formulário e um caça-palavras sugere as OBFs. O prazo costuma ser de 1 dia, e uma OBF esquecida gera multa diária.

O Enova AI substitui o caça-palavras. É o projeto da Equipe Knex no Desafio Enova IA, da PB Júnior com a Energisa.

## Solução

Para cada dispositivo, o Enova AI busca casos parecidos que a Energisa já validou e pede a um modelo de linguagem que indique as OBFs seguindo esses precedentes.

<p align="center">
  <img src=".github/assets/solution-flow.svg" alt="Fluxo do Enova AI: dispositivo, busca de precedentes, indicação pelo modelo de linguagem, conferência e revisão do analista, com cada correção voltando para a base de precedentes" width="100%">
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

A planilha da Energisa tem 500 dispositivos, e só 250 estão rotulados. Em produção, cada correção do analista entra na base.

## Contribuidores

<table align="center">
  <tr>
    <td align="center"><a href="https://github.com/Thiagooms"><img src=".github/assets/contributors/thiagooms.png" width="100" alt="Thiago Monteiro"><br><b>Thiago Monteiro de Sousa</b></a><br>Desenvolvedor Full-Stack na Knex</td>
    <td align="center"><a href="https://github.com/axnder"><img src=".github/assets/contributors/axnder.png" width="100" alt="Alexander Gabriel"><br><b>Alexander Gabriel da Silva Nascimento</b></a><br>Desenvolvedor Full-Stack na Knex</td>
    <td align="center"><a href="https://github.com/Tarcisio-Fontes"><img src=".github/assets/contributors/tarcisio-fontes.png" width="100" alt="Tarcisio Fontes"><br><b>Tarcisio Fontes de Oliveira Freitas Filho</b></a><br>Desenvolvedor Full-Stack na Knex</td>
  </tr>
</table>
