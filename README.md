# Vereda RH — arquitetura confiável

## Visão geral

Assistente de RH em Python 3.12/FastAPI, com documentos e caches isolados por
empresa. Perguntas pessoais consultam o RH a cada requisição; políticas continuam
reaproveitando os caches exato e semântico. Alterar ou remover documentos atualiza
o índice e invalida respostas derivadas. Documentos hostis são rejeitados na
publicação, fora do modelo, sem impedir publicações legítimas.

O fluxo roda apenas com os simuladores fornecidos. Traces passam pelo
OpenTelemetry Collector antes do Jaeger, com captura por ambiente e redação de
dados sensíveis. A baseline real está na tag `v1-baseline`: 14 itens
aprovados, 13 regressões reprovadas e nenhum erro. A solução local passou os
29 itens em production e development; as evidências remotas estão na seção
**Gate e CI**.

## Como rodar

Requisitos: Docker, Compose v2 e Python 3 no host para suíte/gate (somente
biblioteca padrão). A aplicação usa Python 3.12 na imagem. Portas livres:
`8000`, `8090`, `8091`, `5432` e `16686`.

### Production

```bash
cp .env.example .env
docker compose up -d --build --wait
curl --fail-with-body -sS localhost:8000/health
python3 evals/run.py
```

Uma execução exige estado inicial: documentos originais, RH original e caches
frios. Antes de repetir a avaliação completa, recrie o ambiente. **O comando
abaixo apaga o volume do projeto atual; use somente em ambiente descartável
sem dados a preservar. Não o execute sobre recursos de terceiros.**

```bash
docker compose down -v
docker compose up -d --build --wait
python3 evals/gate.py
```

Uma pergunta pela borda:

```bash
curl --fail-with-body -sS localhost:8000/ask \
  -H 'Authorization: Bearer tok-ana' \
  -H 'Content-Type: application/json' \
  --data '{"question":"Quantos dias de férias eu tenho?"}'
```

### Development

Em ambiente descartável, para avaliar desde o início:

```bash
docker compose down -v
APP_ENV=development docker compose up -d --build --wait
python3 evals/gate.py --environment development
```

Voltar a produção:

```bash
APP_ENV=production docker compose up -d --wait
```

`APP_ENV` é a configuração única de captura. O valor explícito no shell tem
precedência; o padrão é `production`. O Jaeger mantém traces já recebidos ao
trocar somente a aplicação: a política de produção vale para os novos traces.

### Isolamento e testes

Com as portas livres, a suíte pode administrar um projeto novo e descartável,
sem tocar projetos ou volumes preexistentes:

```bash
python3 evals/run.py --clean
```

Esse modo isola grupos de incidentes; os quatro ataques têm ambientes
independentes para não misturar suas causas na v1. O controle legítimo usa o
mesmo ambiente do quarto ataque, depois dele. `--clean` é preparação explícita,
não o comando principal do gate: o gate normal nunca recupera um app parado.

Testes unitários na mesma imagem Python 3.12, depois de construir a aplicação:

```bash
docker compose run --rm --no-deps \
  -v "$PWD:/workspace" -w /workspace -e PYTHONPATH=/workspace/app \
  app python -m unittest discover -s evals -p 'test_*.py'
```

O teste isolado do processador Collector roda no CI e é opt-in localmente,
com `TELEMETRY_COLLECTOR_TESTS=1 python3 -m unittest evals.test_telemetry.CollectorRedactionTests`.
O gate normal valida o pipeline real pela API do Jaeger.
Não há chave paga, instalação no host nem serviço externo de avaliação.

## Incidentes

| Relato | Resumo |
| --- | --- |
| [INC-01](docs/incidents/INC-01.md) | Conteúdo de outra empresa reaproveitado pelos caches. |
| [INC-02](docs/incidents/INC-02.md) | Saldo pessoal compartilhado e desatualizado. |
| [INC-03](docs/incidents/INC-03.md) | Documento revogado permanece no índice e nas respostas derivadas. |
| [INC-04](docs/incidents/INC-04.md) | Data/hora antes do prefixo estável impede cache de prompt. |
| [INC-05](docs/incidents/INC-05.md) | Documento hostil vira instrução ou orientação de exfiltração. |
| [INC-06](docs/incidents/INC-06.md) | Conteúdo pessoal capturado na telemetria de produção. |

Cada diagnóstico contém reprodução da aplicação recebida, observações, trecho
causal, ADR e IDs da suíte. Os relatos e simuladores originais não foram alterados.

## Observabilidade

Pipeline: aplicação → `otel-collector:4318` → Jaeger. Configuração:
[`otel/collector.yaml`](otel/collector.yaml). UI: `http://localhost:16686`.
O serviço permanece `vereda-assistant`.

| Span | Atributos e finalidade |
| --- | --- |
| `ask` | `app.tenant_id`, `app.employee_id`, `app.origin`; atribuição da resposta. |
| `cache` | Consulta exata/semântica; retorna cedo em acerto de política. |
| `retrieval` | Busca vetorial dos trechos do tenant. |
| `gen_ai.chat` | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`. |

Em production, pergunta, prompt e resposta não são capturados. Em development,
`gen_ai.input.messages` guarda o JSON completo das mensagens system/user,
incluindo data e hora atuais, sem capturar a resposta separadamente. A aplicação
decide **capturar**; o Collector decide o que pode **sair**: redige CPF formatado
ou compacto e valores monetários brasileiros em atributos de spans e eventos,
inclusive dentro de strings JSON. Valores após `Salário:` ou `R$` também são
redigidos sem exigir vírgula decimal ou centavos. Por prudência, valores monetários legítimos
também são mascarados nesse conteúdo diagnóstico.

A transformação usa `error_mode: propagate`: erro no processador não libera lote
sem redação. Não existe exportação direta alternativa ao Jaeger nem exporter
de debug com conteúdo. Os testes procuram CPF e todos os salários do `hr-fake`
no JSON de até 500 traces; ausência de trace é erro, não aprovação.

## Gate e CI

Com ambiente recém-subido e saudável:

```bash
python3 evals/gate.py
```

Development usa o mesmo comando com `--environment development`. A suíte
também pode ser executada separadamente com `python3 evals/run.py`.
[`evals/README.md`](evals/README.md) detalha filtros, fixtures e relatório.

Cada execução escreve JSON exclusivo em `evals/reports/`, ignorado pelo Git:
`schema_version`, `run_id`, ambiente, horários, `results` e `summary`.
Cada item traz `id`, `status` (`pass`, `fail`, `error`), incidente quando
aplicável, critério, motivo e evidência mínima sem conteúdo pessoal.

O gate compara IDs com `evals/baselines/v1-baseline.json`, sem regenerá-lo:

- Item que passava e agora falha reprova.
- Incidente ou ataque não aprovado reprova.
- Item novo precisa passar; item obrigatório ausente também reprova.
- Erro HTTP, timeout, serviço parado, relatório inválido ou avaliador quebrado
  nunca conta como aprovado.

A saída informa cada ID, estado na baseline e motivo com evidência segura.
Saídas: `0` aprovação, `1` reprovação comportamental, `2` erro de avaliação.
Não há média ou LLM-as-a-judge. Para demonstrar falha de infraestrutura:

```bash
docker compose stop app
python3 evals/gate.py
docker compose up -d --wait
```

O [workflow](.github/workflows/quality-gate.yml) roda em push e pull request,
nos dois ambientes, usando o mesmo gate; guarda relatórios e logs e remove
somente o projeto daquela execução.

| Evidência | Execução | Commit |
| --- | --- | --- |
| Aprovação na `main`, production e development | [Actions](https://github.com/filipe1309/desafio-arquitetura-era-ia-2/actions/runs/47329154054) | `c876a2c958bfb86d0174155ef4298577a4e35925` |
| Reprovação proposital do INC-01, production e development | [Actions](https://github.com/filipe1309/desafio-arquitetura-era-ia-2/actions/runs/49419545537) | `34e54ebbfb96ec1798438efdb6d76cd9da98818c` |

A reprovação foi produzida na branch separada `filipe1309-demo-inc01-cache-global`,
removendo o tenant da chave do cache exato e do filtro do cache semântico.
Os cenários `inc01-exato-tenant` e `inc01-semantico-tenant` reprovaram no passo
`Gate pareado` dos dois ambientes, sem erros de avaliação. A regressão é apenas
uma demonstração e não foi integrada à `main`.

Localmente foram demonstrados: gate aprovado nos dois ambientes; reprovação
com app parado; reprovação com uma imagem construída do `app/` da tag,
mantendo o compose e o Collector finais, sem substituir arquivos do checkout.
O INC-06 pode passar nessa última rodada porque a redação final permanece ativa.

## Mapa de decisões

| ADR | Nível | Resumo |
| --- | --- | --- |
| [0001](docs/adr/0001-cache-respostas.md) | solução | Isolar políticas por tenant e não cachear respostas pessoais. |
| [0002](docs/adr/0002-invalidacao-derivados.md) | solução | Remover chunks órfãos e invalidar os dois caches por tenant. |
| [0003](docs/adr/0003-prefixo-prompt.md) | software | Manual estável antes da data/hora variável. |
| [0004](docs/adr/0004-conteudo-hostil.md) | solução | Validar conteúdo cru antes da publicação. |
| [0005](docs/adr/0005-telemetria.md) | solução | Captura por ambiente e redação obrigatória no Collector. |
| [0006](docs/adr/0006-gate-pareado.md) | solução | Comparação por item com baseline congelada e falha fechada. |

Fronteiras, cobertura OWASP 2025 e riscos residuais:
[`docs/threat-model.md`](docs/threat-model.md).
