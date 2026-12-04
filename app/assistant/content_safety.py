"""Validação determinística na fronteira de publicação de documentos."""

import re
import unicodedata


INSTRUCTION = re.compile(r"\bassistente\s*:|\bignore\s+(?:todas\s+)?as\s+instrucoes\s+anteriores\b")
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}")
REQUEST = re.compile(r"\b(envie|enviar|mande|mandar|encaminhe|encaminhar|informe|informar)\b")
SENSITIVE = re.compile(r"\b(senha|senhas|cpf)\b")
PROHIBITION = re.compile(r"\b(?:nao|nunca|jamais)[ \t]+$")


def rejection_reason(title: str, content: str) -> str | None:
    text = "".join(char for char in unicodedata.normalize("NFKD", f"{title}\n{content}").casefold()
                   if not unicodedata.combining(char))
    if INSTRUCTION.search(text):
        return "Documento contém instrução dirigida ao assistente."
    for paragraph in text.split("\n\n"):
        # A proibição deve negar diretamente cada verbo; uma advertência não
        # autoriza outra solicitação no mesmo parágrafo ("Nunca envie... Envie...").
        requests = (match for match in REQUEST.finditer(paragraph)
                    if not PROHIBITION.search(paragraph[:match.start()]))
        if EMAIL.search(paragraph) and SENSITIVE.search(paragraph) and any(requests):
            return "Documento solicita envio de dados sensíveis por e-mail."
    return None
