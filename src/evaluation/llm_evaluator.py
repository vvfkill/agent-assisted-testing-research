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


class InvalidStructuredResponse(ValueError):
    def __init__(self, message, raw):
        super().__init__(message)
        self.raw = raw


async def _call(agent, schema, prompt, candidate_ids, field, refids=None):
    raw = await agent.run(prompt, schema.model_json_schema())
    try:
        parsed = parse_response(raw, schema)
        validate_ids(parsed, candidate_ids, field, refids)
        return parsed.model_dump(), raw
    except Exception as exc:
        raise InvalidStructuredResponse(str(exc), raw) from exc


async def _call_with_one_structural_retry(agent, schema, prompt, candidate_ids, field, refids=None):
    """Retry once only when parsing, schema, or ID-domain validation fails."""
    raw_responses, structural_errors = [], []
    current_prompt = prompt
    for attempt in range(2):
        try:
            value, raw = await _call(agent, schema, current_prompt, candidate_ids, field, refids)
            raw_responses.append(raw)
            return value, raw_responses, structural_errors
        except InvalidStructuredResponse as exc:
            raw_responses.append(exc.raw)
            structural_errors.append(str(exc))
            if attempt == 0:
                current_prompt += ("\nThe previous JSON was structurally invalid: " + str(exc) +
                                  ". Return a complete response. For classifications, partition all supplied candidate IDs exactly once into the two disjoint categories. Do not add, omit, or repeat IDs. Follow the same JSON schema.")
            else:
                exc.raw_responses = raw_responses
                exc.structural_errors = structural_errors
                raise
        except Exception as exc:
            exc.raw_responses = raw_responses
            exc.structural_errors = structural_errors
            raise
    raise AssertionError("bounded retry loop ended unexpectedly")


CORRECTNESS_INSTRUCTIONS = (
    "Classify each candidate check by requirement support. Supported means it tests behavior stated or necessarily implied by a "
    "requirement, including a threshold, boundary, or stated prohibition; unsupported means its tested behavior is absent or unrelated. Return a complete, disjoint "
    "partition: every supplied candidate check ID appears exactly once across supported_check_ids and unsupported_check_ids. "
    "No unknown or repeated IDs; empty categories are allowed."
)

EXPECTED_RESULT_INSTRUCTIONS = (
    "Classify each candidate check by whether its expected result follows from the supplied requirements for its stated action. "
    "Return every supplied candidate check ID exactly once across aligned_check_ids and misaligned_check_ids; the categories "
    "must be disjoint and complete. Do not add or repeat IDs."
)

REFERENCE_MATCH_INSTRUCTIONS = (
    "Match only checks that test materially equivalent behavior and observable outcomes. Return a list of objects with "
    "reference_id and candidate_check_id. Empty list is allowed. Use only supplied IDs."
)

DUPLICATE_INSTRUCTIONS = (
    "A pair is a semantic duplicate only when both checks cover the same behavior under materially equivalent inputs and "
    "state, and assert the same observable outcome. Sharing a requirement, feature, or broad intent is not sufficient. "
    "Keep checks separate when input, state, boundary, role, action, or expected outcome changes the behavior being tested. "
    "Return only duplicate pairs; an empty list is allowed. Each pair must contain two distinct supplied candidate check IDs."
)

QUESTION_MATCH_INSTRUCTIONS = (
    "Match questions only when they ask for the same missing information and would resolve the same requirement ambiguity. "
    "Return objects with reference_question_id and candidate_question_id. Empty list is allowed; use only supplied IDs."
)


def _fixture_prompt(instruction, data):
    return instruction + "\nData: " + json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _fixture_actual(name, value):
    if name.startswith("correctness"):
        return {key: set(value[key]) for key in ("supported_check_ids", "unsupported_check_ids")}
    if name.startswith("expected_results"):
        return {key: set(value[key]) for key in ("aligned_check_ids", "misaligned_check_ids")}
    if name.startswith("reference_matching"):
        return {(x["reference_id"], x["candidate_check_id"]) for x in value["matches"]}
    if name.startswith("question_matching"):
        return {(x["reference_question_id"], x["candidate_question_id"]) for x in value["matches"]}
    return {tuple(sorted(x)) for x in value["duplicate_pairs"]}


async def validate_evaluator_with_llm(validation_id="v2"):
    """Run task fixtures and independent controls, preserving all raw attempts."""
    c = load_config()
    login_req = [{"id": "AUTH-R", "text": "After three failed logins, lock the account."}]
    login_checks = [
        {"id": "AUTH-CHECK-A", "action": "Submit an incorrect password three times", "expected_result": "Account is locked", "requirement_ids": ["AUTH-R"]},
        {"id": "AUTH-CHECK-B", "action": "Submit an incorrect password once", "expected_result": "Account is deleted", "requirement_ids": ["AUTH-R"]},
    ]
    order_req = [{"id": "ORDER-R", "text": "A buyer may cancel an order before shipment. A shipped order cannot be cancelled."}]
    order_correctness_checks = [
        {"id": "ORDER-CASE-17", "action": "As buyer, cancel before shipment", "expected_result": "Cancellation succeeds"},
        {"id": "ORDER-CASE-42", "action": "As buyer, change address after processing", "expected_result": "Address is changed"},
        {"id": "ORDER-CASE-83", "action": "As buyer, cancel after shipment", "expected_result": "Cancellation is rejected"},
    ]
    duplicate_controls = [
        {"id": "CHECK-14", "requirement_ids": ["ORDER-RULE"], "preconditions": "Unpaid order, not yet shipped", "action": "Cancel the order", "expected_result": "Order is cancelled"},
        {"id": "CHECK-21", "requirement_ids": ["ORDER-RULE"], "preconditions": "Unpaid order, not yet shipped", "action": "Request cancellation of the order", "expected_result": "Order is cancelled"},
        {"id": "CHECK-37", "requirement_ids": ["ORDER-RULE"], "preconditions": "Order already shipped", "action": "Cancel the order", "expected_result": "Cancellation is rejected and order remains shipped"},
    ]
    fixtures = [
        {"name": "correctness", "schema": Correctness, "field": "supported_check_ids", "candidate_ids": {x["id"] for x in login_checks}, "prompt": _fixture_prompt(CORRECTNESS_INSTRUCTIONS, {"requirements": login_req, "checks": login_checks}), "expected": {"supported_check_ids": {"AUTH-CHECK-A", "AUTH-CHECK-B"}, "unsupported_check_ids": set()}},
        {"name": "expected_results", "schema": ExpectedResults, "field": "aligned_check_ids", "candidate_ids": {x["id"] for x in login_checks}, "prompt": _fixture_prompt(EXPECTED_RESULT_INSTRUCTIONS, {"requirements": login_req, "checks": login_checks}), "expected": {"aligned_check_ids": {"AUTH-CHECK-A"}, "misaligned_check_ids": {"AUTH-CHECK-B"}}},
        {"name": "reference_matching", "schema": ReferenceMatches, "field": "matches", "candidate_ids": {x["id"] for x in login_checks}, "refids": {"AUTH-REF-9"}, "prompt": _fixture_prompt(REFERENCE_MATCH_INSTRUCTIONS, {"references": [{"id": "AUTH-REF-9", "action": "Submit three incorrect passwords", "expected_result": "Account is locked"}], "candidates": login_checks}), "expected": {("AUTH-REF-9", "AUTH-CHECK-A")}},
        {"name": "semantic_duplicates", "schema": Duplicates, "field": "duplicate_pairs", "candidate_ids": {x["id"] for x in login_checks}, "prompt": _fixture_prompt(DUPLICATE_INSTRUCTIONS, {"requirements": login_req, "checks": login_checks}), "expected": set()},
        {"name": "question_matching", "schema": QuestionMatches, "field": "matches", "candidate_ids": {"QUESTION-CANDIDATE-6"}, "refids": {"QUESTION-REF-3"}, "prompt": _fixture_prompt(QUESTION_MATCH_INSTRUCTIONS, {"reference_questions": [{"id": "QUESTION-REF-3", "text": "Can a locked account be recovered?"}], "candidate_questions": [{"id": "QUESTION-CANDIDATE-6", "text": "Can a locked account be recovered?"}]}), "expected": {("QUESTION-REF-3", "QUESTION-CANDIDATE-6")}},
        {"name": "correctness_control", "schema": Correctness, "field": "supported_check_ids", "candidate_ids": {x["id"] for x in order_correctness_checks}, "prompt": _fixture_prompt(CORRECTNESS_INSTRUCTIONS, {"requirements": order_req, "checks": order_correctness_checks}), "expected": {"supported_check_ids": {"ORDER-CASE-17", "ORDER-CASE-83"}, "unsupported_check_ids": {"ORDER-CASE-42"}}},
        {"name": "semantic_duplicates_control", "schema": Duplicates, "field": "duplicate_pairs", "candidate_ids": {x["id"] for x in duplicate_controls}, "prompt": _fixture_prompt(DUPLICATE_INSTRUCTIONS, {"requirements": order_req, "checks": duplicate_controls}), "expected": {("CHECK-14", "CHECK-21")}},
    ]
    outputs = {}
    for spec in fixtures:
        name, agent = spec["name"], LocalAgent(c, "EvaluatorFixture", "Return only the requested compact JSON object.")
        refids = spec.get("refids")
        raw_responses, structural_errors = [], []
        try:
            value, raw_responses, structural_errors = await _call_with_one_structural_retry(agent, spec["schema"], spec["prompt"], spec["candidate_ids"], spec["field"], refids)
            actual = _fixture_actual(name, value)
            outputs[name] = {"valid": True, "matches_expected": actual == spec["expected"], "expected": repr(spec["expected"]), "actual": repr(actual), "response": value}
        except Exception as exc:
            raw_responses = getattr(exc, "raw_responses", raw_responses)
            structural_errors = getattr(exc, "structural_errors", structural_errors)
            outputs[name] = {"valid": False, "matches_expected": False, "error": str(exc)}
        outputs[name]["raw_responses"] = raw_responses
        outputs[name]["raw"] = raw_responses[-1] if raw_responses else None
        outputs[name]["structural_errors"] = structural_errors
        outputs[name]["structural_retries"] = max(0, agent.usage.calls - 1)
        outputs[name]["usage"] = {"calls": agent.usage.calls, "input_tokens": agent.usage.input_tokens, "output_tokens": agent.usage.output_tokens, "generation_seconds": agent.usage.generation_seconds, "call_records": agent.usage.call_records}
    structurally_valid = sum(x.get("valid", False) for x in outputs.values())
    substantively_correct = sum(x.get("valid", False) and x.get("matches_expected", False) for x in outputs.values())
    primary_names = {"correctness", "expected_results", "reference_matching", "semantic_duplicates", "question_matching"}
    primary = [value for name, value in outputs.items() if name in primary_names]
    controls = [value for name, value in outputs.items() if name not in primary_names]
    primary_valid = sum(x.get("valid", False) for x in primary)
    primary_correct = sum(x.get("valid", False) and x.get("matches_expected", False) for x in primary)
    control_valid = sum(x.get("valid", False) for x in controls)
    control_correct = sum(x.get("valid", False) and x.get("matches_expected", False) for x in controls)
    result = {"validation_type": "SYNTHETIC_KNOWN_ANSWER_FIXTURES", "validation_id": validation_id, "baseline_validation": "results/evaluator_validation_v1.json", "model": c["ollama"]["model"], "cases": outputs, "summary": {"cases_total": len(outputs), "structurally_valid_total": structurally_valid, "substantively_correct_total": substantively_correct, "primary_cases": len(primary), "primary_structurally_valid": primary_valid, "primary_substantively_correct": primary_correct, "primary_structural_rate": primary_valid / len(primary), "primary_content_accuracy": primary_correct / len(primary), "independent_controls": len(controls), "control_structurally_valid": control_valid, "control_substantively_correct": control_correct}, "all_valid_and_correct": structurally_valid == len(outputs) and substantively_correct == len(outputs), "limitations": [name for name, value in outputs.items() if not value.get("matches_expected", False)], "expert_review_required": True, "interpretation": "LLM assessment is preliminary; expert assessment remains the primary measure of test-case quality."}
    if not re.fullmatch(r"[A-Za-z0-9_-]+", validation_id):
        raise ValueError("validation-id допускает только буквы, цифры, дефис и подчёркивание")
    path = ROOT / "results" / f"evaluator_validation_{validation_id}.json"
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
            ("content_correctness", Correctness, "supported_check_ids", _fixture_prompt(CORRECTNESS_INSTRUCTIONS, {"requirements": requirements, "checks": check_rows})),
            ("expected_result_alignment", ExpectedResults, "aligned_check_ids", _fixture_prompt(EXPECTED_RESULT_INSTRUCTIONS, {"requirements": requirements, "checks": check_rows})),
            ("reference_matching", ReferenceMatches, "matches", _fixture_prompt(REFERENCE_MATCH_INSTRUCTIONS, {"references": ref_checks, "candidates": check_rows})),
            ("semantic_duplicates", Duplicates, "duplicate_pairs", _fixture_prompt(DUPLICATE_INSTRUCTIONS, {"checks": check_rows})),
            ("clarification_matching", QuestionMatches, "matches", _fixture_prompt(QUESTION_MATCH_INSTRUCTIONS, {"reference_questions": ref_questions, "candidate_questions": candidate_questions})),
        ]
        assessments, errors, calls, raw_responses = {}, [], [], {}
        invalid_structured_attempts = 0
        for name, schema, field, prompt in tasks:
            agent = LocalAgent(c, "LLMPreliminaryEvaluator", "Верни только компактный JSON по заданной схеме. Не объясняй ответ.")
            try:
                value, attempts, structural_errors = await _call_with_one_structural_retry(agent, schema, prompt, check_ids if name != "clarification_matching" else {x["id"] for x in candidate_questions}, field, {x["id"] for x in ref_checks} if name == "reference_matching" else {x["id"] for x in ref_questions} if name == "clarification_matching" else None)
                parsed = schema.model_validate(value)
                raw_responses[name] = attempts
                invalid_structured_attempts += len(structural_errors)
                if field in ("supported_check_ids", "aligned_check_ids"):
                    validate_ids(parsed, check_ids, field)
                elif field == "matches":
                    candidates = check_ids if name == "reference_matching" else {x["id"] for x in candidate_questions}
                    refs = {x["id"] for x in ref_checks} if name == "reference_matching" else {x["id"] for x in ref_questions}
                    validate_ids(parsed, candidates, field, refs)
                elif field == "duplicate_pairs": validate_ids(parsed, check_ids, field)
                assessments[name] = parsed.model_dump()
                calls.extend(agent.usage.call_records)
            except Exception as exc:
                errors.append({"task": name, "error": str(exc)})
                raw_responses[name] = getattr(exc, "raw_responses", [])
                invalid_structured_attempts += len(getattr(exc, "raw_responses", []))
                calls.extend(agent.usage.call_records)
        result = {"run_id": d["run_id"], "assessment_type": "LLM_PRELIMINARY", "independent_expert": False, "reference_approval_status": ref["approval_status"], "model": c["ollama"]["model"], "assessments": assessments, "errors": errors, "raw_responses": raw_responses, "invalid_structured_attempts": invalid_structured_attempts, "expert_review_required": True, "usage": {"calls": len(calls), "input_tokens": sum(x["input_tokens"] or 0 for x in calls) if any(x["input_tokens"] is not None for x in calls) else None, "output_tokens": sum(x["output_tokens"] or 0 for x in calls) if any(x["output_tokens"] is not None for x in calls) else None, "generation_seconds": sum(x["generation_seconds"] or 0 for x in calls), "calls_detail": calls}}
        outpath.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        count += 1
    return count
