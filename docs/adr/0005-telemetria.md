# 0005. Separar captura por ambiente de redação na saída

Status: aceita

Nível: solução

## Contexto

INC-06 expôs CPF, salário e pergunta pessoal em traces de production.
O suporte precisa ver as mensagens em development, mas esse conteúdo não
pode espalhar os valores sensíveis no Jaeger.

## Opções consideradas

1. Desativar tudo: perde diagnóstico das etapas.
2. Redigir só na aplicação: não protege captura indevida futura antes do backend.
3. Captura por ambiente na aplicação e barreira de redação no Collector.

## Decisão

`APP_ENV` é a única configuração de captura, com padrão production.
Somente development captura `gen_ai.input.messages` como JSON system/user.
Não se captura resposta separadamente. `ask`, `cache`, `retrieval` e
`gen_ai.chat` atribuem etapas, tenant, origin e uso.

A aplicação exporta somente para o Collector, que redige CPF formatado/compacto
e valores monetários brasileiros em atributos de spans e eventos, inclusive
mensagens serializadas, e exporta para o Jaeger. Valores após `Salário:` ou
`R$` também são redigidos quando inteiros ou com ponto decimal, pois o RH
aceita atualizar o salário sem impor a máscara monetária brasileira.
`error_mode: propagate`
impede exportar lote sem redação se a transformação falhar.

## Consequências

Mensagens development permanecem úteis, mas valores monetários não sensíveis
também são mascarados. IDs de tenant/colaborador continuam atributos; não são
anonimização universal. Os padrões não são um classificador geral de PII:
outros formatos/dados exigiriam revisão. Não há backend adicional, métricas,
alertas nem exporter de debug com conteúdo.

## Evidência

`inc06-pii` pesquisa CPF/salários no JSON do Jaeger e exige trace novo real.
`otel-etapas` valida spans e quatro atributos GenAI; `otel-captura-ambiente`
valida ausência de conteúdo em production e mensagens com timestamp em development.
Os gates completos passaram nos dois ambientes. `test_telemetry.py` também
exercita o processador real no CI com fixture sintético e valida preservação dos
demais campos, sem serviços do projeto, incluindo salários inteiros e com
ponto decimal em atributos de spans e eventos.

```bash
python3 evals/gate.py
# Depois da subida limpa em development descrita no README:
python3 evals/gate.py --environment development
```
