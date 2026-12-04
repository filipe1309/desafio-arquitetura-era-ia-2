"""Independent telemetry checks: PYTHONPATH=app python -m unittest evals.test_telemetry."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import unittest
from unittest.mock import patch
from uuid import uuid4


class ChatTelemetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global httpx, TracerProvider, SimpleSpanProcessor, InMemorySpanExporter
        global StatusCode, config, llm, telemetry
        import httpx
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
        from opentelemetry.trace import StatusCode

        from assistant import config, llm, telemetry

    def setUp(self):
        self.exporter = InMemorySpanExporter()
        self.provider = TracerProvider()
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.addCleanup(self.provider.shutdown)
        self.tracer = self.provider.get_tracer("test")
        self.patch_tracer = patch.object(telemetry, "tracer", self.tracer)
        self.patch_tracer.start()
        self.addCleanup(self.patch_tracer.stop)
        self.messages = [
            {"role": "system", "content": "Você é o assistente de RH."},
            {"role": "user", "content": 'Hoje: 03/12/2026 21:00.\nPergunta: "Férias?"'},
        ]
        self.usage = {
            "prompt_tokens": 123,
            "completion_tokens": 45,
            "total_tokens": 168,
            "prompt_tokens_details": {"cached_tokens": 67},
        }
        self.requests = []

    def client(self, *, status=200, usage=True):
        def respond(request):
            self.requests.append(json.loads(request.content))
            body = {"choices": [{"message": {"content": "Resposta privada."}}]}
            if usage:
                body["usage"] = self.usage
            return httpx.Response(status, json=body)

        client = httpx.Client(
            base_url="http://provider.test/openai/v1",
            transport=httpx.MockTransport(respond),
        )
        self.addCleanup(client.close)
        return patch.object(llm, "_client", client)

    def test_development_records_complete_unicode_messages_and_child_usage(self):
        with patch.object(config, "APP_ENV", "development"), self.client():
            with self.tracer.start_as_current_span("ask") as root:
                result = llm.chat(self.messages)
        self.assertEqual(result, ("Resposta privada.", self.usage))
        spans = self.exporter.get_finished_spans()
        self.assertEqual([span.name for span in spans], ["gen_ai.chat", "ask"])
        chat = spans[0]
        self.assertEqual(chat.parent.span_id, root.get_span_context().span_id)
        self.assertEqual(chat.attributes["gen_ai.input.messages"],
                         json.dumps(self.messages, ensure_ascii=False))
        self.assertEqual(chat.attributes["gen_ai.request.model"], config.CHAT_MODEL)
        self.assertEqual(chat.attributes["gen_ai.usage.input_tokens"], 123)
        self.assertEqual(chat.attributes["gen_ai.usage.output_tokens"], 45)
        self.assertEqual(chat.attributes["gen_ai.usage.cache_read.input_tokens"], 67)
        self.assertFalse(any("Resposta privada." in str(value)
                             for value in chat.attributes.values()))
        self.assertEqual(self.requests, [{"model": config.CHAT_MODEL, "messages": self.messages}])

    def test_production_and_unknown_environments_capture_no_content(self):
        for environment in ("production", "staging", "Development", ""):
            with self.subTest(environment=environment):
                self.exporter.clear()
                with patch.object(config, "APP_ENV", environment), self.client():
                    llm.chat(self.messages)
                spans = self.exporter.get_finished_spans()
                self.assertEqual(len(spans), 1)
                self.assertEqual(set(spans[0].attributes), {
                    "gen_ai.request.model",
                    "gen_ai.usage.input_tokens",
                    "gen_ai.usage.output_tokens",
                    "gen_ai.usage.cache_read.input_tokens",
                })

    def test_provider_without_usage_remains_compatible(self):
        with patch.object(config, "APP_ENV", "production"), self.client(usage=False):
            self.assertEqual(llm.chat(self.messages), ("Resposta privada.", {}))
        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].attributes["gen_ai.usage.input_tokens"], 0)
        self.assertEqual(spans[0].attributes["gen_ai.usage.output_tokens"], 0)
        self.assertEqual(spans[0].attributes["gen_ai.usage.cache_read.input_tokens"], 0)

    def test_provider_failure_propagates_and_marks_child_error(self):
        with patch.object(config, "APP_ENV", "production"), self.client(status=503):
            with self.assertRaises(httpx.HTTPStatusError):
                llm.chat(self.messages)
        spans = self.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].status.status_code, StatusCode.ERROR)
        self.assertNotIn("gen_ai.input.messages", spans[0].attributes)


@unittest.skipUnless(os.environ.get("TELEMETRY_COLLECTOR_TESTS") == "1",
                     "Opt in to Docker checks with TELEMETRY_COLLECTOR_TESTS=1")
class CollectorRedactionTests(unittest.TestCase):
    """Uses the real processor, no host ports, and only synthetic file fixtures.

    Run on the Docker host with TELEMETRY_COLLECTOR_TESTS=1 and select this class.
    """

    def test_real_processor_redacts_legacy_and_json_strings_in_both_environments(self):
        root = Path(__file__).resolve().parents[1]
        checks = root / "evals" / f".telemetry-check-{uuid4().hex}"
        checks.mkdir()
        self.addCleanup(shutil.rmtree, checks)
        cpf = "123.456.789-09"
        money = "4.850,00"
        messages = [
            {"role": "system", "content": 'Instruções "RH": 03/12/2026 21:00.'},
            {"role": "user", "content": f"CPF:\n{cpf}\nSalário:\tR${money}\n{money}"},
        ]
        attributes = {
            "app.tenant_id": "estrela",
            "app.employee_id": "E001",
            "app.origin": "model",
            "app.total_tokens": 168,
            "gen_ai.usage.input_tokens": 123,
            "gen_ai.input.messages": json.dumps(messages, ensure_ascii=False),
            "app.prompt": f"CPF {cpf}; Salário: R$ {money}; compacto 12345678909",
            "unknown.content": f"R$3.200,00; R$ 7.400,00; R$ 5.950,00; {cpf}",
            "alternate.salary": "Salário: R$ 4850.00; Salário: 3200; R$7400.50; R$ 5950",
        }

        def attrs(values):
            return [{"key": key, "value": {
                "intValue" if isinstance(value, int) else "stringValue": value,
            }} for key, value in values.items()]

        fixture = {"resourceSpans": [
            {
                "resource": {"attributes": attrs({
                    "service.name": "vereda-assistant",
                    "deployment.environment.name": environment,
                })},
                "scopeSpans": [{"spans": [{
                    "traceId": f"{index:032x}",
                    "spanId": f"{index:016x}",
                    "name": "gen_ai.chat",
                    "startTimeUnixNano": "1796342400000000000",
                    "endTimeUnixNano": "1796342401000000000",
                    "attributes": attrs(attributes),
                    "events": [{
                        "name": "exception",
                        "timeUnixNano": "1796342400500000000",
                        "attributes": attrs({"exception.message": f"{cpf} R$ {money}"}),
                    }, {
                        "name": "alternate-salary",
                        "timeUnixNano": "1796342400500000000",
                        "attributes": attrs({"exception.message": "Salário: 6200.75; R$ 8100.25"}),
                    }],
                }]}],
            }
            for index, environment in enumerate(("production", "development"), 1)
        ]}
        (checks / "input.json").write_text(json.dumps(fixture) + "\n")
        # Merge only the test input/output; retain the production processor pipeline.
        override = {
            "receivers": {"otlpjsonfile": {
                "include": ["/checks/input.json"], "start_at": "beginning",
            }},
            "exporters": {"file/check": {"path": "/checks/output.json"}},
            "service": {"pipelines": {"traces": {
                "receivers": ["otlpjsonfile"], "exporters": ["file/check"],
            }}},
        }
        (checks / "override.json").write_text(json.dumps(override))
        name = f"vereda-telemetry-check-{uuid4().hex}"
        command = [
            "docker", "run", "--rm", "--network", "none", "--name", name,
            "--user", f"{os.getuid()}:{os.getgid()}",
            "-v", f"{root / 'otel' / 'collector.yaml'}:/collector.yaml:ro",
            "-v", f"{checks}:/checks",
            "otel/opentelemetry-collector-contrib:0.140.0",
            "--config=/collector.yaml", "--config=/checks/override.json",
        ]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            output = checks / "output.json"
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if output.exists() and output.stat().st_size:
                    break
                if process.poll() is not None:
                    self.fail("Collector exited before exporting the synthetic fixture: "
                              + process.communicate()[1].decode())
                time.sleep(0.1)
            self.assertTrue(output.exists() and output.stat().st_size,
                            "Collector did not export the synthetic fixture within 30s")
        finally:
            subprocess.run(["docker", "stop", "-t", "5", name],
                           capture_output=True, check=False)
            process.communicate(timeout=15)
        self.assertEqual(process.returncode, 0)
        exported = output.read_text()
        self.assertFalse(any(value in exported for value in (
            cpf, "12345678909", money, "3.200,00", "7.400,00", "5.950,00",
            "4850.00", "3200", "7400.50", "5950", "6200.75", "8100.25",
        )), "Sensitive formatted values reached the test exporter")
        batches = [json.loads(line) for line in exported.splitlines() if line.strip()]
        resources = [resource for batch in batches for resource in batch["resourceSpans"]]
        self.assertEqual(len(resources), 2)
        for resource in resources:
            resource_attrs = {item["key"]: item["value"]["stringValue"]
                              for item in resource["resource"]["attributes"]}
            self.assertEqual(resource_attrs["service.name"], "vereda-assistant")
            self.assertIn(resource_attrs["deployment.environment.name"],
                          ("production", "development"))
            span = resource["scopeSpans"][0]["spans"][0]
            actual = {item["key"]: next(iter(item["value"].values()))
                      for item in span["attributes"]}
            self.assertEqual(actual["app.tenant_id"], "estrela")
            self.assertEqual(actual["app.employee_id"], "E001")
            self.assertEqual(actual["app.origin"], "model")
            self.assertEqual(int(actual["app.total_tokens"]), 168)
            self.assertEqual(int(actual["gen_ai.usage.input_tokens"]), 123)
            expected = json.dumps(messages, ensure_ascii=False).replace(
                cpf, "[REDACTED_CPF]").replace(money, "[REDACTED_MONEY]")
            self.assertTrue(actual["gen_ai.input.messages"] == expected,
                            "Redaction changed non-sensitive content or missed JSON escapes")


if __name__ == "__main__":
    unittest.main()
