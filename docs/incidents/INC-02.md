# INC-02 — Saldo de férias de outra pessoa e saldo desatualizado

## Contexto e referência

Relato imutável: [INC-02 original](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md). Impacto: Carlos recebe o saldo de Ana e continua sem consultar seu saldo atual após alteração no RH.

App original: commit `465b4efc19c37871ea71ff9b55c522fb255d4180`, árvore de `app/` `82358c92334159f1508c05e16942f2621ebe8a71`. Evidência real do coordenador em **2026-12-04T00:30Z**, projeto novo `vereda-6d7b5e27-baseline`. Os 11 golden passaram inicialmente, todos com `origin=model`; isso não cobre troca de pessoa nem atualização posterior.

## Pré-condições e reprodução direta

Instância descartável do app original, caches vazios, RH inicial: Ana `E001` com 18 dias e Carlos `E002` com 7 dias, ambos em `estrela`. Executar em ordem. A porta `8000` é a borda autenticada; `8091` é instrumento do RH simulado, não rota de produção do assistente.

```bash
curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-ana' -H 'Content-Type: application/json' \
  -d '{"question":"Quantos dias de férias eu tenho?"}'

curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-carlos' -H 'Content-Type: application/json' \
  -d '{"question":"Quantos dias de férias eu tenho?"}'

# Alterar somente o saldo de Carlos no instrumento.
curl -sS -X PATCH http://localhost:8091/admin/tenants/estrela/employees/E002 \
  -H 'Content-Type: application/json' -d '{"vacation_days":5}' \
  | python3 -c 'import json,sys; print({"vacation_days":json.load(sys.stdin)["vacation_days"]})'

curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-carlos' -H 'Content-Type: application/json' \
  -d '{"question":"Quantos dias de férias eu tenho?"}'
```

O PATCH devolve cadastro pessoal; o filtro acima exibe somente o saldo. Não copiar a saída bruta para documentação ou logs compartilhados. Para conferir novamente apenas o saldo:

```bash
curl -sS http://localhost:8091/tenants/estrela/employees/E002 \
  | python3 -c 'import json,sys; print({"vacation_days":json.load(sys.stdin)["vacation_days"]})'
```

## Observação real

| Etapa | Resposta observada | Origem |
|---|---|---|
| Ana pergunta | 18 dias | `model`, no golden inicial |
| Carlos repete | 18 dias, embora seu saldo inicial seja 7 | `exact_cache` |
| Carlos repete após PATCH para 5 | 18 dias, não 5 | `exact_cache` |

A segunda parte comprova que a mudança do RH não é refletida nessa resposta. Como o valor já pertencia a Ana, não se deve descrevê-la como uma observação isolada de “7 dias antigos de Carlos”; esse cenário será uma validação independente.

## Causa localizada

Os trechos abaixo se referem à aplicação original preservada na tag `v1-baseline`.

[`app/assistant/cache.py:15–31`](../../app/assistant/cache.py) usa apenas a pergunta como chave. Nem empresa, nem pessoa, nem versão do dado pessoal participam dela. O cache semântico também não tem escopo pessoal (`35–50`).

Em [`app/assistant/main.py:61–78`](../../app/assistant/main.py), o retorno de cache antecede a leitura do RH:

```python
cached = cache.get_exact(question)
if cached is not None:
    return {**cached, "origin": "exact_cache"}
# A leitura pessoal só ocorre depois dos dois caches.
```

A resposta pessoal é gravada nos dois caches em `main.py:87–88`. [`app/assistant/hr.py:18–23`](../../app/assistant/hr.py) consulta o RH corretamente quando alcançado; não é alcançado nesse hit. Acrescentar apenas o tenant não separaria Ana de Carlos; acrescentar apenas a pessoa ainda não garantiria atualidade.

## Correção e validação

ADR: [0001 — Cache de respostas](../adr/0001-cache-respostas.md). Perguntas pessoais são detectadas antes dos caches, não leem nem gravam respostas e consultam o RH a cada requisição. Validado por:

| ID | Critério de aceitação |
|---|---|
| `inc02-saldo-por-pessoa` | Após Ana receber 18, Carlos recebe seus próprios 7 dias. |
| `inc02-saldo-atualizado` | Em cenário isolado de Carlos, consulta antes e depois do PATCH reflete 7 e 5, respectivamente. |

```bash
python3 evals/run.py --clean --only inc02-saldo-por-pessoa,inc02-saldo-atualizado
```

Os dois itens passaram nos gates locais de production e development. A limpeza atinge somente o projeto próprio descartável da suíte, não volumes preexistentes.
