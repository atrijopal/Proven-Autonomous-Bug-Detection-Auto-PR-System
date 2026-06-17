import logging
from typing import Literal
from pydantic import BaseModel, ValidationError

logger = logging.getLogger("ps01.contracts")


class RepoMapperOutput(BaseModel):
    language:        str
    framework:       str
    modules:         list[str]
    entry_points:    list[str]
    api_endpoints:   list[str]
    db_interactions: list[str]


class BugInvestigatorOutput(BaseModel):
    causal_chain:   str
    affected_files: list[str]
    severity:       Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    risk_level:     Literal["LOW", "HIGH"]
    blast_radius:   int
    kg_path:        list[str]


class WitnessTestOutput(BaseModel):
    test_code:       str
    validity_passed: bool
    red_on_buggy:    bool
    green_on_good:   bool
    round:           int


class FixAgentOutput(BaseModel):
    candidates:    list[dict]
    strategy_used: Literal["defensive", "input_validation", "contract_enforcement"]


class SelectorOutput(BaseModel):
    selected_patch:   dict
    candidate_scores: list[float]
    selection_reason: str


class AdversaryOutput(BaseModel):
    attacks_executed:  int
    attacks_succeeded: int
    attack_results:    list[dict]
    gate_passed:       bool


class PRAuthorOutput(BaseModel):
    pr_title:          str
    pr_body:           str
    pr_url:            str | None
    issue_url:         str | None
    decision_executed: Literal["PR_OPENED", "ISSUE_FILED"]


class AgentOutputError(Exception):
    pass


def extract_json_object(text: str) -> str:
    """Extract the first balanced {...} object from text, ignoring any prose
    before or after it (instruct models routinely wrap JSON in explanations
    and/or markdown fences despite being told not to).
    """
    start = text.find("{")
    if start == -1:
        return text
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return text[start:]


def parse_agent_output(raw: str, model: type[BaseModel], agent_name: str) -> BaseModel:
    candidate = raw.strip()
    try:
        return model.model_validate_json(candidate)
    except (ValidationError, ValueError):
        pass
    try:
        return model.model_validate_json(extract_json_object(candidate))
    except (ValidationError, ValueError) as e:
        logger.error(f"[{agent_name}] output parse failed: {e}\nRaw: {raw[:500]}")
        raise AgentOutputError(
            f"{agent_name} returned unparseable output. Error: {e}"
        ) from e
