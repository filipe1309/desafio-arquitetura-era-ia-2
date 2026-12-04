# 0006. Comparar itens com a baseline congelada e falhar de forma visível

Status: aceita

Nível: solução

## Contexto

Uma média pode esconder regressão crítica. A aplicação original tem 11 golden
aprovados, controles de cache/publicação aprovados e 13 regressões reprovadas.
Erros do avaliador não são evidência de qualidade da aplicação.

## Opções consideradas

1. Threshold de média: permite compensar incidente com exemplos fáceis.
2. Comparar totais: perde identidade dos casos.
3. Comparar por ID, proteger críticos e exigir execução válida.

## Decisão

Baseline congelada em `evals/baselines/v1-baseline.json`, com tag local
`v1-baseline` sobre commit real anterior às correções. Não regenerá-la.
O gate executa a suíte, compara IDs e reprova PASS→FAIL, incidente/ataque
não aprovado, item novo não aprovado, item ausente ou erro de execução.
FAIL→FAIL antigo não crítico, por si só, não é regressão pareada.

O comando principal usa ambiente existente e não inicia app parado.
Preparação `--clean` é opt-in, com nome/ownership próprios para não destruir
estado do usuário. Cada execução gera JSON exclusivo e informa motivos.

## Consequências

Suites parciais servem ao diagnóstico, não contornam o gate. IDs são estáveis;
o manifest atual também é conferido para não omitir item novo.
É necessário ambiente inicial limpo para avaliação integral. Os jobs CI
production/development usam o mesmo gate local, com resultados como artifacts.

## Evidência

`test_gate.py` cobre regressões, novos, incidentes, erros, IDs duplicados,
ausentes e baseline inválida. `test_run.py` cobre app parado e ausência de trace.
Localmente o gate passou 29/29 nos dois ambientes, reprovou app parado e
reprovou imagem do `app/` da tag com o Collector final ainda ativo.

```bash
python3 evals/gate.py
docker compose stop app
python3 evals/gate.py
```

As duas evidências remotas exigidas pelo enunciado ainda dependem de publicação
autorizada; não foram substituídas por logs locais nem URLs fictícias.
