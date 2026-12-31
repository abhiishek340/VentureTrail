#!/usr/bin/env python3
# Changed by VentureTrail from the original in alirezarezvani/claude-skills. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.
"""
JQL Query Builder

Pattern-matching JQL builder from natural language descriptions. Maps common
phrases to JQL operators and constructs valid queries with syntax validation.

Usage:
    python jql_query_builder.py "high priority bugs in PROJECT assigned to me"
    python jql_query_builder.py "overdue tasks in PROJ" --format json
    python jql_query_builder.py --patterns
"""

import argparse
import json
import re
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Pattern Library
# ---------------------------------------------------------------------------

PATTERN_LIBRARY = {
    "my_open_bugs": {
        "phrases": ["my open bugs", "my bugs", "bugs assigned to me"],
        "jql": 'assignee = currentUser() AND type = Bug AND status != Done',
        "description": "All open bugs assigned to current user",
    },
    "high_priority_bugs": {
        "phrases": ["high priority bugs", "critical bugs", "urgent bugs", "p1 bugs"],
        "jql": 'type = Bug AND priority in (Highest, High) AND status != Done',
        "description": "High and highest priority open bugs",
    },
    "my_open_tasks": {
        "phrases": ["my open tasks", "my tasks", "tasks assigned to me", "my work"],
        "jql": 'assignee = currentUser() AND status != Done',
        "description": "All open issues assigned to current user",
    },
    "unassigned_issues": {
        "phrases": ["unassigned", "unassigned issues", "no assignee"],
        "jql": 'assignee is EMPTY AND status != Done',
        "description": "Issues with no assignee",
    },
    "recently_created": {
        "phrases": ["recently created", "new issues", "created this week", "recent"],
        "jql": 'created >= -7d ORDER BY created DESC',
        "description": "Issues created in the last 7 days",
    },
    "recently_updated": {
        "phrases": ["recently updated", "updated this week", "recent changes"],
        "jql": 'updated >= -7d ORDER BY updated DESC',
        "description": "Issues updated in the last 7 days",
    },
    "overdue": {
        "phrases": ["overdue", "past due", "missed deadline", "overdue tasks"],
        "jql": 'duedate < now() AND status != Done',
        "description": "Issues past their due date",
    },
    "due_this_week": {
        "phrases": ["due this week", "due soon", "upcoming deadlines"],
        "jql": 'duedate >= startOfWeek() AND duedate <= endOfWeek() AND status != Done',
        "description": "Issues due this week",
    },
    "blocked_issues": {
        "phrases": ["blocked", "blocked issues", "impediments"],
        "jql": 'status in (Blocked, Impediment)',
        "description": "Issues in blocked or impediment status",
    },
    "in_progress": {
        "phrases": ["in progress", "being worked on", "active work"],
        "jql": 'status = "In Progress"',
        "description": "Issues currently in progress",
    },
    "sprint_issues": {
        "phrases": ["current sprint", "this sprint", "active sprint", "open sprint"],
        "jql": 'sprint in openSprints()',
        "description": "Issues in the current active sprint",
    },
    "backlog": {
        "phrases": ["backlog", "backlog items", "not started"],
        "jql": 'sprint is EMPTY AND status = "To Do" ORDER BY priority DESC',
        "description": "Issues in the backlog not assigned to a sprint",
    },
    "stories_without_estimates": {
        "phrases": ["no estimates", "unestimated", "missing estimates", "no story points"],
        "jql": 'type = Story AND ("Story Points" is EMPTY OR "Story Points" = 0) AND status != Done',
        "description": "Stories missing story point estimates",
    },
    "epics_in_progress": {
        "phrases": ["active epics", "epics in progress", "open epics"],
        "jql": 'type = Epic AND status != Done ORDER BY priority DESC',
        "description": "Epics that are not yet completed",
    },
    "done_this_week": {
        "phrases": ["done this week", "completed this week", "resolved this week"],
        "jql": 'status changed to Done DURING (startOfWeek(), now())',
        "description": "Issues completed during the current week",
    },
    "created_vs_resolved": {
        "phrases": ["created vs resolved", "issue flow", "throughput"],
        "jql": 'created >= -30d ORDER BY created DESC',
        "description": "Issues created in the last 30 days for flow analysis",
    },
    "my_reported_issues": {
        "phrases": ["my reported", "reported by me", "i created", "i reported"],
        "jql": 'reporter = currentUser() ORDER BY created DESC',
        "description": "Issues reported by current user",
    },
    "stale_issues": {
        "phrases": ["stale", "stale issues", "not updated", "abandoned"],
        "jql": 'updated <= -30d AND status != Done ORDER BY updated ASC',
        "description": "Issues not updated in 30+ days",
    },
    "subtasks_without_parent": {
        "phrases": ["orphan subtasks", "subtasks no parent", "loose subtasks"],
        "jql": 'type = Sub-task AND parent is EMPTY',
        "description": "Subtasks missing parent issues",
    },
    "high_priority_unassigned": {
        "phrases": ["high priority unassigned", "urgent unassigned", "critical no owner"],
        "jql": 'priority in (Highest, High) AND assignee is EMPTY AND status != Done',
        "description": "High priority issues with no assignee",
    },
    "bugs_by_component": {
        "phrases": ["bugs by component", "component bugs"],
        "jql": 'type = Bug AND status != Done ORDER BY component ASC',
        "description": "Open bugs organized by component",
    },
    "resolved_recently": {
        "phrases": ["resolved recently", "recently resolved", "fixed this month"],
        "jql": 'resolved >= -30d ORDER BY resolved DESC',
        "description": "Issues resolved in the last 30 days",
    },
}

# Keyword-to-JQL fragment mapping for dynamic query building
KEYWORD_FRAGMENTS = {
    # Issue types
    "bug": ("type", "= Bug"),
    "bugs": ("type", "= Bug"),
    "story": ("type", "= Story"),
    "stories": ("type", "= Story"),
    "task": ("type", "= Task"),
    "tasks": ("type", "= Task"),
    "epic": ("type", "= Epic"),
    "epics": ("type", "= Epic"),
    "subtask": ("type", "= Sub-task"),
    "sub-task": ("type", "= Sub-task"),
    # Statuses
    "open": ("status", "!= Done"),
    "closed": ("status", "= Done"),
    "done": ("status", "= Done"),
    "resolved": ("status", "= Done"),
    "todo": ("status", '= "To Do"'),
    # Priorities
    "critical": ("priority", "= Highest"),
    "urgent": ("priority", "in (Highest, High)"),
    "highest": ("priority", "= Highest"),
    "high": ("priority", "in (Highest, High)"),
    "medium": ("priority", "= Medium"),
    "low": ("priority", "in (Low, Lowest)"),
    "lowest": ("priority", "= Lowest"),
    # Assignee
    "my": ("assignee", "= currentUser()"),
    "mine": ("assignee", "= currentUser()"),
    "unassigned": ("assignee", "is EMPTY"),
    # Time
    "overdue": ("duedate", "< now()"),
}

OPEN = "status != Done"
FILLER_WORDS = set("""a an the all any each every some list find show give get me please which that who are is was were be been have has had with in of
    for to on from and issue issues ticket tickets item items priority status type project latest our there""".split())

PROJECT_PATTERN = re.compile(r'\b([A-Z]{2,10})\b')
ASSIGNEE_PATTERN = re.compile(r'\bassigned\s+to\s+(?:"([^"]+)"|([\w@+](?:[\w.@+-]*\w)?))', re.IGNORECASE)
LABEL_PATTERN = re.compile(r'label[s]?\s*[=:]\s*["\']?(\w+)["\']?', re.IGNORECASE)
COMPONENT_PATTERN = re.compile(r'component[s]?\s*[=:]\s*["\']?(\w+)["\']?', re.IGNORECASE)
DATE_RANGE_PATTERN = re.compile(r'(?:\b(created|updated|resolved|closed|done|completed|fixed)\s+)?(?:\b(?:in|within|over|during)\s+)?(?:\bthe\s+)?\blast\s+(\d+)\s+(day|week|month)s?\b', re.IGNORECASE)
SPRINT_NAME_PATTERN = re.compile(r'\bsprint\s+(?:["\']([^"\']+)["\']|(\d+)\b)', re.IGNORECASE)

# Words to exclude from project matching
EXCLUDED_WORDS = {
    "AND", "OR", "NOT", "IN", "IS", "TO", "BY", "ON", "DO", "BE",
    "THE", "ALL", "MY", "NO", "OF", "AT", "AS", "IF", "IT",
    "BUG", "BUGS", "TASK", "TASKS", "STORY", "EPIC", "DONE",
    "HIGH", "LOW", "MEDIUM", "JQL",
}


# ---------------------------------------------------------------------------
# Query Builder
# ---------------------------------------------------------------------------


def _field(clause: str) -> str:
    """The field a clause is about."""
    return re.match(r'\(?("[^"]+"|\w+)', clause).group(1).lower()


def build_jql_from_description(description: str) -> Dict[str, Any]:
    """Build a JQL query from a description, and name the words that did not make it into the query.

    Each part that is understood is taken out of the text. What is left over is reported.
    """
    rest = description
    clauses: List[str] = []
    patterns: List[str] = []
    lost: List[str] = []
    order = ""

    def take(pattern: str, flags: int = re.IGNORECASE) -> Optional[Any]:
        nonlocal rest
        found = re.search(pattern, rest, flags)
        if found:
            rest = rest[:found.start()] + " | " + rest[found.end():]
        return found

    def add(new: List[str]) -> bool:
        """Add clauses unless the query already says something else about the same field."""
        for clause in new:
            others = [c for c in clauses if _field(c) == _field(clause) and c != clause and c not in new]
            if others and clause != OPEN and others != [OPEN]:
                return False
        for clause in new:
            if clause in clauses or clause == OPEN and any(_field(c) == "status" for c in clauses):
                continue
            if _field(clause) == "status" and OPEN in clauses:
                clauses.remove(OPEN)
            clauses.append(clause)
        return True

    def put(found: Any, new: List[str]) -> None:
        if not add(new):
            lost.append(found.group(0).strip())

    project = _extract_project(description)
    if project:
        take(r'(?:\bin\s+)?(?:\bproject\s+)?\b' + project + r'\b', 0)
        add([f"project = {project}"])

    take(r'\b(?:show|give|find|get|tell|list)\s+me\b')
    for pattern, field in ((LABEL_PATTERN, "labels"), (COMPONENT_PATTERN, "component")):
        found = take(pattern.pattern)
        if found:
            put(found, [f'{field} = "{found.group(1)}"'])

    found = take(DATE_RANGE_PATTERN.pattern)
    if found:
        verb, amount, unit = (found.group(1) or "created").lower(), int(found.group(2)), found.group(3).lower()
        field = verb if verb in ("created", "updated") else "resolved"
        # In JQL "m" means minutes, so months are given in days.
        put(found, [f"{field} >= -{amount * 30}d" if unit == "month" else f"{field} >= -{amount}{unit[0]}"])

    found = take(SPRINT_NAME_PATTERN.pattern)
    if found:
        put(found, [f'sprint = "{found.group(1)}"' if found.group(1) else f"sprint = {found.group(2)}"])

    if take(r'\bnot\s+(?:done|closed|resolved|finished)\b'):
        add([OPEN])
    for field, day in (("created", "created"), ("updated", "updated"), ("resolved", "(?:resolved|closed|done)"), ("duedate", "(?:due\\s+)?")):
        found = take(rf'\b{day}\s*today\b')
        if found:
            put(found, [f"{field} >= startOfDay()", f"{field} <= endOfDay()"])
            break

    # Known phrases, the longest first, so that "my open bugs" wins over "my".
    phrases = [(phrase, name) for name, data in PATTERN_LIBRARY.items() for phrase in data["phrases"]]
    for phrase, name in sorted(phrases, key=lambda p: -len(p[0])):
        if not re.search(rf'(?<![\w-]){re.escape(phrase)}(?![\w-])', rest, re.IGNORECASE):
            continue
        jql, _, sorting = PATTERN_LIBRARY[name]["jql"].partition(" ORDER BY ")
        if add(jql.split(" AND ")):
            take(rf'(?<![\w-]){re.escape(phrase)}(?![\w-])')
            patterns.append(name)
            order = order or sorting

    found = take(ASSIGNEE_PATTERN.pattern)
    if found:
        who = found.group(1) or found.group(2)
        put(found, ["assignee = currentUser()" if who.lower() in ("me", "myself") else f'assignee = "{who}"'])

    kinds = "|".join(sorted((k for k, v in KEYWORD_FRAGMENTS.items() if v[0] == "type"), key=len, reverse=True))
    found = take(rf'\b(?:{kinds})\b(?:\s*(?:,|/|\band\b|\bor\b)\s*(?:{kinds})\b)*')
    if found:
        named = [KEYWORD_FRAGMENTS[k.lower()][1][2:] for k in re.findall(rf'\b(?:{kinds})\b', found.group(0), re.IGNORECASE)]
        named = list(dict.fromkeys(named))
        put(found, [f"type = {named[0]}" if len(named) == 1 else f"type in ({', '.join(named)})"])

    for keyword, (field, fragment) in KEYWORD_FRAGMENTS.items():
        if field != "type" and re.search(rf'(?<![\w-]){keyword}(?![\w-])', rest, re.IGNORECASE) and add([f"{field} {fragment}"]):
            take(rf'(?<![\w-]){keyword}(?![\w-])')

    left = lost + [w for w in re.findall(r"[^\s|,.;:!?()]+", rest) if w.lower().strip("\"'") not in FILLER_WORDS]
    if not clauses:
        return {
            "jql": "",
            "description": "Could not build query from description",
            "match_type": "no_match",
            "not_understood": left,
            "error": "No recognizable patterns found in description. See --patterns for what is understood",
        }

    exact = len(patterns) == 1 and not left and set(clauses) - {f"project = {project}"} == set(PATTERN_LIBRARY[patterns[0]]["jql"].partition(" ORDER BY ")[0].split(" AND "))
    # Without a known phrase, finished issues are left out unless the text asks for them.
    if not patterns and not any(_field(c) in ("status", "resolved") for c in clauses):
        clauses.append(OPEN)

    words = description.lower()
    if not order and not exact:
        order = "created DESC" if "latest" in words else "priority DESC" if "priority" in words or "urgent" in words else ""
    result = {
        "jql": " AND ".join(clauses) + (f" ORDER BY {order}" if order else ""),
        "description": PATTERN_LIBRARY[patterns[0]]["description"] if exact else f"Dynamic query from: {description}",
        "match_type": "exact_pattern" if exact else "dynamic",
        "clauses_used": len(clauses),
        "not_understood": left,
    }
    if exact:
        result["pattern_name"] = patterns[0]
    return result


def _extract_project(description: str) -> Optional[str]:
    """Extract project key from description."""
    # Look for IN/in PROJECT pattern
    in_project = re.search(r'\bin\s+([A-Z]{2,10})\b', description)
    if in_project and in_project.group(1) not in EXCLUDED_WORDS:
        return in_project.group(1)

    # Look for standalone project keys
    for match in PROJECT_PATTERN.finditer(description):
        word = match.group(1)
        if word not in EXCLUDED_WORDS:
            return word

    return None


def validate_jql_syntax(jql: str) -> Dict[str, Any]:
    """Basic JQL syntax validation."""
    issues = []

    if not jql.strip():
        return {"valid": False, "issues": ["Empty query"]}

    # Check balanced quotes
    bare = re.sub(r'"[^"]*"', '""', jql)
    single_quotes = bare.count("'")
    double_quotes = jql.count('"')
    if single_quotes % 2 != 0:
        issues.append("Unbalanced single quotes")
    if double_quotes % 2 != 0:
        issues.append("Unbalanced double quotes")

    # Check balanced parentheses
    open_parens = bare.count("(")
    close_parens = bare.count(")")
    if open_parens != close_parens:
        issues.append(f"Unbalanced parentheses: {open_parens} open, {close_parens} close")

    # Check AND/OR placement
    if re.match(r'\s*(?:AND|OR)\b', bare, re.IGNORECASE):
        issues.append("Query cannot start with AND/OR")
    if re.search(r'\b(?:AND|OR)\s*$', bare, re.IGNORECASE):
        issues.append("Query cannot end with AND/OR")

    # Check ORDER BY syntax
    order_match = re.search(r'ORDER\s+BY\s+(\w+)(?:\s+(ASC|DESC))?', bare, re.IGNORECASE)
    if re.search(r'\bORDER\b', bare, re.IGNORECASE) and not order_match:
        issues.append("Invalid ORDER BY syntax")

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "query_length": len(jql),
    }


# ---------------------------------------------------------------------------
# Output Formatting
# ---------------------------------------------------------------------------

def format_text_output(result: Dict[str, Any]) -> str:
    """Format results as readable text report."""
    lines = []
    lines.append("=" * 60)
    lines.append("JQL QUERY BUILDER RESULTS")
    lines.append("=" * 60)
    lines.append("")

    if "error" in result:
        lines.append(f"ERROR: {result['error']}")
        return "\n".join(lines)

    lines.append(f"Match Type: {result.get('match_type', 'unknown')}")
    lines.append(f"Description: {result.get('description', '')}")
    lines.append("")
    lines.append("GENERATED JQL")
    lines.append("-" * 30)
    lines.append(result.get("jql", ""))
    lines.append("")
    if result.get("not_understood"):
        lines.append(f"NOT IN THE QUERY: {', '.join(result['not_understood'])}")
        lines.append("")

    validation = result.get("validation", {})
    if validation:
        lines.append("VALIDATION")
        lines.append("-" * 30)
        lines.append(f"Valid: {'Yes (quotes, brackets, AND and OR only. Jira was not asked)' if validation.get('valid') else 'No'}")
        if validation.get("issues"):
            for issue in validation["issues"]:
                lines.append(f"  - {issue}")

    if result.get("pattern_name"):
        lines.append("")
        lines.append(f"Matched Pattern: {result['pattern_name']}")

    return "\n".join(lines)


def format_patterns_output(output_format: str) -> str:
    """Format available patterns list."""
    if output_format == "json":
        patterns = {}
        for name, data in PATTERN_LIBRARY.items():
            patterns[name] = {
                "description": data["description"],
                "phrases": data["phrases"],
                "jql": data["jql"],
            }
        return json.dumps(patterns, indent=2)

    lines = []
    lines.append("=" * 60)
    lines.append("AVAILABLE JQL PATTERNS")
    lines.append("=" * 60)
    lines.append("")

    for name, data in PATTERN_LIBRARY.items():
        lines.append(f"  {name}")
        lines.append(f"    Description: {data['description']}")
        lines.append(f"    Phrases: {', '.join(data['phrases'])}")
        lines.append(f"    JQL: {data['jql']}")
        lines.append("")

    lines.append(f"Total patterns: {len(PATTERN_LIBRARY)}")
    return "\n".join(lines)


def format_json_output(result: Dict[str, Any]) -> Dict[str, Any]:
    """Format results as JSON."""
    return result


# ---------------------------------------------------------------------------
# CLI Interface
# ---------------------------------------------------------------------------

def main() -> int:
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Build JQL queries from natural language descriptions"
    )
    parser.add_argument(
        "description",
        nargs="?",
        help="Natural language description of the query",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument(
        "--patterns",
        action="store_true",
        help="List all available query patterns",
    )

    args = parser.parse_args()

    try:
        if args.patterns:
            print(format_patterns_output(args.format))
            return 0

        if not args.description:
            parser.error("description is required unless --patterns is used")

        # Build query
        result = build_jql_from_description(args.description)

        # Validate
        if result.get("jql"):
            result["validation"] = validate_jql_syntax(result["jql"])

        # Output results
        if args.format == "json":
            output = format_json_output(result)
            print(json.dumps(output, indent=2))
        else:
            output = format_text_output(result)
            print(output)

        return 1 if "error" in result else 0

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
