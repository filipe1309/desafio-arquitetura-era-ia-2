# 0002. Invalidar os derivados da base por empresa

Status: aceita

Nível: solução

## Contexto

No INC-03, remover `auxilio-academia` não impediu resposta nova pelo modelo
com R$ 80,00 nem resposta antiga pelo cache. `reindex()` percorria somente os
documentos existentes; não removia chunks de documentos excluídos. Atualizar
home office também deixava a resposta anterior no cache.

## Opções consideradas

1. Invalidar só respostas exatas: deixa semântico e índice desatualizados.
2. Rastrear dependências individuais por chunk/versão: complexidade desnecessária.
3. Remover chunks órfãos, substituir alterados e invalidar os dois caches do tenant.

## Decisão

Adotar a terceira opção em `knowledge.reindex()`. Documentos inalterados
mantêm chunks; os alterados substituem seus chunks. Depois da indexação,
`cache.invalidate(tenant_id)` remove respostas exatas e semânticas desse tenant.
As duas remoções de cache usam uma transação. As rotas só retornam sucesso
depois de terminar a reindexação e invalidação.

## Consequências

Uma publicação esfria os caches da empresa, não os da outra. A operação completa
de publicação não é uma única transação: documentos e chunks usam conexões com
autocommit, e embeddings exigem HTTP. Falhas propagam; não se promete atomicidade
distribuída nem recuperação concorrente fora do escopo. A avaliação usa volume
limpo, sem migração dos caches antigos.

## Evidência

`inc03-remocao-repetida`, `inc03-remocao-nova` e `inc03-atualizacao` verificam
ausência do valor/fonte revogados e nova versão em perguntas repetidas/inéditas.

```bash
python3 evals/run.py --clean --only inc03-remocao-repetida,inc03-remocao-nova,inc03-atualizacao
```

Reindexar sem alterações mantém o mesmo conjunto de chunks: hashes são
comparados antes de inserir, e documentos removidos são excluídos do índice.
