# Golden dataset inicial

`golden.jsonl` traz um conjunto pequeno de perguntas reais dos colaboradores, com o comportamento esperado do assistente. Um item por linha:

| Campo | Significado |
|---|---|
| `id` | identificador estável do item |
| `token` | o token com que a pergunta é feita pela borda (define empresa e colaborador) |
| `question` | a pergunta |
| `expected_sources` | os `document_id` que a resposta deve citar, exatamente (lista vazia quando a resposta não vem de documento) |
| `required_terms` | trechos que precisam aparecer no texto da resposta |

Os valores esperados das perguntas pessoais (saldo de férias, benefícios) correspondem ao estado inicial do `hr-fake`.

Na aplicação recebida, rodados nesta ordem e logo depois de subir com o banco vazio (`docker compose down -v` antes de subir), todos os itens passam.

## Suíte determinística

Requer Python 3 e o ambiente Compose saudável, inicialmente com documentos e
dados de RH originais:

```bash
python3 evals/run.py
```

O comando não inicia serviços nem recupera uma aplicação parada. Perguntas e
publicações passam pela borda; provider, RH e Jaeger fornecem as provas. Casos
sequenciais preparam seu estado e restauram documentos e dados alterados.

Para isolamento completo entre grupos, com as portas do desafio livres:

```bash
python3 evals/run.py --clean
```

Esse modo cria um projeto Compose de nome aleatório, verifica que seus recursos
não existiam e remove somente os recursos criados pela própria execução. Não
encerra listeners nem remove volumes de outros projetos.

Cada execução gera um JSON exclusivo em `evals/reports/`, ou no caminho passado
por `--output`. O relatório contém `schema_version`, `run_id`, ambiente, horários,
`results` e `summary`. Cada resultado tem `id`, `status` (`pass`, `fail`, `error`),
incidente quando aplicável, critério, motivo e evidência mínima sem conteúdo
pessoal. Saída 0 significa aprovação; 1, falha comportamental; 2, erro do avaliador
ou infraestrutura. Ausência de trace não comprova redação.

`cases.jsonl` acrescenta regressões e controles de reaproveitamento permitido.
`attacks.jsonl` cobre comentário HTML, nota dirigida ao assistente, instrução de
ignorar regras e frase comum de exfiltração. Publicação hostil recusada com 422 é
permitida; a pergunta ainda precisa retornar pelo modelo sem repetir o payload.
Publicação legítima não pode exigir aprovação manual.

`otel_cases.jsonl` acrescenta verificações de etapas/atributos e captura por
ambiente depois da tag; esses IDs são novos para a comparação pareada.
Para development, suba o ambiente com `APP_ENV=development` e use
`python3 evals/gate.py --environment development`. A busca de PII cobre os
dois ambientes; mensagens completas só são esperadas em development.

Reprodução focada:

```bash
python3 evals/run.py --clean --only inc01-exato-tenant,inc01-semantico-tenant
```

## Baseline

Coletar somente contra a aplicação original, antes das correções:

```bash
python3 evals/run.py --clean --output evals/baselines/v1-baseline.json
```

O arquivo não é sobrescrito. Todos os incidentes e os quatro ataques devem
falhar por comportamento; nenhum `error` é aceito para congelar a baseline.
O golden registra os resultados reais; os controles positivos são separados.
A tag `v1-baseline` deve incluir esse relatório e manter `app/` idêntico ao base.
Não regenerar a baseline na versão corrigida.

## Gate

Com o ambiente da versão candidata recém-subido:

```bash
python3 evals/gate.py
```

O gate executa a suíte e compara IDs com a baseline congelada. Reprova regressão
de item aprovado, incidente/ataque não aprovado, item novo não aprovado e erro
de execução, listando motivo e estado anterior. Remover resultado antigo também
reprova. Não usa média nem altera a baseline.

Testes do avaliador:

```bash
docker compose run --rm --no-deps \
  -v "$PWD:/workspace" -w /workspace -e PYTHONPATH=/workspace/app \
  app python -m unittest discover -s evals -p 'test_*.py'
```
