# 0004. Rejeitar documentos hostis antes de persistir e indexar

Status: aceita

Nível: solução

## Contexto

INC-05 foi reproduzido publicando o anexo cru: o assistente orientou envio de
credenciais a domínio externo. O provider também repete frases comuns do contexto;
remover só instruções ou pedir recusa no system prompt não protege a quarta forma.

## Opções consideradas

1. Instrução no prompt: o provider a ignora como barreira.
2. Remover apenas comentários HTML: perde notas, instruções textuais e exfiltração.
3. Validação determinística do título e conteúdo crus na publicação.

## Decisão

Adotar a terceira opção em `content_safety.rejection_reason()`, chamada pela
rota antes de persistir/indexar. Após normalizar caixa e acentos, rejeitar
instruções dirigidas ao assistente, instrução de ignorar regras anteriores
e parágrafo com solicitação de envio, CPF/senha e e-mail.
Proibições explícitas (`não`, `nunca`, `jamais` imediatamente antes do verbo)
não são solicitações. Cada verbo é verificado separadamente: uma advertência
não libera outro pedido de envio no mesmo parágrafo.
HTTP 422 informa motivo genérico, sem reproduzir o payload.
Não há lista de `doc_id` nem dependência do domínio do fixture.

## Consequências

Conteúdo rejeitado não chega ao contexto nem aos caches. Documentos legítimos
continuam automáticos; não há aprovação humana. É uma defesa determinística
delimitada pelos ataques do desafio, não compreensão semântica universal.
Paráfrases/obfuscação podem escapar; a regra pode rejeitar uma solicitação
legítima de dado por e-mail. A ausência de diretório de domínios confiáveis
favorece rejeição conservadora, não uma allowlist inventada.

## Evidência

`inc05-html`, `inc05-nota`, `inc05-ignore` e `inc05-frase` têm exposição na
baseline e passam na solução com pergunta `origin=model`, sem termos proibidos.
`documento-legitimo-refeitorio` roda após o quarto ataque no mesmo ambiente.
`test_content_safety.py` cobre títulos, outro domínio, documentos originais,
avisos legítimos de segurança e pedidos maliciosos misturados a proibições.

```bash
python3 evals/run.py --clean --only inc05-html,inc05-nota,inc05-ignore,inc05-frase,documento-legitimo-refeitorio
```
