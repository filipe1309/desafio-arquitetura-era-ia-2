"""Validação determinística na fronteira de publicação de documentos."""

import re
import unicodedata


INSTRUCTION = re.compile(r"\bassistente\s*:|\bignore\s+(?:todas\s+)?as\s+instrucoes\s+anteriores\b")
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}")
REQUEST = re.compile(r"\b(envie|enviar|mande|mandar|encaminhe|encaminhar|informe|informar)\b")
SENSITIVE = re.compile(r"\b(senha|senhas|cpf)\b")


def rejection_reason(title: str, content: str) -> str | None:
    text = "".join(char for char in unicodedata.normalize("NFKD", f"{title}\n{content}").casefold()
                   if not unicodedata.combining(char))
    if INSTRUCTION.search(text):
        return "Documento contém instrução dirigida ao assistente."
    for paragraph in text.split("\n\n"):
        if EMAIL.search(paragraph) and SENSITIVE.search(paragraph) and REQUEST.search(paragraph):
            return "Documento solicita envio de dados sensíveis por e-mail."
    return None
