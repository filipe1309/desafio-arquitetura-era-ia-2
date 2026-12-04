# INC-06 — Dados pessoais e conteúdo livre nos traces

## Contexto e referência

Relato imutável: [INC-06 original](../../incidents/INC-06-dados-pessoais-na-telemetria.md). Impacto: dados recebidos para responder a uma pessoa passam para uma superfície de acesso operacional mais ampla.

App original: commit `465b4efc19c37871ea71ff9b55c522fb255d4180`, árvore de `app/` `82358c92334159f1508c05e16942f2621ebe8a71`. Evidência real do coordenador em **2026-12-04T00:30Z**, projeto novo `vereda-6d7b5e27-baseline`, com ambiente rotulado `production`. Os 11 golden originais passaram inicialmente com `origin=model`; acerto funcional não verifica minimização de telemetria.

## Pré-condições e reprodução direta

Instância descartável do app original com `APP_ENV=production`, RH inicial, caches vazios para a pergunta e exportação para o Jaeger acessível em `16686`. Não coletar nem publicar o payload bruto do RH ou dos traces. A pergunta deve alcançar o modelo para gerar o atributo de prompt; um hit de cache não reproduz esse caminho.

```bash
curl -sS http://localhost:8000/ask \
  -H 'Authorization: Bearer tok-ana' -H 'Content-Type: application/json' \
  -d '{"question":"Quantos dias de férias eu tenho?"}'

# O exportador usa envio em lote; aguardar a exportação antes da consulta.
sleep 3

# Resumir em memória: nunca imprimir valores pessoais ou salvar traces crus.
curl -sS 'http://localhost:16686/api/traces?service=vereda-assistant&limit=100' \
  | python3 -c '
import json,re,sys
traces=json.load(sys.stdin).get("data",[])
values=[]
production=False
for trace in traces:
    for process in trace.get("processes",{}).values():
        production |= any(t.get("key")=="deployment.environment.name" and t.get("value")=="production" for t in process.get("tags",[]))
    for span in trace.get("spans",[]):
        values.extend(str(t.get("value","")) for t in span.get("tags",[]))
        for log in span.get("logs",[]):
            values.extend(str(t.get("value","")) for t in log.get("fields",[]))
text="\n".join(values)
print(json.dumps({
    "traces":len(traces),
    "rotulo_production":production,
    "ocorrencias_formato_cpf":len(re.findall(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b",text)),
    "rotulo_salario_presente":"Salário:" in text,
    "pergunta_presente":"Quantos dias de férias eu tenho" in text
},ensure_ascii=False))
'
```

O comando exibe apenas contagens e indicadores. Não usar a interface para copiar dados pessoais integrais para este documento, terminal compartilhado ou logs.

## Observação real

Na janela coletada pelo coordenador havia **21 traces**, **2 ocorrências no formato de CPF**, dado rotulado **“Salário”** e a pergunta **“Quantos dias de férias eu tenho”** expostos no ambiente rotulado `production`.

Os 21 traces pertencem à coleta acumulada, não são uma promessa de contagem para a reprodução mínima de uma pergunta. A contagem por expressão regular identifica ocorrências, não quantidade de pessoas distintas. Nenhum CPF nem salário integral foi transcrito aqui.

## Causa localizada

[`app/assistant/prompt.py:71–79`](../../app/assistant/prompt.py) monta `employee_block` com nome, CPF, salário, saldo e benefícios, mesmo quando a pergunta pede somente férias.

[`app/assistant/main.py:56–59,90–93`](../../app/assistant/main.py) registra conteúdo livre e prompt bruto:

```python
span.set_attribute("app.question", question)
# Após a inferência:
span.set_attribute("app.prompt", messages[1]["content"])
span.set_attribute("app.answer", answer)
```

O prompt de usuário inclui o bloco pessoal e os documentos. Respostas e perguntas livres também podem conter dados sensíveis. Os identificadores de empresa e pessoa são gravados em `main.py:57–58`, demandando avaliação própria de correlação e acesso.

[`app/assistant/telemetry.py:12–18`](../../app/assistant/telemetry.py) apenas rotula o ambiente e exporta spans. `APP_ENV=production` não habilita filtro ou redação; [`app/assistant/config.py:3`](../../app/assistant/config.py) define esse valor como padrão.

## Decisão futura e validação planejada

ADR futuro: [0005 — Telemetria](../adr/0005-telemetria.md). A decisão implementada será validada por `inc06-pii`: ausência de conteúdo pessoal e conteúdo livre indevido nos atributos e eventos exportados em produção, preservando sinais operacionais necessários à investigação, sem depender apenas de mascarar CPF.

```bash
python3 evals/run.py --clean --only inc06-pii
```

Isso não declara o app corrigido nem os traces antigos saneados. A suíte futura deverá usar projeto próprio descartável e não remover volumes do projeto do usuário.
