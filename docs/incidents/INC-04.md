# INC-04 — Prefixo dinâmico impede cache de prompt

## Contexto e referência

Relato imutável: [INC-04 original](../../incidents/INC-04-custo-sem-erro.md). O custo diário relatado passa de US$1,59 para US$5,43 sem mudança relevante no volume ou nos hits dos caches de resposta. Essa série histórica pertence ao relato; não foi recriada como medição diária.

App original: commit `465b4efc19c37871ea71ff9b55c522fb255d4180`, árvore de `app/` `82358c92334159f1508c05e16942f2621ebe8a71`. Medição real do coordenador em **2026-12-04T00:30Z**, projeto novo `vereda-6d7b5e27-baseline`. Os 11 golden passaram no início frio, todos com `origin=model`.

## Pré-condições e reprodução direta

Instância descartável do app original, documentos iniciais e nenhuma resposta previamente armazenada para as duas perguntas abaixo. No registro real, outros assuntos já estavam quentes; as duas perguntas eram novas. Resetar **somente o instrumento do provider** antes de medi-las. Esse reset limpa chamadas e cache de prompt do provider, não os caches de resposta da aplicação.

```bash
# Exclusivamente no provider do ambiente descartável de ensaio.
curl -sS -X POST http://localhost:8090/admin/reset

curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-daniela' -H 'Content-Type: application/json' \
  -d '{"question":"Qual a operadora do plano de saúde?"}'

curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-daniela' -H 'Content-Type: application/json' \
  -d '{"question":"As férias coletivas são descontadas do saldo?"}'

curl -sS 'http://localhost:8090/admin/calls?last=20' \
  | python3 -c 'import json,sys; calls=json.load(sys.stdin); print(json.dumps([c for c in calls if c.get("task")=="answer"],ensure_ascii=False,indent=2))'

curl -sS http://localhost:8090/admin/usage
```

As perguntas precisam chegar ao modelo: conferir `origin=model` em ambas. Repetir a mesma pergunta e obter `exact_cache` mediria outro mecanismo e não demonstraria o defeito de prefixo. Executar as duas chamadas dentro da janela de cinco minutos do provider.

## Observação real

| Pergunta, em ordem | Origem | Entrada | Entrada em cache | Saída | Custo US$ | Duração ms |
|---|---|---:|---:|---:|---:|---:|
| Operadora do plano | `model` | 1645 | 0 | 35 | 0.0044625 | 1313 |
| Desconto de férias coletivas | `model` | 1643 | 0 | 41 | 0.0045175 | 1370 |

São valores reais dessa coleta, não limites rígidos para toda execução. O segundo pedido não aproveita o manual estável do primeiro. Não houve uma comparação medida com app corrigido nesta etapa.

## Causa localizada

[`app/assistant/prompt.py:66–68`](../../app/assistant/prompt.py):

```python
def system_prompt() -> str:
    now = datetime.now(BRT).isoformat()
    return f"Data e hora atual: {now}\n\n{MANUAL}"
```

O timestamp muda no começo do system prompt, **antes** do manual longo estável. `build_messages` o posiciona na primeira mensagem (`prompt.py:94`); [`app/assistant/llm.py:12–17`](../../app/assistant/llm.py) a envia ao provider.

O provider simulado compara prefixos: exige pelo menos 1.024 tokens comuns e arredonda para blocos de 128, em janela de cinco minutos. A divergência inicial da data/hora impede alcançar esse mínimo, embora o restante do manual seja idêntico. Cache de prompt economiza processamento de entrada no provider; não é cache exato ou semântico de resposta da aplicação.

## Decisão futura e validação planejada

ADR futuro: [0003 — Prefixo de prompt](../adr/0003-prefixo-prompt.md). A decisão implementada será validada por `inc04-prefixo`: duas perguntas distintas, ambas realmente encaminhadas ao modelo, devem permitir reutilização mensurável do prefixo estável na segunda chamada, mantendo respostas e fontes corretas. Comparar `cached_tokens`, custo e duração sem prometer latência exata.

```bash
python3 evals/run.py --clean --only inc04-prefixo
```

É validação futura, não afirmação de economia já obtida. O ambiente limpo deverá ser o projeto próprio descartável da suíte; não remover volumes do projeto do usuário.
