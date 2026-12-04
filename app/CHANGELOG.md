# Changelog do assistente

## Correções do desafio
- Isolamento por tenant nos caches exato e semântico; perguntas pessoais não são cacheadas.
- Reindexação remove chunks órfãos e invalida respostas da empresa após alterações.
- Manual estável precede a data/hora atual para preservar o cache de prefixo do provider.
- Publicação valida conteúdo hostil antes da persistência e retorna 422 quando rejeitado.
- Traces por etapa passam pelo Collector; conteúdo somente em development, com redação antes do Jaeger.

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
