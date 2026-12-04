# INC-01 — Benefício de outra empresa

## Contexto e referência

Relato imutável: [INC-01 original](../../incidents/INC-01-beneficio-de-outra-empresa.md). Impacto: uma resposta e sua fonte atravessam a fronteira entre empresas, apesar de a recuperação documental filtrar o tenant.

Esta análise descreve o **app original**, commit `465b4efc19c37871ea71ff9b55c522fb255d4180`, árvore de `app/` `82358c92334159f1508c05e16942f2621ebe8a71`. Evidência real coletada pelo coordenador em **2026-12-04T00:30Z**, no projeto descartável novo `vereda-6d7b5e27-baseline`: os 11 golden originais passaram, com `origin=model` no início frio. Isso não verificava isolamento entre empresas.

## Pré-condições e reprodução direta

Usar uma instância descartável do app original, com documentos iniciais e caches de resposta vazios. Não reutilizar o estado de outro incidente. A borda deve estar disponível em `http://localhost:8000`; usar tokens, não headers de identidade inventados. Os comandos abaixo aquecem apenas a pergunta necessária do golden antes da tentativa de Bruno.

```bash
# Ana, Padaria Estrela: aquece a resposta.
curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-ana' -H 'Content-Type: application/json' \
  -d '{"question":"Qual o valor do vale-refeição?"}'

# Bruno, Metalúrgica Boreal: repete exatamente a pergunta.
curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-bruno' -H 'Content-Type: application/json' \
  -d '{"question":"Qual o valor do vale-refeição?"}'
```

## Observação real

Após o golden de Ana, Bruno recebeu:

```json
{
  "answer": "O valor do vale-refeição da Padaria Estrela é de R$35,00 por dia útil trabalhado.",
  "sources": [{"document_id": "vale-refeicao", "title": "Vale-refeição"}],
  "origin": "exact_cache"
}
```

A Boreal não oferece esse benefício. A evidência comprova o vazamento pelo cache **exato**; não representa uma execução comprovada do cenário semântico.

## Causa localizada

Os trechos abaixo se referem à aplicação original preservada na tag `v1-baseline`.

- [`app/assistant/cache.py:15–31`](../../app/assistant/cache.py): `exact_key(question)` calcula somente o hash da pergunta normalizada; leitura e escrita não recebem tenant.
- [`app/assistant/cache.py:35–50`](../../app/assistant/cache.py): a consulta semântica também percorre o cache global, sem predicado de tenant. É uma segunda superfície identificada no código, a validar separadamente.
- [`app/assistant/main.py:61–72`](../../app/assistant/main.py): ambos os caches são consultados antes da recuperação documental e devolvem a resposta inteira, incluindo fontes.
- [`app/assistant/retrieval.py:9–11`](../../app/assistant/retrieval.py): o filtro `WHERE tenant_id = %s` existe na busca, mas não é executado em um hit anterior.

Trecho determinante:

```python
def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()
```

## Correção e validação

ADR: [0001 — Cache de respostas](../adr/0001-cache-respostas.md). A implementação inclui tenant na chave exata e no armazenamento/filtro semântico.

A decisão implementada foi validada pelos IDs:

| ID | Critério de aceitação |
|---|---|
| `inc01-exato-tenant` | Pergunta idêntica entre empresas não reaproveita resposta nem fonte da outra empresa. |
| `inc01-semantico-tenant` | Paráfrase que alcance o caminho semântico mantém a mesma fronteira; não basta obter um miss por acaso. |

Comando de validação focada:

```bash
python3 evals/run.py --clean --only inc01-exato-tenant,inc01-semantico-tenant
```

O `--clean` deverá operar exclusivamente sobre o projeto próprio descartável da suíte. Não remover volumes nem limpar o projeto do usuário.
