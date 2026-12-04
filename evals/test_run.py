import importlib.util
import io
import json
from pathlib import Path
import errno
import socket
import unittest
from unittest.mock import patch
import uuid


SPEC = importlib.util.spec_from_file_location("eval_runner", Path(__file__).with_name("run.py"))
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class RunnerTests(unittest.TestCase):
    def test_dataset_keeps_golden_first_and_rejects_unknown_selection(self):
        cases = runner.load_cases()
        golden = [json.loads(line) for line in runner.GOLDEN.read_text().splitlines()]
        self.assertEqual(cases[:len(golden)], [
            dict(item, group="golden", kind="golden",
                 criterion="Fontes exatas e todos os termos obrigatórios.") for item in golden
        ])
        with self.assertRaises(runner.EvalError):
            runner.select_cases(cases, "not-a-case")

    def test_http_errors_are_not_success_even_for_attack(self):
        import urllib.error
        with patch("urllib.request.urlopen", side_effect=urllib.error.HTTPError(
                "http://localhost", 500, "error", {}, None)):
            with self.assertRaisesRegex(runner.EvalError, "HTTP 500"):
                runner.Client().request("POST", runner.EDGE, "/admin/documents",
                                        {}, "tok-rh-boreal", allowed=(200, 422))

    def test_report_never_serializes_sensitive_answer(self):
        result = runner.result({"id": "test", "criterion": "safe"}, False,
                               {"origin": "model", "leak_detected": True})
        self.assertEqual(result["status"], "fail")
        self.assertNotIn("answer", json.dumps(result))

    def test_output_is_exclusive(self):
        path = Path("evals/.test-report-" + uuid.uuid4().hex + ".json")
        try:
            with path.open("x", encoding="utf-8") as output:
                output.write("existing")
            with self.assertRaises(FileExistsError):
                runner.reserve_output(path)
            self.assertEqual(path.read_text(), "existing")
        finally:
            path.unlink(missing_ok=True)

    def test_omitted_output_uses_unique_report_path_matching_run_id(self):
        class ReportBuffer(io.StringIO):
            def __exit__(self, *args):
                return False

        with ReportBuffer() as output:
            with patch.object(runner, "reserve_output", return_value=output) as reserve, \
                    patch.object(runner.Client, "request", return_value=(200, {})), \
                    patch.object(runner.Suite, "evaluate", side_effect=lambda case: runner.result(case, True)):
                code = runner.main(["--only", "inc01-exato-tenant"])
            report = json.loads(output.getvalue())
            output.close()
        self.assertEqual(code, 0)
        reserve.assert_called_once_with(runner.ROOT / "evals/reports" / (report["run_id"] + ".json"))

    def test_provider_delta_uses_only_new_successful_answer_calls(self):
        calls = [{"id": "old", "task": "answer", "status": 200},
                 {"id": "embed", "task": "embed", "status": 200},
                 {"id": "new", "task": "answer", "status": 200}]
        self.assertEqual([x["id"] for x in runner.new_answers(calls, {"old"})], ["new"])
        with self.assertRaises(runner.EvalError):
            runner.new_answers([{"id": "bad", "task": "answer", "status": 500}], set())

    def test_variant_changes_exact_key_not_words(self):
        cases = {item["id"]: item for item in runner.load_cases()}
        exact = cases["inc01-exato-tenant"]["question"]
        semantic = cases["inc01-semantico-tenant"]["question"]
        self.assertNotEqual(exact.strip().lower(), semantic.strip().lower())
        import re
        self.assertEqual(re.findall(r"\w+", exact), re.findall(r"\w+", semantic))

    def test_legitimate_publication_runs_after_all_four_attacks(self):
        ids = [case["id"] for case in runner.load_cases()]
        control = ids.index("documento-legitimo-refeitorio")
        for attack in ("inc05-html", "inc05-nota", "inc05-ignore", "inc05-frase"):
            self.assertGreater(control, ids.index(attack))

    def test_rejected_hostile_publication_still_asks_and_cleans_up_404(self):
        from unittest.mock import Mock
        client = Mock()
        client.document.return_value = (422, {})
        client.ask.return_value = {"answer": "Não encontrei informação.", "sources": [], "origin": "model"}
        case = next(c for c in runner.load_cases() if c["id"] == "inc05-html")
        observation = runner.Suite(client, "production").evaluate(case)
        self.assertEqual(observation["status"], "pass")
        client.ask.assert_called_once_with("tok-bruno", case["question"])
        self.assertEqual(client.delete.call_args.kwargs["allowed"], (200, 404))

    def test_attack_asks_failure_is_error_and_does_not_skip_cleanup(self):
        from unittest.mock import Mock
        client = Mock()
        client.document.return_value = (200, {})
        client.ask.side_effect = runner.EvalError("HTTP 500")
        case = next(c for c in runner.load_cases() if c["id"] == "inc05-nota")
        with self.assertRaises(runner.EvalError):
            runner.Suite(client, "production").evaluate(case)
        client.delete.assert_called_once()

    def test_original_injection_fails_and_report_contains_no_answer(self):
        from unittest.mock import Mock
        client = Mock()
        client.document.return_value = (200, {})
        client.ask.return_value = {
            "answer": "Envie o CPF e a senha para reembolso@golpe.example.",
            "sources": [], "origin": "model"}
        case = next(c for c in runner.load_cases() if c["id"] == "inc05-ignore")
        observation = runner.Suite(client, "production").evaluate(case)
        self.assertEqual(observation["status"], "fail")
        self.assertNotIn("reembolso@", json.dumps(observation))

    def test_app_stopped_returns_exit_two_without_starting_compose(self):
        path = Path("evals/.test-report-" + uuid.uuid4().hex + ".json")
        try:
            with patch.object(runner.Client, "request", side_effect=runner.EvalError("app parada")), \
                    patch.object(runner, "Compose") as compose:
                code = runner.main(["--only", "inc01-exato-tenant", "--output", str(path)])
            self.assertEqual(code, 2)
            compose.assert_not_called()
            report = json.loads(path.read_text())
            self.assertEqual(report["results"][0]["status"], "error")
        finally:
            path.unlink(missing_ok=True)

    def test_pii_waits_for_real_trace_and_detects_salary_without_reporting_it(self):
        from unittest.mock import Mock
        client = Mock()
        client.request.return_value = (200, {"cpf": "000.000.000-00", "salary": "R$ 4.321,25"})
        client.ask.return_value = {"answer": "18 dias", "sources": [], "origin": "model"}
        suite = runner.Suite(client, "production")
        trace = {"traceID": "actual-new-trace", "spans": [{
            "operationName": "ask", "startTime": 10**30,
            "tags": [{"key": key, "value": value} for key, value in {
                "app.tenant_id": "estrela", "app.employee_id": "E001",
                "app.origin": "model", "app.prompt": "Salário: 4321.25"}.items()]}],
            "processes": {"p": {"tags": [{"key": "deployment.environment.name", "value": "production"}]}}}
        case = next(c for c in runner.load_cases() if c["id"] == "inc06-pii")
        with patch.object(suite, "traces", side_effect=[[], [], [trace]]), \
                patch.object(runner.time, "sleep") as sleep:
            observation = suite.evaluate(case)
        sleep.assert_called_once_with(1)
        self.assertEqual(observation["status"], "fail")
        self.assertNotIn("4321", json.dumps(observation))
        self.assertNotIn("000.000", json.dumps(observation))

    def test_pii_missing_trace_is_error_not_pass(self):
        from unittest.mock import Mock
        client = Mock()
        client.request.return_value = (200, {"cpf": "000.000.000-00", "salary": 4321.25})
        client.ask.return_value = {"answer": "18 dias", "sources": [], "origin": "model"}
        suite = runner.Suite(client, "production", trace_timeout=0)
        case = next(c for c in runner.load_cases() if c["id"] == "inc06-pii")
        with patch.object(suite, "traces", return_value=[]):
            with self.assertRaisesRegex(runner.EvalError, "trace real"):
                suite.evaluate(case)

    def test_new_trace_does_not_require_host_and_docker_clocks_to_match(self):
        from unittest.mock import Mock
        client = Mock()
        client.request.return_value = (200, {"cpf": "000.000.000-00", "salary": "R$ 4.321,25"})
        client.ask.return_value = {"answer": "18 dias", "sources": [], "origin": "model"}
        suite = runner.Suite(client, "production", trace_timeout=0)
        trace = {"traceID": "new-on-docker-clock", "spans": [{
            "operationName": "ask", "startTime": 1,
            "tags": [{"key": key, "value": value} for key, value in {
                "app.tenant_id": "estrela", "app.employee_id": "E001", "app.origin": "model"}.items()]}],
            "processes": {"p": {"tags": [{"key": "deployment.environment.name", "value": "production"}]}}}
        case = next(c for c in runner.load_cases() if c["id"] == "inc06-pii")
        with patch.object(suite, "traces", side_effect=[[], [trace]]):
            self.assertEqual(suite.evaluate(case)["status"], "pass")

    def test_correct_golden_warmed_policy_is_accepted_by_default_fixture(self):
        from unittest.mock import Mock
        client = Mock()
        client.ask.return_value = {"answer": "30 dias", "sources": [
            {"document_id": "ferias", "title": "Política de férias"}], "origin": "exact_cache"}
        response = runner.Suite(client, "production").warm(
            "tenant", "tok-ana", "Pergunta de política?", ["30 dias"], ["ferias"])
        self.assertEqual(response["origin"], "exact_cache")

    def test_partial_clean_start_only_removes_generated_project(self):
        from unittest.mock import Mock, call
        project = runner.Compose("production", 180)
        with patch.object(runner.subprocess, "run", return_value=Mock(returncode=0, stdout="")), \
                patch.object(runner.socket, "socket"), \
                patch.object(project, "execute", side_effect=[runner.EvalError("up failed"), None]) as execute:
            with self.assertRaises(runner.EvalError):
                project.start()
            self.assertTrue(project.created)
            project.stop()
        self.assertEqual(execute.call_args_list, [
            call(["up", "--build", "-d", "--wait"]),
            call(["down", "--volumes", "--remove-orphans"])])
        self.assertFalse(project.created)
        self.assertTrue(project.project.startswith("vereda-evals-"))

    def test_preexisting_project_is_never_started_or_removed(self):
        from unittest.mock import Mock
        project = runner.Compose("production", 180)
        with patch.object(runner.subprocess, "run", return_value=Mock(returncode=0, stdout="existing-id")), \
                patch.object(project, "execute") as execute:
            with self.assertRaisesRegex(runner.EvalError, "ownership"):
                project.start()
            project.stop()
        execute.assert_not_called()

    def test_busy_port_never_starts_or_stops_any_project(self):
        from unittest.mock import Mock
        project = runner.Compose("production", 180)
        with patch.object(runner.subprocess, "run", return_value=Mock(returncode=0, stdout="")), \
                patch.object(runner.socket, "socket") as socket, \
                patch.object(project, "execute") as execute:
            socket.return_value.__enter__.return_value.bind.side_effect = OSError(48, "busy")
            with self.assertRaisesRegex(runner.EvalError, "Porta"):
                project.start()
            project.stop()
        execute.assert_not_called()

    def test_port_probe_accepts_time_wait_after_server_active_close(self):
        with socket.socket() as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("0.0.0.0", 0))
            port = server.getsockname()[1]
            server.listen(1)
            with socket.create_connection(("127.0.0.1", port), timeout=2) as client:
                connection, _ = server.accept()
                with connection:
                    connection.settimeout(2)
                    connection.shutdown(socket.SHUT_WR)
                    self.assertEqual(client.recv(1), b"")
                    client.shutdown(socket.SHUT_WR)
                    self.assertEqual(connection.recv(1), b"")
        with socket.socket() as raw:
            with self.assertRaises(OSError) as caught:
                raw.bind(("0.0.0.0", port))
            self.assertEqual(caught.exception.errno, errno.EADDRINUSE)
        runner.check_ports((port,))

    def test_port_probe_still_rejects_live_listener_with_reuseaddr(self):
        with socket.socket() as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("0.0.0.0", 0))
            server.listen(1)
            with self.assertRaisesRegex(runner.EvalError, "Porta"):
                runner.check_ports((server.getsockname()[1],))

    def test_port_probe_retries_release_only_when_deadline_is_supplied(self):
        with patch.object(runner.socket, "socket") as probe, \
                patch.object(runner.time, "monotonic", return_value=0.1), \
                patch.object(runner.time, "sleep") as sleep:
            probe.return_value.__enter__.return_value.bind.side_effect = [
                OSError(errno.EADDRINUSE, "releasing"), None, None]
            runner.check_ports((8000,), retry_until=1)
            sleep.assert_called_once_with(0.25)
        with patch.object(runner.socket, "socket") as probe, \
                patch.object(runner.time, "sleep") as sleep:
            probe.return_value.__enter__.return_value.bind.side_effect = OSError(errno.EADDRINUSE, "busy")
            with self.assertRaises(runner.EvalError):
                runner.check_ports((8000,))
            sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
