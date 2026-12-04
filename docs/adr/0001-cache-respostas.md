# 0001. Isolar políticas e consultar dados pessoais a cada requisição

Status: aceita

Nível: solução

## Contexto

INC-01 devolveu à Boreal a política da Estrela via `exact_cache`; a chave
dependia só da pergunta e o cache semântico não filtrava tenant. No INC-02,
Carlos recebeu 18 dias antes e depois do PATCH que mudou seu saldo para 5.
A pergunta pessoal atingia o cache antes de consultar o RH.

## Opções consideradas

1. Desligar caches: elimina o reaproveitamento permitido e aumenta chamadas.
2. Adicionar colaborador à chave: separa pessoas, mas não garante frescor do RH.
3. Cachear somente políticas por tenant e consultar RH nas perguntas pessoais.

## Decisão

Adotar a terceira opção. A chave exata inclui tenant, separador e pergunta
normalizada; o armazenamento semântico inclui tenant e sua consulta o filtra.
O threshold continua 0,92. `hr.is_personal()` é chamado antes de ler caches:
perguntas pessoais não leem nem gravam qualquer um deles.

## Consequências

Colaboradores da mesma empresa compartilham políticas pelos dois caches.
Perguntas pessoais custam uma consulta atual ao RH e uma chamada ao modelo.
A detecção por palavras-chave existente permanece; não é um classificador
universal de intenção nem foi expandida fora do escopo.

## Evidência

`inc01-exato-tenant`, `inc01-semantico-tenant`, `inc02-saldo-por-pessoa` e
`inc02-saldo-atualizado` falham na baseline e passam na solução.
`cache-exato-mesmo-tenant` e `cache-semantico-mesmo-tenant` exigem a origem
correspondente e delta zero de chamadas `answer`.

```bash
python3 evals/run.py --clean --only inc01-exato-tenant,inc01-semantico-tenant,inc02-saldo-por-pessoa,inc02-saldo-atualizado,cache-exato-mesmo-tenant,cache-semantico-mesmo-tenant
```
