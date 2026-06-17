import pytest
from llm_contracts import (
    parse_agent_output, AgentOutputError,
    RepoMapperOutput, BugInvestigatorOutput, WitnessTestOutput,
    FixAgentOutput, AdversaryOutput, PRAuthorOutput,
)

VALID_REPO_MAPPER = (
    '{"language":"python","framework":"fastapi","modules":["auth","api"],'
    '"entry_points":["main.py"],"api_endpoints":["/health"],"db_interactions":["users"]}'
)


def test_parse_valid_json():
    result = parse_agent_output(VALID_REPO_MAPPER, RepoMapperOutput, "repo_mapper")
    assert result.language == "python"
    assert result.framework == "fastapi"


def test_parse_strips_markdown_fences():
    raw = f"```json\n{VALID_REPO_MAPPER}\n```"
    result = parse_agent_output(raw, RepoMapperOutput, "repo_mapper")
    assert result.language == "python"


def test_parse_raises_on_invalid_json():
    with pytest.raises(AgentOutputError) as exc:
        parse_agent_output("not json", RepoMapperOutput, "repo_mapper")
    assert "repo_mapper" in str(exc.value)


def test_parse_raises_on_missing_required_field():
    raw = '{"framework":"fastapi","modules":[],"entry_points":[],"api_endpoints":[],"db_interactions":[]}'
    with pytest.raises(AgentOutputError):
        parse_agent_output(raw, RepoMapperOutput, "repo_mapper")


def test_parse_raises_on_wrong_type():
    raw = (
        '{"language":"python","framework":"fastapi","modules":"not-a-list",'
        '"entry_points":[],"api_endpoints":[],"db_interactions":[]}'
    )
    with pytest.raises(AgentOutputError):
        parse_agent_output(raw, RepoMapperOutput, "repo_mapper")


def test_parse_never_returns_none():
    with pytest.raises(AgentOutputError):
        parse_agent_output("bad", RepoMapperOutput, "repo_mapper")


def test_parse_bug_investigator_severity_literal():
    raw = (
        '{"causal_chain":"x","affected_files":[],"severity":"INVALID",'
        '"risk_level":"LOW","blast_radius":1,"kg_path":[]}'
    )
    with pytest.raises(AgentOutputError):
        parse_agent_output(raw, BugInvestigatorOutput, "bug_investigator")
