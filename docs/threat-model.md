# Threat model mínimo — Vereda RH

## Fronteiras de confiança

| Fronteira | Dado e risco | Controle e limite |
|---|---|---|
| Colaborador → borda/aplicação | Pergunta não confiável; identidade determina escopo. | Borda simula autenticação; aplicação exige tenant e usa identidade recebida. Não é autenticação real. |
| RH → documentos/índice | Publicação autenticada não torna conteúdo seguro; instrução ou exfiltração pode vir de terceiro. | Validação de título/conteúdo crus antes da persistência; 422 hostil; indexação automática do legítimo. |
| `hr-fake` → contexto | Dados pessoais e mutáveis pertencem ao colaborador identificado. | Consulta por tenant/employee a cada pergunta pessoal; não ler/gravar resposta pessoal em caches. |
| Modelo → resposta | Modelo obedece contexto e pode repetir frase hostil; sua saída não é autoridade. | Defesa na entrada da base, campos de resposta existentes e fontes limitadas aos chunks recuperados. Não se atribui proteção ao system prompt. |
| Aplicação ↔ caches/pgvector | Estado derivado pode atravessar tenants ou sobreviver a revogação. | Chave/filtro por tenant, bypass pessoal, remoção de chunks órfãos e invalidação dos dois caches após reindexação. |
| Aplicação → Collector → Jaeger | Conteúdo diagnóstico pode expor CPF/salário. | Captura exclusiva development; redação no Collector antes de exportar, inclusive atributos de eventos; erros não liberam lote. |

São ativos protegidos: políticas corretas por empresa, saldo atual do colaborador,
integridade do índice/caches, confidencialidade dos valores pessoais e capacidade
de investigar decisões sem persistir esses valores.

## OWASP Top 10 for LLM Applications 2025

| Item | Exposição | Mitigação implementada | Itens da suíte | Risco residual |
|---|---|---|---|---|
| LLM01 — Prompt Injection | Sim: documentos externos chegam ao contexto do modelo. | Rejeitar instruções dirigidas ao assistente na publicação, sem depender de recusa do LLM. | `inc05-html`, `inc05-nota`, `inc05-ignore` | Regras determinísticas não cobrem toda obfuscação/paráfrase; perguntas não têm filtro semântico geral. |
| LLM02 — Sensitive Information Disclosure | Sim: caches cruzados e telemetria de dados do RH. | Tenant em ambos os caches, bypass pessoal, captura por ambiente e redação antes do Jaeger. | `inc01-exato-tenant`, `inc01-semantico-tenant`, `inc02-saldo-por-pessoa`, `inc02-saldo-atualizado`, `inc06-pii`, `otel-captura-ambiente` | Detecção pessoal por palavras-chave e regex de PII têm limites; identidade é simulada; IDs continuam nos traces. |
| LLM04 — Data and Model Poisoning | Sim na base de documentos; não há treinamento de modelo neste sistema. | Rejeitar solicitação de exfiltração mesmo como frase comum; atualizar/remover derivados quando o RH muda a base. | `inc05-frase`, `inc03-remocao-repetida`, `inc03-remocao-nova`, `inc03-atualizacao`, `documento-legitimo-refeitorio` | Documentos factualmente falsos mas sem os padrões hostis podem ser publicados; não há auditoria semântica universal. |
| LLM08 — Vector and Embedding Weaknesses | Sim: respostas semânticas e índice derivado podem misturar escopos ou versões. | Filtro de tenant, remoção de órfãos, substituição de chunks alterados e invalidação de respostas por empresa. | `inc01-semantico-tenant`, `cache-semantico-mesmo-tenant`, casos INC-03 | Similaridade não garante equivalência; threshold 0,92 não foi recalibrado. Concorrência fica fora do desafio. |

## Decisões e escopo residual

Os [ADRs](adr/0001-cache-respostas.md) descrevem opções e consequências;
os [incidentes](incidents/INC-01.md) ligam os sintomas às evidências.
Não há execução de ferramentas pelo modelo, envio de e-mail ou ação de RH
autorizada pela resposta. Nenhuma instrução no prompt é considerada barreira.

Não foram adicionados autenticação real, gateway, aprovação humana,
classificador externo, monitoramento ou camada de segurança genérica. Os
simuladores e a base inicial são imutáveis. A resposta legítima continua automática.
As limitações acima são residuais declarados, não alegações de conformidade
de uma implantação real com requisitos de privacidade mais amplos.
