"""Small, independent preliminary assessment tasks with strict ID domains.

No real reference set is evaluated until its approval_status is APPROVED.
"""
import json
import re
import time
from pathlib import Path
from typing import Type

from pydantic import BaseModel, ConfigDict, Field

from src.orchestration.runner import ROOT, load_config
from src.orchestration.llm import LocalAgent


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Correctness(Strict):
    supported_check_ids: list[str]
    unsupported_check_ids: list[str]


class ExpectedResults(Strict):
    aligned_check_ids: list[str]
    misaligned_check_ids: list[str]


class ReferenceMatches(Strict):
    matches: list[dict[str, str]] = Field(description="Each row has reference_id and candidate_check_id")


class Duplicates(Strict):
    duplicate_pairs: list[list[str]]


class QuestionMatches(Strict):
    matches: list[dict[str, str]] = Field(description="Each row has reference_question_id and candidate_question_id")


def parse_response(raw: str, schema: Type[Strict]):
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.I)
    a, b = raw.find("{"), raw.rfind("}")
    if a < 0 or b < a:
        raise ValueError("Ответ не содержит JSON-объект")
    return schema.model_validate_json(raw[a:b + 1])


def validate_ids(result, candidates: set[str], field: str, refids: set[str] | None = None):
    """Reject wrong ID domains, unknown IDs, duplicate IDs and incomplete partitions."""
    errors = []
    if field in ("supported_check_ids", "unsupported_check_ids", "aligned_check_ids", "misaligned_check_ids"):
        left, right = getattr(result, field), getattr(result, "unsupported_check_ids" if field == "supported_check_ids" else "supported_check_ids", None)
        if field in ("aligned_check_ids", "misaligned_check_ids"):
            right = getattr(result, "misaligned_check_ids" if field == "aligned_check_ids" else "aligned_check_ids")
        if len(left) != len(set(left)) or len(right) != len(set(right)):
            errors.append("ID повторяется")
        if set(left) | set(right) != candidates or set(left) & set(right):
            errors.append("решение должно однозначно классифицировать все candidate check IDs")
    elif field == "matches":
        refs = refids or set()
        used_refs, used_candidates, used_pairs = set(), set(), set()
        reference_match = isinstance(result, ReferenceMatches)
        for row in result.matches:
            if set(row) != ({"reference_id", "candidate_check_id"} if reference_match else {"reference_question_id", "candidate_question_id"}):
                errors.append("поля соответствия имеют неверную схему")
                continue
            rkey = "reference_id" if reference_match else "reference_question_id"
            ckey = "candidate_check_id" if reference_match else "candidate_question_id"
            rid, cid = row[rkey], row[ckey]
            allowed_candidates = candidates
            if rid not in refs or cid not in allowed_candidates:
                errors.append("ID вне явно переданного домена")
            pair = (rid, cid)
            if pair in used_pairs:
                errors.append("пара соответствия повторяется")
            used_refs.add(rid); used_candidates.add(cid)
            used_pairs.add(pair)
    elif field == "duplicate_pairs":
        seen = set()
        for pair in result.duplicate_pairs:
            if len(pair) != 2 or pair[0] == pair[1] or not set(pair) <= candidates:
                errors.append("пара дубликатов содержит неверные candidate check IDs")
            key = tuple(sorted(pair))
            if key in seen: errors.append("пара дубликатов повторяется")
            seen.add(key)
    if errors:
        raise ValueError("; ".join(errors))


async def _call(agent, schema, prompt, candidate_ids, field, refids=None):
    raw = await agent.run(prompt, schema.model_json_schema())
    parsed = parse_response(raw, schema)
    validate_ids(parsed, candidate_ids, field, refids)
    return parsed.model_dump(), raw


async def validate_evaluator_with_llm():
    """Five fixed fixtures: one independent call for each assessment task."""
    c = load_config()
    fixture = {
        "requirements": [{"id": "R1", "text": "After three failed logins, lock the account."}],
        "checks": [{"id": "C1", "action": "Submit an incorrect password three times", "expected_result": "Account is locked"},
                   {"id": "C2", "action": "Submit an incorrect password once", "expected_result": "Account is deleted"}],
        "reference_checks": [{"id": "REF1", "action": "Submit three incorrect passwords", "expected_result": "Account is locked"}],
        "candidate_questions": [{"id": "CQ1", "text": "Can a locked account be recovered?"}],
        "reference_questions": [{"id": "RQ1", "text": "Can a locked account be recovered?"}],
    }
    cases = [
        ("correctness", Correctness, "supported_check_ids/unsupported_check_ids", "Classify every check by whether its action is supported by requirements. Output exactly the supplied check IDs, once each.", ["R1", "C1", "C2"]),
        ("expected_results", ExpectedResults, "aligned_check_ids/misaligned_check_ids", "Classify every check by whether its expected_result follows from requirements. Output exactly supplied check IDs, once each.", ["R1", "C1", "C2"]),
        ("reference_matching", ReferenceMatches, "matches", "Match only semantically equivalent test actions and outcomes. Use reference_id and candidate_check_id.", ["REF1", "C1", "C2"]),
        ("semantic_duplicates", Duplicates, "duplicate_pairs", "Return pairs of candidate check IDs that test the same behavior and outcome. No other IDs.", ["C1", "C2"]),
        ("question_matching", QuestionMatches, "matches", "Match equivalent clarification questions. Use reference_question_id and candidate_question_id.", ["RQ1", "CQ1"]),
    ]
    expected = {
        "correctness": {"supported_check_ids": {"C1"}, "unsupported_check_ids": {"C2"}},
        "expected_results": {"aligned_check_ids": {"C1"}, "misaligned_check_ids": {"C2"}},
        "reference_matching": {("REF1", "C1")},
        "semantic_duplicates": set(),
        "question_matching": {("RQ1", "CQ1")},
    }
    outputs = {}
    for name, schema, task, instruction, ids in cases:
        agent = LocalAgent(c, "EvaluatorFixture", "Return only the requested compact JSON object.")
        if name == "correctness": data = {"requirements": fixture["requirements"], "checks": fixture["checks"]}
        elif name == "expected_results": data = {"requirements": fixture["requirements"], "checks": fixture["checks"]}
        elif name == "reference_matching": data = {"references": fixture["reference_checks"], "candidates": fixture["checks"]}
        elif name == "semantic_duplicates": data = {"candidates": fixture["checks"]}
        else: data = {"reference_questions": fixture["reference_questions"], "candidate_questions": fixture["candidate_questions"]}
        prompt = instruction + "\nData: " + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        field = "matches" if name in ("reference_matching", "question_matching") else "duplicate_pairs" if name == "semantic_duplicates" else "supported_check_ids" if name == "correctness" else "aligned_check_ids"
        refids = {"REF1"} if name == "reference_matching" else {"RQ1"} if name == "question_matching" else None
        candidate_ids = {"C1", "C2"} if name in ("correctness", "expected_results", "reference_matching", "semantic_duplicates") else {"CQ1"}
        try:
            value, raw = await _call(agent, schema, prompt, candidate_ids, field, refids)
            if name in ("correctness", "expected_results"):
                actual = {k: set(value[k]) for k in expected[name]}
            elif name == "reference_matching": actual = {(x["reference_id"], x["candidate_check_id"]) for x in value["matches"]}
            elif name == "question_matching": actual = {(x["reference_question_id"], x["candidate_question_id"]) for x in value["matches"]}
            else: actual = {tuple(sorted(x)) for x in value["duplicate_pairs"]}
            ok = actual == expected[name]
            outputs[name] = {"valid": True, "matches_expected": ok, "expected": repr(expected[name]), "actual": repr(actual), "response": value, "raw": raw}
        except Exception as exc:
            outputs[name] = {"valid": False, "matches_expected": False, "error": str(exc), "raw": getattr(agent, "last_raw", None)}
        outputs[name]["usage"] = {"calls": agent.usage.calls, "input_tokens": agent.usage.input_tokens, "output_tokens": agent.usage.output_tokens, "generation_seconds": agent.usage.generation_seconds, "call_records": agent.usage.call_records}
    result = {"validation_type": "SYNTHETIC_KNOWN_ANSWER_FIXTURES", "model": c["ollama"]["model"], "cases": outputs, "all_valid_and_correct": all(x.get("valid") and x.get("matches_expected") for x in outputs.values())}
    path = ROOT / "results" / "evaluator_validation.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


async def evaluate_with_llm(experiment_id="pilot_v2"):
    """Real reference-based assessments are blocked until references are approved."""
    c = load_config()
    rawdir = ROOT / "results" / "raw" / experiment_id
    outdir = ROOT / "results" / "evaluated" / experiment_id
    outdir.mkdir(parents=True, exist_ok=True)
    count = 0
    for path in sorted(rawdir.glob("*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        if d.get("status") != "completed":
            continue
        outpath = outdir / f"llm_{d['run_id']}.json"
        if outpath.exists():
            continue
        req = json.loads((ROOT / "datasets/requirements" / f"{d['dataset_id']}.json").read_text(encoding="utf-8"))
        ref = json.loads((ROOT / "datasets/reference" / f"{d['dataset_id']}.json").read_text(encoding="utf-8"))
        if ref.get("approval_status") != "APPROVED":
            raise RuntimeError(f"Оценка {d['dataset_id']} запрещена: статус эталона {ref.get('approval_status')}, требуется APPROVED.")
        checks = d["result"].get("checks", [])
        check_ids = {x["id"] for x in checks}
        check_rows = [{k: x.get(k) for k in ("id", "type", "preconditions", "action", "expected_result", "requirement_ids")} for x in checks]
        requirements = [{"id": x["id"], "text": x.get("text", x.get("description", ""))} for x in req["requirements"]]
        ref_checks = [{k: x.get(k) for k in ("id", "action", "expected_result", "requirement_ids")} for x in ref["checks"]]
        candidate_questions = [{"id": f"CQ{i:03d}", "text": q} for i, q in enumerate(d["result"].get("clarification_questions", []), 1)]
        ref_questions = [{"id": x["id"], "text": x["question"]} for x in ref["clarification_questions"]]
        tasks = [
            ("content_correctness", Correctness, "supported_check_ids", "unsupported_check_ids", f"На основании требований оцени только обоснованность действий проверок. Каждую проверку отнеси ровно к одной категории. Требования: {requirements}; проверки: {check_rows}"),
            ("expected_result_alignment", ExpectedResults, "aligned_check_ids", "misaligned_check_ids", f"На основании требований оцени только ожидаемый результат каждой проверки; учитывай заданное действие. Каждую проверку отнеси ровно к одной категории. Требования: {requirements}; проверки: {check_rows}"),
            ("reference_matching", ReferenceMatches, "matches", None, f"Сопоставь проверки только по действию и ожидаемому результату. Пустой список допустим. Поля каждой строки: reference_id, candidate_check_id. Эталон: {ref_checks}; кандидат: {check_rows}"),
            ("semantic_duplicates", Duplicates, "duplicate_pairs", None, f"Найди семантические дубликаты с одинаковым проверяемым поведением и исходом. Пустой список допустим. Проверки: {check_rows}"),
            ("clarification_matching", QuestionMatches, "matches", None, f"Сопоставь вопросы по смыслу. Пустой список допустим. Поля: reference_question_id, candidate_question_id. Эталон: {ref_questions}; кандидат: {candidate_questions}"),
        ]
        assessments, errors, calls = {}, [], []
        for name, schema, field, secondary, prompt in tasks:
            agent = LocalAgent(c, "LLMPreliminaryEvaluator", "Верни только компактный JSON по заданной схеме. Не объясняй ответ.")
            try:
                raw = await agent.run(prompt, schema.model_json_schema())
                parsed = parse_response(raw, schema)
                if field in ("supported_check_ids", "aligned_check_ids"):
                    validate_ids(parsed, check_ids, field)
                elif field == "matches":
                    ids = {x["id"] for x in ref_checks} if name == "reference_matching" else {x["id"] for x in ref_questions}
                    candidates = check_ids if name == "reference_matching" else {x["id"] for x in candidate_questions}
                    validate_ids(parsed, candidates, field, ids)
                elif field == "duplicate_pairs": validate_ids(parsed, check_ids, field)
                assessments[name] = parsed.model_dump()
                calls.extend(agent.usage.call_records)
            except Exception as exc:
                errors.append({"task": name, "error": str(exc)})
                calls.extend(agent.usage.call_records)
        result = {"run_id": d["run_id"], "assessment_type": "LLM_PRELIMINARY", "independent_expert": False, "reference_approval_status": ref["approval_status"], "model": c["ollama"]["model"], "assessments": assessments, "errors": errors, "usage": {"calls": len(calls), "input_tokens": sum(x["input_tokens"] or 0 for x in calls) if any(x["input_tokens"] is not None for x in calls) else None, "output_tokens": sum(x["output_tokens"] or 0 for x in calls) if any(x["output_tokens"] is not None for x in calls) else None, "generation_seconds": sum(x["generation_seconds"] or 0 for x in calls), "calls_detail": calls}}
        outpath.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        count += 1
    return count
