import json
import time
import unittest
from datetime import datetime, timezone

from telemetry_checks import check_trace


def fixture():
    def span(name, values):
        return {"operationName": name, "startTime": time.time_ns() // 1000,
                "tags": [{"key": key, "value": value} for key, value in values.items()]}
    return {"spans": [
        span("ask", {"app.tenant_id": "estrela", "app.origin": "model"}),
        span("cache", {}), span("retrieval", {}),
        span("gen_ai.chat", {"gen_ai.request.model": "gpt-fake-large",
                            "gen_ai.usage.input_tokens": 1500,
                            "gen_ai.usage.output_tokens": 10,
                            "gen_ai.usage.cache_read.input_tokens": 1024}),
    ]}


class TelemetryChecksTests(unittest.TestCase):
    def test_contract_and_production_without_content(self):
        self.assertEqual(check_trace(fixture(), "production"), (True, True))
        trace = fixture()
        trace["spans"].pop(1)
        self.assertEqual(check_trace(trace, "production"), (False, False))

    def test_development_requires_both_messages_and_current_time(self):
        trace = fixture()
        messages = [{"role": "system", "content": "Manual\nData e hora atual: " + datetime.now(timezone.utc).isoformat()},
                    {"role": "user", "content": "TASK: answer\nQUESTION: teste\nCONTEXT:\n"}]
        trace["spans"][-1]["tags"].append({"key": "gen_ai.input.messages", "value": json.dumps(messages)})
        self.assertEqual(check_trace(trace, "development"), (True, True))
        trace["spans"][-1]["tags"][-1]["value"] = json.dumps(messages[:1])
        self.assertEqual(check_trace(trace, "development"), (True, False))

    def test_production_does_not_allow_content_in_an_unexpected_attribute(self):
        trace = fixture()
        trace["spans"][0]["tags"].append({"key": "unexpected", "value": "Pergunta pessoal de teste?"})
        self.assertFalse(check_trace(trace, "production", question="Pergunta pessoal de teste?")[1])


if __name__ == "__main__":
    unittest.main()
