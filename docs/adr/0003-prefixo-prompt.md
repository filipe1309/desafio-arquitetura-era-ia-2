# 0003. Colocar o manual estável antes da data e hora

Status: aceita

Nível: software

## Contexto

No INC-04, duas chamadas `answer` tiveram zero tokens cacheados pelo provider.
A feature de 12/08 colocou timestamp no começo do system prompt, antes do manual.
O provider compara prefixos serializados, não o significado das instruções.

## Opções consideradas

1. Retirar a data/hora: viola a feature e o requisito.
2. Aumentar o prompt ou trocar provider: não corrige a causa.
3. Preservar manual e timestamp, invertendo sua ordem.

## Decisão

`system_prompt()` retorna `MANUAL` primeiro e a data/hora atual depois.
Mensagens user e o formato `TASK: answer` permanecem. Cada chamada recebe
um timestamp novo; o prefixo estável existente é suficiente para o mínimo
de 1.024 tokens do provider.

## Consequências

O modelo continua sendo chamado em cache miss de resposta, mas parte da entrada
passa a custar menos. Não se promete razão fixa de economia: o número de tokens,
o prefixo e os preços determinam cada custo. Não há padding artificial.

## Evidência

`inc04-prefixo` exige duas origens `model` e pelo menos 1.024 tokens cacheados
na segunda chamada `answer`. `otel-captura-ambiente` confere timestamp atual
na mensagem system em development. Com ambiente recém-subido conforme o README,
o provider permite consultar custo e duração depois da execução sem `--clean`:

```bash
python3 evals/run.py --only inc04-prefixo
curl --fail-with-body -sS 'localhost:8090/admin/calls?last=10'
```

Na reprodução original, os custos foram US$ 0,0044625 e US$ 0,0045175,
ambos com `cached_tokens=0`; esses valores são observações, não metas.
