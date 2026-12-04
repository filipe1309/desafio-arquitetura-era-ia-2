"""Gate pareado: resultados críticos e erros nunca viram aprovação por média."""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from run import EvalError, load_cases

ROOT = Path(__file__).resolve().parents[1]


def index_results(report, *, baseline=False):
    results = report.get("results") if isinstance(report, dict) else None
    if not isinstance(results, list) or not results:
        raise ValueError("relatório sem resultados")
    indexed = {}
    for result in results:
        if not isinstance(result, dict):
            raise ValueError("resultado não é um objeto")
        identifier = result.get("id")
        if not isinstance(identifier, str) or not identifier or identifier in indexed:
            raise ValueError("ID vazio ou duplicado no relatório")
        if result.get("status") not in {"pass", "fail", "error"}:
            raise ValueError(f"{identifier}: estado inválido")
        if baseline and result["status"] == "error":
            raise ValueError(f"{identifier}: baseline contém erro de avaliador")
        indexed[identifier] = result
    return indexed


def compare_reports(baseline, current, expected_ids=None):
    before = index_results(baseline, baseline=True)
    now = index_results(current)
    rows = []
    expected = set(before) | (set() if expected_ids is None else set(expected_ids))
    if expected_ids is not None and set(now) - set(expected_ids):
        raise ValueError("relatório contém IDs fora do dataset")
    for identifier in list(now) + sorted(expected - set(now)):
        old = before.get(identifier, {})
        result = now.get(identifier, {})
        previous = old.get("status", "new")
        status = result.get("status", "missing")
        incident = old.get("incident") or result.get("incident")
        passed = status == "pass" or (
            status == "fail" and previous == "fail" and not incident
        )
        rows.append({
            "id": identifier,
            "incident": incident,
            "baseline": previous,
            "current": status,
            "passed": passed,
            "reason": result.get("reason", "item obrigatório ausente no relatório atual"),
        })
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean", action="store_true", help="suíte em projeto descartável próprio")
    parser.add_argument("--environment", choices=("production", "development"), default="production")
    args = parser.parse_args(argv)
    baseline_path = ROOT / "evals/baselines/v1-baseline.json"
    output = ROOT / "evals/reports" / (
        "gate-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json"
    )
    try:
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        index_results(baseline, baseline=True)
        command = [sys.executable, str(ROOT / "evals/run.py"), "--output", str(output),
                   "--environment", args.environment]
        if args.clean:
            command.append("--clean")
        completed = subprocess.run(command, cwd=ROOT, check=False)
        if completed.returncode not in {0, 1, 2}:
            print(f"gate: ERRO de avaliador (saída {completed.returncode}); relatório: {output}", file=sys.stderr)
            return 2
        current = json.loads(output.read_text(encoding="utf-8"))
        rows = compare_reports(baseline, current, expected_ids={case["id"] for case in load_cases()})
    except (OSError, ValueError, EvalError, TimeoutError) as error:
        print(f"gate: ERRO de avaliador: {error}", file=sys.stderr)
        return 2
    for row in rows:
        label = "PASS" if row["passed"] else "FAIL"
        incident = f" ({row['incident']})" if row["incident"] else ""
        print(f"{label} {row['id']}{incident} baseline: {row['baseline'].upper()} agora: {row['current'].upper()}")
        if not row["passed"]:
            print(f"motivo: {row['reason']}")
    failures = sum(not row["passed"] for row in rows)
    print(f"gate: {'REPROVADO' if failures else 'APROVADO'} ({failures} itens reprovados)")
    return 2 if completed.returncode == 2 else int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
