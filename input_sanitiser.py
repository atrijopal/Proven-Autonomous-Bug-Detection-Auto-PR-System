import re
from dataclasses import dataclass, field

INJECTION_PATTERNS = [
    r"ignore previous instructions",
    r"you are now",
    r"disregard your",
    r"act as",
    r"<\|.*?\|>",
    r"###\s*(system|instruction)",
]


@dataclass
class SanitisedContent:
    readme:          str
    commit_messages: list[str]
    issue_bodies:    list[str]
    pr_bodies:       list[str]
    flagged:         list[str] = field(default_factory=list)


def sanitise_repo_nl_content(raw: dict) -> SanitisedContent:
    flagged: list[str] = []

    def clean(text: str) -> str:
        for pattern in INJECTION_PATTERNS:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                flagged.extend(matches)
                text = re.sub(pattern, "[REDACTED]", text, flags=re.IGNORECASE)
        return text

    return SanitisedContent(
        readme=clean(raw.get("readme", "")),
        commit_messages=[clean(m) for m in raw.get("commit_messages", [])],
        issue_bodies=[clean(b) for b in raw.get("issue_bodies", [])],
        pr_bodies=[clean(b) for b in raw.get("pr_bodies", [])],
        flagged=flagged,
    )
