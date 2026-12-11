"""Run the routing corpus offline, or with --live using configured Vertex credentials."""
import argparse
import json
import time
from pathlib import Path

from app import followup_source
from agent_catalog import CATALOG
from agent_mentions import select_agent
from router import AgentAccessDenied, _fallback, decide, restrict_to_allowed, semantic_clarification, requested_intent


def evaluate(live=False, case_id=None, delay=0, progress=False):
    cases = []
    for source in sorted((Path(__file__).parent / "evals").glob("routing_cases*.json")):
        cases.extend(json.loads(source.read_text(encoding="utf-8")))
    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("Hay identificadores de evaluación duplicados")
    if case_id:
        selected = {item.strip() for item in case_id.split(",") if item.strip()}
        unknown = selected - set(ids)
        if unknown:
            raise ValueError(f"Casos desconocidos: {', '.join(sorted(unknown))}")
        cases = [case for case in cases if case["id"] in selected]
    results = []
    for index, case in enumerate(cases):
        if live and delay and index:
            time.sleep(delay)
        try:
            selected, question = select_agent(case["question"], case.get("mode", "auto"), CATALOG,
                                              case.get("allowed") or [])
        except PermissionError:
            actual = {"denied": True}
            results.append({"id": case["id"], "passed": bool(case.get("denied")), "actual": actual})
            continue
        except ValueError:
            actual = {"invalid": True}
            results.append({"id": case["id"], "passed": bool(case.get("invalid")), "actual": actual})
            continue
        if semantic_clarification(question):
            actual = {"route": "clarificacion", "agent": ""}
            results.append({"id": case["id"], "passed": actual == {
                "route": case.get("route"), "agent": case.get("agent")}, "actual": actual})
            continue
        try:
            allowed = [selected] if selected else case.get("allowed")
            if live or requested_intent(question) == "alerta":
                plan = decide(question, case.get("history"), allowed, forced_agent=selected)
            else:
                plan = _fallback(question, case.get("history"))
                if selected:
                    plan["data_agent"] = selected
                    if plan["route"] in CATALOG or plan["route"] == "general":
                        plan["route"] = selected
                    plan["router_mode"] = f"Manual @{selected}"
                plan = restrict_to_allowed(plan, question, allowed)
            actual = {"route": plan["route"], "agent": plan["data_agent"]}
            passed = not case.get("denied") and all(actual[key] == case[key] for key in ("route", "agent"))
            if case.get("must_contain"):
                data_question = str(plan.get("data_question") or question).casefold()
                actual["scope_preserved"] = all(term.casefold() in data_question for term in case["must_contain"])
                passed = passed and actual["scope_preserved"]
            if "context" in case:
                source = followup_source(question, case.get("history") or [])
                actual["context"] = bool(source and source.get("route") == plan["data_agent"])
                passed = passed and actual["context"] == case["context"]
            if live and not selected and plan.get("router_mode") not in ("Gemini", "Gemini + reglas", "avisos pausados"):
                actual["router_mode"] = plan.get("router_mode")
                passed = False
        except AgentAccessDenied:
            actual = {"denied": True}
            passed = bool(case.get("denied"))
        results.append({"id": case["id"], "passed": passed, "actual": actual})
        if progress:
            print(("PASS" if passed else "FAIL") + " " + case["id"] + " " + json.dumps(actual, ensure_ascii=False), flush=True)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Call Vertex AI; requires credentials and incurs usage")
    parser.add_argument("--case", help="Run one case by ID")
    parser.add_argument("--delay", type=float, default=0, help="Seconds between live calls to reduce quota errors")
    args = parser.parse_args()
    results = evaluate(live=args.live, case_id=args.case, delay=args.delay, progress=True)
    print(f"{sum(item['passed'] for item in results)}/{len(results)} correct")
    raise SystemExit(0 if all(item["passed"] for item in results) else 1)
