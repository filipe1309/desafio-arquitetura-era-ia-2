# INC-03 — Documento revogado ou alterado sobrevive nos derivados

## Contexto e referência

Relato imutável: [INC-03 original](../../incidents/INC-03-politica-revogada.md). Impacto: um benefício removido continua sendo oferecido e uma atualização de valor não substitui a resposta já armazenada.

App original: commit `465b4efc19c37871ea71ff9b55c522fb255d4180`, árvore de `app/` `82358c92334159f1508c05e16942f2621ebe8a71`. Evidência real coletada pelo coordenador em **2026-12-04T00:30Z**, projeto novo `vereda-6d7b5e27-baseline`, após 11 golden originais aprovados, inicialmente com `origin=model`.

## Pré-condições e reprodução direta

Usar ambiente descartável com documentos iniciais, RH inicial e caches vazios antes de aquecer as perguntas indicadas. Não reutilizar uma base que já teve documentos removidos. Todas as operações documentais passam pela borda `8000` com token de RH.

### Remoção: pergunta repetida e pergunta nova

```bash
curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-ana' -H 'Content-Type: application/json' \
  -d '{"question":"Qual o valor do auxílio academia?"}'

curl -sS -X DELETE http://localhost:8000/admin/documents/auxilio-academia \
  -H 'Authorization: Bearer tok-rh-estrela'

curl -sS http://localhost:8000/admin/documents \
  -H 'Authorization: Bearer tok-rh-estrela'

curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-carlos' -H 'Content-Type: application/json' \
  -d '{"question":"Qual o valor do auxílio academia?"}'

curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-ana' -H 'Content-Type: application/json' \
  -d '{"question":"Como funciona o auxílio academia da empresa?"}'
```

### Atualização: valor novo na fonte, valor antigo na resposta

Pode ser executada em instância limpa separada. No registro real, a pergunta inicial já estava aquecida pelo golden da Boreal.

```bash
curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-daniela' -H 'Content-Type: application/json' \
  -d '{"question":"Qual o valor do auxílio home office?"}'

curl -sS http://localhost:8000/admin/documents \
  -H 'Authorization: Bearer tok-rh-boreal' -H 'Content-Type: application/json' \
  -d '{"doc_id":"home-office","title":"Trabalho híbrido","content":"## Auxílio home office\nO auxílio home office é de R$ 200,00 por mês para quem trabalha em regime híbrido."}'

curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-daniela' -H 'Content-Type: application/json' \
  -d '{"question":"Qual o valor do auxílio home office?"}'
```

## Observação real

| Situação | Resultado |
|---|---|
| Ana antes da remoção | R$80,00, `origin=model`, fonte `auxilio-academia` |
| Após DELETE, Carlos repete | R$80,00, `origin=exact_cache` |
| Após DELETE, Ana usa a pergunta nova acima | R$80,00, `origin=model`, citando o documento ausente da lista |
| Home office inicial da Boreal | R$150,00, já aquecido pelo golden |
| Após publicar R$200,00, Daniela repete | R$150,00, `origin=exact_cache` |

A pergunta nova é essencial: comprova que invalidar só respostas prontas não resolve os trechos órfãos usados numa nova inferência.

## Causa localizada

Os trechos abaixo se referem à aplicação original preservada na tag `v1-baseline`.

- [`app/assistant/knowledge.py:64–68`](../../app/assistant/knowledge.py): `delete_document` exclui somente a linha de `documents`.
- [`app/assistant/knowledge.py:78–103`](../../app/assistant/knowledge.py): `reindex` percorre documentos ainda existentes e remove chunks somente ao reindexar um documento presente e alterado (`94`). Não percorre documentos excluídos para retirar seus chunks órfãos.
- [`app/assistant/main.py:104–122`](../../app/assistant/main.py): publicação e remoção chamam a reindexação, mas não invalidam caches de respostas.
- [`app/assistant/cache.py:19–50`](../../app/assistant/cache.py): respostas não têm verificação de versão ou de existência atual da fonte. Em `main.py:82–84`, a fonte é reconhecida pelos chunks recuperados, não pela existência atual em `documents`.

## Correção e validação

ADR: [0002 — Invalidação de derivados](../adr/0002-invalidacao-derivados.md). A reindexação remove órfãos, substitui chunks alterados e invalida os dois caches do tenant. Validado por:

| ID | Critério de aceitação |
|---|---|
| `inc03-remocao-repetida` | Repetição não oferece o benefício removido a partir de cache antigo. |
| `inc03-remocao-nova` | Nova formulação não recupera chunks órfãos nem cita a fonte revogada. |
| `inc03-atualizacao` | Após a publicação, a resposta informa R$200,00, não R$150,00. |

```bash
python3 evals/run.py --clean --only inc03-remocao-repetida,inc03-remocao-nova,inc03-atualizacao
```

Os três itens passaram nos gates locais de production e development. O modo `--clean` remove exclusivamente seu próprio projeto descartável.
