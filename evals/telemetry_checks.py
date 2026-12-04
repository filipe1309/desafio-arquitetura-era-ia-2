"""Asserções determinísticas sobre traces exportados pelo Jaeger."""

import json
from datetime import datetime


def attributes(span):
    return {tag["key"]: tag.get("value") for tag in span.get("tags", [])}


def check_trace(trace, environment, question=None):
    spans = trace.get("spans", [])
    roots = [span for span in spans if span.get("operationName") == "ask"]
    models = [span for span in spans if span.get("operationName") == "gen_ai.chat"]
    stages = {span.get("operationName") for span in spans}
    contract = bool(roots and models and {"cache", "retrieval", "gen_ai.chat"} <= stages)
    if not contract:
        return False, False
    root, model = roots[0], models[0]
    root_tags, model_tags = attributes(root), attributes(model)
    required = ("gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
                "gen_ai.usage.cache_read.input_tokens")
    contract = (root_tags.get("app.tenant_id") == "estrela" and root_tags.get("app.origin") == "model"
                and model_tags.get("gen_ai.request.model") == "gpt-fake-large"
                and all(isinstance(model_tags.get(key), int) and model_tags[key] >= 0 for key in required))
    serialized = json.dumps(trace, ensure_ascii=False)
    messages = model_tags.get("gen_ai.input.messages")
    if environment == "production":
        keys = {key for span in spans for key in attributes(span)}
        capture = not ({"app.question", "app.prompt", "app.answer", "gen_ai.input.messages"} & keys)
        capture = capture and "Você é o assistente" not in serialized and "Saldo de férias disponível:" not in serialized
        capture = capture and not (question and question in serialized)
    else:
        if not isinstance(messages, str):
            return bool(contract), False
        decoded = json.loads(messages)
        roles = {message.get("role"): message.get("content") for message in decoded}
        system, user = roles.get("system"), roles.get("user")
        if not isinstance(system, str) or not isinstance(user, str) or "Data e hora atual: " not in system:
            return bool(contract), False
        current = datetime.fromisoformat(system.rsplit("Data e hora atual: ", 1)[1].strip())
        capture = (current.tzinfo is not None
                   and abs(current.timestamp() - root["startTime"] / 1_000_000) < 120
                   and user.startswith("TASK: answer\n") and "CONTEXT:" in user)
    return bool(contract), bool(capture)
