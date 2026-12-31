#!/usr/bin/env python3
# Changed by VentureTrail from the original in alirezarezvani/claude-skills. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.
"""
Code Quality Checker

Analyzes source code for quality issues, code smells, complexity metrics,
and SOLID principle violations.

Usage:
    python code_quality_checker.py /path/to/file.py
    python code_quality_checker.py /path/to/directory --recursive
    python code_quality_checker.py . --language typescript --json
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional


# Language-specific file extensions.
# `c` is declared before `cpp` so plain `.h` resolves to C, matching the
# dispatch table in SKILL.md. C++ headers use `.hpp` / `.hh` / `.hxx`.
LANGUAGE_EXTENSIONS = {
    "python": [".py"],
    "typescript": [".ts", ".tsx"],
    "javascript": [".js", ".jsx", ".mjs"],
    "go": [".go"],
    "swift": [".swift"],
    "kotlin": [".kt", ".kts"],
    "csharp": [".cs", ".csx", ".razor", ".cshtml"],
    "java": [".java"],
    "c": [".c", ".h"],
    "cpp": [".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"],
    "rust": [".rs"],
    "ruby": [".rb", ".rake", ".gemspec", ".ru"],
    "php": [".php", ".phtml"],
    "dart": [".dart"],
}

# Code smell thresholds
THRESHOLDS = {
    "long_function_lines": 50,
    "too_many_parameters": 5,
    "high_complexity": 10,
    "god_class_methods": 20,
    "max_imports": 15
}


def get_file_extension(filepath: Path) -> str:
    """Get file extension."""
    return filepath.suffix.lower()


def detect_language(filepath: Path) -> Optional[str]:
    """Detect programming language from file extension."""
    ext = get_file_extension(filepath)
    for lang, extensions in LANGUAGE_EXTENSIONS.items():
        if ext in extensions:
            return lang
    return None


def read_file_content(filepath: Path) -> str:
    """Read file content safely."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception:
        return ""


HASH_COMMENTS = ("python", "ruby", "php")
TRIPLE_QUOTES = ("python", "java", "kotlin", "swift", "csharp", "dart")
CHAR_QUOTES = ("go", "swift", "kotlin", "csharp", "java", "c", "cpp", "rust")


def blank(content: str, language: str, strings: bool = True) -> str:
    """The same text with comments (and the inside of strings) replaced by spaces, so that every position and line stays."""
    comment = []
    if language in HASH_COMMENTS:
        comment.append(r"#(?!\[)[^\n]*" if language == "php" else r"#[^\n]*")
    if language not in ("python", "ruby"):
        comment += [r"//[^\n]*", r"/\*.*?\*/"]
    text = [r'"""(?:\\.|[^\\])*?"""'] if language in TRIPLE_QUOTES else []
    if language in ("python", "dart"):
        text.append(r"'''(?:\\.|[^\\])*?'''")
    if language == "csharp":
        text.append(r'@"(?:[^"]|"")*"')
    text.append(r'"(?:\\.|[^"\\\n])*"')
    text.append(r"'(?:\\[^\n][^'\n]{0,8}|[^'\\\n])'" if language in CHAR_QUOTES else r"'(?:\\.|[^'\\\n])*'")
    if language in ("typescript", "javascript"):
        text.append(r"`(?:\\.|[^`\\])*`")
    if language == "go":
        text.append(r"`[^`]*`")

    def replace(match):
        found = match.group(0)
        if match.group("comment") is None:
            if not strings:
                return found
            if not found.startswith(('"""', "'''")):
                return found[0] + re.sub(r"[^\n]", " ", found[1:-1]) + found[-1]
        return re.sub(r"[^\n]", " ", found)

    return re.sub(f"(?P<comment>{'|'.join(comment)})|{'|'.join(text)}", replace, content, flags=re.DOTALL)


def calculate_cyclomatic_complexity(code: str, language: str) -> int:
    """
    Estimate cyclomatic complexity: 1 plus the decision points. Takes text without comments and strings.
    """
    pattern = r"\b(?:if|elif|elsif|elseif|unless|for|foreach|while|until|case|catch|except|rescue)\b|\|\||&&"
    if language in ("python", "ruby", "php"):
        pattern += r"|\b(?:and|or)\b"
    if language == "swift":
        pattern += r"|\bguard\b"
    return 1 + len(re.findall(pattern, code))


def count_lines(content: str, language: str) -> Dict[str, int]:
    """Count different types of lines in code. A line with only comment or documentation text is a comment."""
    lines = content.splitlines()
    bare = blank(content, language).splitlines()
    blank_lines = sum(1 for line in lines if not line.strip())
    comment = sum(1 for line, rest in zip(lines, bare) if line.strip() and not rest.strip())

    return {
        "total": len(lines),
        "code": len(lines) - blank_lines - comment,
        "blank": blank_lines,
        "comment": comment
    }


def closing(code: str, start: int) -> int:
    """Position of the bracket that closes the one at start, or -1."""
    pairs = {"(": ")", "{": "}"}
    opened, closed, depth = code[start], pairs[code[start]], 0
    for match in re.compile(re.escape(opened) + "|" + re.escape(closed)).finditer(code, start):
        depth += 1 if match.group(0) == opened else -1
        if depth == 0:
            return match.start()
    return -1


def indented_end(code: str, start: int, language: str, head_end: int = 0) -> int:
    """End of a block that is marked by its indentation (Python, Ruby)."""
    line_start = code.rfind("\n", 0, start) + 1
    first = code[line_start:].split("\n", 1)[0]
    indent = len(first) - len(first.lstrip())
    # The parameters may take several lines
    end = code.find("\n", max(start, head_end))
    end = len(code) if end < 0 else end
    position = end + 1
    for line in code[position:].split("\n"):
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            return position + len(line) if language == "ruby" and line.strip().startswith("end") else end
        if line.strip():
            end = position + len(line)
        position += len(line) + 1
    return end


def split_parameters(text: str) -> List[str]:
    """Split at commas that are not inside brackets."""
    text = text.replace("=>", "  ").replace("->", "  ")
    parts, depth = [""], 0
    for char in text:
        depth += (char in "([{<") - (char in ")]}>")
        if char == "," and depth <= 0:
            parts.append("")
        else:
            parts[-1] += char
    parts = [p.strip() for p in parts]
    return [p for p in parts if p and p != "void" and not re.fullmatch(r"(?:&\s*(?:'\w+\s+)?)?(?:mut\s+)?self|self|cls", p)]


NOT_FUNCTIONS = {"if", "else", "for", "foreach", "while", "switch", "catch", "return", "sizeof", "with", "using", "lock", "fixed", "when", "function", "new", "throw", "do", "try", "await", "synchronized", "case"}

FUNCTION_HEADS = {
    "python": r"^[ \t]*(?:async\s+)?def\s+(\w+)\s*(?=\()",
    "typescript": (
        r"\bfunction\s*\*?\s*(\w+)\s*(?:<[^()]*?>)?\s*(?=\()"
        r"|\b(?:const|let|var)\s+(\w+)\s*(?::[^=;\n]*)?=\s*(?:async\s*)?(?:<[^()\n]*?>\s*)?(?=\()"
        r"|^[ \t]*(?:(?:public|private|protected|static|async|override|get|set)\s+)*([#\w]+)\s*(?:<[^()\n]*?>)?(?=\()"
    ),
    "go": r"^func\s+(?:\([^)]*\)\s*)?(\w+)\s*(?:\[[^\]]*\])?\s*(?=\()",
    "swift": r"\bfunc\s+(\w+)\s*(?:<[^()]*?>)?\s*(?=\()",
    "kotlin": r"\bfun\s+(?:<[^()]*?>\s*)?(?:[\w<>?]+\.)?(\w+)\s*(?=\()",
    "csharp": (
        r"(?:^|[;{}])[^=;(){}\n]*\b(?:public|private|protected|internal|static|async|virtual|"
        r"override|sealed|abstract|partial|extern)\b[^=;(){}\n]*?\b(\w+)\s*(?:<[^()\n]*?>)?\s*(?=\()"
    ),
    "java": (
        r"(?:^|[;{}])[^=;(){}\n]*\b(?:public|private|protected|static|final|abstract|"
        r"synchronized|native|default|strictfp)\b[^=;(){}\n]*?\b(\w+)\s*(?=\()"
    ),
    "c": r"^[ \t]*(?:[^=;(){}#\n\"]*[\s*])?(\w+)\s*(?=\()",
    "cpp": r"^[ \t]*(?:[^=;(){}#\n\"]*[\s*&>])?((?:\w+::)*~?\w+)\s*(?=\()",
    "rust": r"\bfn\s+(\w+)\s*(?:<[^(){}]*?>)?\s*(?=\()",
    "ruby": r"^[ \t]*def\s+(?:self\.)?(\w+[?!=]?)[ \t]*",
    "php": r"\bfunction\s+&?(\w+)\s*(?=\()",
    "dart": r"^[ \t]*(?:[^=;(){}\n\"]*[\s>?])?(\w+)\s*(?=\()",
}
FUNCTION_HEADS["javascript"] = FUNCTION_HEADS["typescript"]


def function_end(code: str, close: int, language: str, arrow: bool) -> int:
    """End of the function whose parameters close at `close`, or -1 when it has no body here."""
    if arrow or language in ("kotlin", "csharp", "dart"):
        short = re.compile(r"[^;{}=]*=>\s*" if language != "kotlin" else r"[^;{}=\n]*=\s*").match(code, close + 1)
        if short:
            line_end = code.find("\n", short.end())
            line_end = len(code) if line_end < 0 else line_end
            brace = code.find("{", short.end(), line_end)
            return max(closing(code, brace), short.end()) if brace >= 0 else line_end
        if arrow:
            return -1
    body = re.compile(r"\s*(?::[^;{}()=]*)?\{" if language in ("typescript", "javascript") else r"[^;{}]*\{").match(code, close + 1)
    if not body or language in ("kotlin", "swift") and re.search(r"\b(?:fun|func|val|var|class)\b", body.group(0)):
        return -1
    if language in ("c", "cpp") and "(" in body.group(0) and not (language == "cpp" and re.match(r"\s*(?:noexcept\s*)?:|\s*noexcept", body.group(0))):
        return -1
    end = closing(code, body.end() - 1)
    return end if end >= 0 else len(code) - 1


def find_functions(content: str, language: str) -> List[Dict]:
    """Find function definitions and their metrics."""
    functions = []
    code = blank(content, language)
    if language == "go":
        # These empty types are not function bodies
        code = re.sub(r"\b(?:interface|struct)\{\}", lambda m: " " * len(m.group(0)), code)

    for match in re.finditer(FUNCTION_HEADS[language], code, re.MULTILINE):
        group = match.lastindex
        name, start, close, params_str, end = match.group(group), match.start(group), 0, "", -1
        first_word = re.match(r"\W*(\w*)", match.group(0)).group(1)
        if name in NOT_FUNCTIONS or first_word in NOT_FUNCTIONS - {"function", "new"}:
            continue
        if code[match.end():match.end() + 1] == "(":
            close = closing(code, match.end())
            if close < 0:
                continue
            params_str = code[match.end() + 1:close]
            if language not in ("python", "ruby"):
                end = function_end(code, close, language, language in ("typescript", "javascript") and group == 2)
                if end < 0:
                    continue
        elif language == "ruby":
            params_str = re.split(r"[;\n]", code[match.end():], maxsplit=1)[0]
        if end < 0:
            end = indented_end(code, start, language, close)

        functions.append({
            "name": name,
            "parameters": len(split_parameters(params_str)),
            "lines": code.count("\n", start, end) + 1,
            "complexity": calculate_cyclomatic_complexity(code[start:end + 1], language),
            "line": code.count("\n", 0, start) + 1
        })

    return functions


CLASS_HEADS = {
    "python": r"^[ \t]*class\s+(\w+)",
    "typescript": r"\bclass\s+(\w+)[^;{}()]*\{",
    "go": r"\btype\s+(\w+)\s+struct\b",
    "swift": r"\b(?:class|struct|actor)\s+(?!func\b|var\b|let\b)(\w+)[^;{}()]*\{",
    "kotlin": r"(?<!:)\bclass\s+(\w+)",
    "csharp": r"\b(?:class|struct|record|interface)\s+(?!struct\b|class\b)(\w+)",
    "java": r"(?<!\.)\b(?:class|interface|enum|record)\s+(\w+)[^;{}]*\{",
    # C has no classes; `struct` definitions are the closest.
    "c": r"\bstruct\s+(\w+)\s*\{",
    "cpp": r"(?<!enum )\b(?:class|struct)\s+(\w+)\s*(?:final\s*)?(?::[^;{}()]*)?\{",
    "rust": r"\b(?:struct|enum|trait|union)\s+(\w+)",
    "ruby": r"^[ \t]*(?:class|module)\s+(\w+)",
    "php": r"(?<!:)\b(?:class|interface|trait|enum)\s+(\w+)[^;{}()]*\{",
    "dart": r"\b(?:class|mixin|enum|extension)\s+(?!class\b)(\w+)[^;{}()]*\{",
}
CLASS_HEADS["javascript"] = CLASS_HEADS["typescript"]


def find_classes(content: str, language: str, functions: List[Dict]) -> List[Dict]:
    """Find class definitions and count the functions written inside them."""
    classes = []
    code = blank(content, language)

    for match in re.finditer(CLASS_HEADS[language], code, re.MULTILINE):
        name, start = match.group(1), match.start(1)
        spans = []
        if language in ("python", "ruby"):
            spans.append((start, indented_end(code, start, language)))
        else:
            body = re.compile(r"[^;{}]*\{").match(code, start)
            if body and (language != "kotlin" or not re.search(r"\b(?:fun|class|val|var)\b", re.sub(r"\([^)]*\)", "", body.group(0)))):
                spans.append((start, max(closing(code, body.end() - 1), body.end())))
        size = max([code.count("\n", a, b) + 1 for a, b in spans] or [1])
        methods = 0
        if language == "go":
            # Methods stand outside the struct and name it as receiver
            methods = len(re.findall(rf"^func\s+\(\s*(?:\w+\s+)?\*?{re.escape(name)}\b", code, re.MULTILINE))
        elif language != "c":
            if language == "rust":
                for block in re.finditer(rf"^[ \t]*impl\b[^;{{}}]*\b{re.escape(name)}\b[^;{{}}]*\{{", code, re.MULTILINE):
                    spans.append((block.start(), closing(code, block.end() - 1)))
            rows = {n for a, b in spans for n in range(code.count("\n", 0, a) + 1, code.count("\n", 0, b) + 2)}
            methods = sum(1 for f in functions if f["line"] in rows or f["name"].startswith(name + "::"))

        classes.append({
            "name": name,
            "methods": methods,
            "lines": size
        })

    return classes


def check_code_smells(content: str, functions: List[Dict], classes: List[Dict], language: str) -> List[Dict]:
    """Check for code smells in the content."""
    smells = []

    # Long functions
    for func in functions:
        if func["lines"] > THRESHOLDS["long_function_lines"]:
            smells.append({
                "type": "long_function",
                "severity": "medium",
                "message": f"Function '{func['name']}' has {func['lines']} lines (max: {THRESHOLDS['long_function_lines']})",
                "location": func["name"]
            })

    # Too many parameters
    for func in functions:
        if func["parameters"] > THRESHOLDS["too_many_parameters"]:
            smells.append({
                "type": "too_many_parameters",
                "severity": "low",
                "message": f"Function '{func['name']}' has {func['parameters']} parameters (max: {THRESHOLDS['too_many_parameters']})",
                "location": func["name"]
            })

    # High complexity
    for func in functions:
        if func["complexity"] > THRESHOLDS["high_complexity"]:
            severity = "high" if func["complexity"] > 20 else "medium"
            smells.append({
                "type": "high_complexity",
                "severity": severity,
                "message": f"Function '{func['name']}' has complexity {func['complexity']} (max: {THRESHOLDS['high_complexity']})",
                "location": func["name"]
            })

    # God classes
    for cls in classes:
        if cls["methods"] > THRESHOLDS["god_class_methods"]:
            smells.append({
                "type": "god_class",
                "severity": "high",
                "message": f"Class '{cls['name']}' has {cls['methods']} methods (max: {THRESHOLDS['god_class_methods']})",
                "location": cls["name"]
            })

    # Magic numbers
    magic_pattern = r"\b(?<![.\"\'])\d{3,}\b(?!\.\d)"
    named = r"^\s*(?:#|import\b|from\b|(?:export\s+|pub\s+)?const\b|.*\b(?:static\s+)?(?:final|readonly|constexpr|const val)\b|(?:self\.)?[A-Z][A-Z0-9_]*\s*(?::[^=]*)?=)"
    for i, line in enumerate(blank(content, language).split("\n"), 1):
        if re.match(named, line):
            continue
        matches = re.findall(magic_pattern, line)
        for match in matches[:1]:  # One per line
            smells.append({
                "type": "magic_number",
                "severity": "low",
                "message": f"Magic number {match} should be a named constant",
                "location": f"line {i}"
            })

    # Commented code patterns
    mark = "#" if language in ("python", "ruby") else "//"
    commented_code_pattern = rf"^\s*{mark}+\s*(?:if|for|while|def|function|class|const|let|var)\s.*(?:[:{{;)]\s*$|=)"
    for i, line in enumerate(content.split("\n"), 1):
        if re.match(commented_code_pattern, line):
            smells.append({
                "type": "commented_code",
                "severity": "low",
                "message": "Commented-out code should be removed",
                "location": f"line {i}"
            })

    return smells


def _strip_csharp_comments(content: str) -> str:
    """Blank out comments so regex detectors don't match keywords inside
    prose. Positions stay the same, and // inside a string is left alone."""
    return blank(content, "c", strings=False)


def check_csharp_specific_smells(content: str) -> List[Dict]:
    """C# / .NET-specific code smells documented in SKILL.md."""
    smells: List[Dict] = []
    content = _strip_csharp_comments(content)

    # async void (event handler exception only — caller must justify)
    for match in re.finditer(r"\basync\s+void\s+(\w+)\s*\(", content):
        smells.append({
            "type": "csharp_async_void",
            "severity": "high",
            "message": (
                f"'async void {match.group(1)}' — only safe for event handlers; "
                "prefer 'async Task'"
            ),
            "location": match.group(1),
        })

    # Blocking on async: .Result, .Wait(), .GetAwaiter().GetResult()
    for match in re.finditer(
        r"\.(?:Result\b|Wait\(\)|GetAwaiter\(\)\.GetResult\(\))", content
    ):
        smells.append({
            "type": "csharp_blocking_async",
            "severity": "high",
            "message": (
                "Blocking call on async operation ('.Result' / '.Wait()' / "
                "'.GetAwaiter().GetResult()') — can deadlock in ASP.NET contexts"
            ),
            "location": f"offset {match.start()}",
        })

    # Bare catch / catch (Exception) that swallows
    swallow_pattern = re.compile(
        r"catch\s*(?:\(\s*(?:System\.)?Exception(?:\s+\w+)?\s*\))?\s*\{\s*\}"
    )
    for match in swallow_pattern.finditer(content):
        smells.append({
            "type": "csharp_swallowed_exception",
            "severity": "high",
            "message": "Empty catch block swallows exceptions silently",
            "location": f"offset {match.start()}",
        })

    # IDisposable instantiated but not in `using` — heuristic: `new SomethingClient(`
    # / `new SomethingStream(` / `new SqlConnection(` outside a `using` line.
    disposable_hint = re.compile(
        r"^(?!\s*using\b)\s*(?:var|[\w<>]+)\s+\w+\s*=\s*new\s+"
        r"(\w*(?:Stream|Connection|Reader|Writer|Client|Context|Command))\s*\(",
        re.MULTILINE,
    )
    for match in disposable_hint.finditer(content):
        smells.append({
            "type": "csharp_undisposed_idisposable",
            "severity": "medium",
            "message": (
                f"'{match.group(1)}' looks like IDisposable but is not wrapped in "
                "'using' / 'using var'"
            ),
            "location": f"offset {match.start()}",
        })

    # HttpClient instantiated with `new` inside a method body (socket exhaustion)
    httpclient_inline = re.compile(r"^(?!.*\bstatic\b).*new\s+HttpClient\s*\(\s*\)", re.MULTILINE)
    for match in httpclient_inline.finditer(content):
        smells.append({
            "type": "csharp_new_httpclient",
            "severity": "medium",
            "message": (
                "'new HttpClient()' — prefer IHttpClientFactory or a long-lived "
                "static instance to avoid socket exhaustion"
            ),
            "location": f"offset {match.start()}",
        })

    # Missing await: `Task.Run(` / async method call assigned but never awaited.
    # Heuristic: a statement ending in `Async()` or `Async(...)` followed by `;`
    # with no `await` keyword on the same line.
    for line_no, line in enumerate(content.split("\n"), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "/*", "*")):
            continue
        if re.match(r"[\w.]*\w+Async\s*\(.*\)\s*;\s*$", stripped):
            smells.append({
                "type": "csharp_missing_await",
                "severity": "medium",
                "message": "Async method called without 'await' — Task is discarded",
                "location": f"line {line_no}",
            })

    return smells


def check_java_specific_smells(content: str) -> List[Dict]:
    """Java-specific code smells documented in languages/java.md."""
    smells: List[Dict] = []
    # Java comment syntax matches C#, so the same stripper applies.
    content = _strip_csharp_comments(content)

    # Empty catch block — swallows the exception silently.
    for match in re.finditer(r"catch\s*\([^)]*\)\s*\{\s*\}", content):
        smells.append({
            "type": "java_empty_catch",
            "severity": "high",
            "message": "Empty catch block swallows exceptions silently",
            "location": f"offset {match.start()}",
        })

    # printStackTrace() as error handling — use a logger instead.
    for match in re.finditer(r"\.printStackTrace\s*\(\s*\)", content):
        smells.append({
            "type": "java_print_stack_trace",
            "severity": "medium",
            "message": (
                "'printStackTrace()' is not real error handling — log via a "
                "proper logger or rethrow with context"
            ),
            "location": f"offset {match.start()}",
        })

    # InterruptedException caught without restoring the interrupt flag.
    for match in re.finditer(
        r"catch\s*\(\s*InterruptedException\s+(\w+)\s*\)\s*\{(.*?)\}",
        content,
        re.DOTALL,
    ):
        if "interrupt()" not in match.group(2):
            smells.append({
                "type": "java_swallowed_interrupt",
                "severity": "high",
                "message": (
                    "InterruptedException caught without "
                    "'Thread.currentThread().interrupt()' — breaks cooperative "
                    "cancellation"
                ),
                "location": f"offset {match.start()}",
            })

    # Closeable resource instantiated outside try-with-resources (leak heuristic).
    resource_hint = re.compile(
        r"^(?!\s*try\b)\s*(?:final\s+)?[\w<>\[\]]+\s+\w+\s*=\s*new\s+"
        r"(\w*(?:InputStream|OutputStream|Reader|Writer|Stream|Connection))\s*\(",
        re.MULTILINE,
    )
    for match in resource_hint.finditer(content):
        smells.append({
            "type": "java_unclosed_resource",
            "severity": "medium",
            "message": (
                f"'{match.group(1)}' looks like an AutoCloseable but is not in a "
                "try-with-resources statement"
            ),
            "location": f"offset {match.start()}",
        })

    # Heavy object built per use instead of shared as a singleton.
    # A `static` field assignment is the recommended singleton form — skip it.
    heavy_object = re.compile(
        r"^(?!.*\bstatic\b).*\bnew\s+(ObjectMapper|Gson)\s*\(\s*\)",
        re.MULTILINE,
    )
    for match in heavy_object.finditer(content):
        smells.append({
            "type": "java_per_use_heavy_object",
            "severity": "medium",
            "message": (
                f"'new {match.group(1)}()' is expensive — share a singleton "
                "instance instead of constructing per call"
            ),
            "location": f"offset {match.start()}",
        })

    return smells


def check_c_specific_smells(content: str) -> List[Dict]:
    """C-specific code smells documented in languages/c.md.

    Focuses on memory-safety and command/format-string patterns that the
    CERT C Coding Standard and the CWE catalogue rank as the
    highest-impact footguns. C uses the same line/block comment syntax as
    C# and Java, so the existing comment stripper applies.
    """
    smells: List[Dict] = []
    content = _strip_csharp_comments(content)

    # 1. Banned functions — no bounds check on any of them.
    banned = {
        "gets": "no bounds check, removed from C11 (CWE-242)",
        "strcpy": "no bounds check — prefer strncpy or strlcpy",
        "strcat": "no bounds check — prefer strncat or strlcat",
        "sprintf": "no bounds check — prefer snprintf",
        "vsprintf": "no bounds check — prefer vsnprintf",
    }
    for fn, reason in banned.items():
        for m in re.finditer(rf"\b{fn}\s*\(", content):
            smells.append({
                "type": f"c_banned_{fn}",
                "severity": "high",
                "message": f"'{fn}()' is unsafe: {reason}",
                "location": f"offset {m.start()}",
            })

    # 2. Format-string vulnerability — printf/syslog called with a bare
    # identifier as the format argument (CWE-134). Skip when the first
    # arg is a string literal.
    # fprintf and syslog take the format as second argument.
    for fn, before in (("printf", ""), ("fprintf", r"[^,()]+,\s*"), ("syslog", r"[^,()]+,\s*")):
        pattern = rf"\b{fn}\s*\(\s*{before}(?!\")(\w+)\s*[,\)]"
        for m in re.finditer(pattern, content):
            smells.append({
                "type": "c_format_string",
                "severity": "high",
                "message": (
                    f"'{fn}({m.group(1)})' uses a non-literal format string "
                    "— CWE-134 format string vulnerability"
                ),
                "location": f"offset {m.start()}",
            })

    # 3. Unbounded scanf — `%s` without a width specifier invites overflow.
    scanf_call = re.compile(
        r"\b(?:scanf|fscanf|sscanf)\s*\(\s*[^)]*?\"([^\"]*)\""
    )
    for m in scanf_call.finditer(content):
        fmt = m.group(1)
        if "%s" in fmt:
            smells.append({
                "type": "c_unbounded_scanf",
                "severity": "high",
                "message": (
                    "scanf '%s' without a width specifier — unbounded read "
                    "can overflow the destination buffer"
                ),
                "location": f"offset {m.start()}",
            })

    # 4. malloc / calloc / realloc result dereferenced without a NULL check
    # within 5 lines. CWE-690.
    lines = content.split("\n")
    malloc_assign = re.compile(
        r"^\s*(?:[\w\*]+\s+)?\*?(\w+)\s*=\s*\(?[\w\s\*]*\)?\s*"
        r"(?:m|c|re)alloc\s*\("
    )
    for i, line in enumerate(lines):
        m = malloc_assign.match(line)
        if not m:
            continue
        var = m.group(1)
        window = "\n".join(lines[i + 1 : i + 6])
        null_check = re.compile(
            rf"\bif\s*\([^)]*(?:{re.escape(var)}\s*==\s*NULL"
            rf"|NULL\s*==\s*{re.escape(var)}"
            rf"|!\s*{re.escape(var)}\b"
            rf"|{re.escape(var)}\s*!=\s*NULL)"
            rf"|\b(?:if|assert)\s*\(\s*{re.escape(var)}\s*(?:\)|&&|!=)"
        )
        if not null_check.search(window):
            smells.append({
                "type": "c_malloc_unchecked",
                "severity": "medium",
                "message": (
                    f"'{var}' from malloc/calloc/realloc is not NULL-checked "
                    "within 5 lines — dereferencing NULL is UB (CWE-690)"
                ),
                "location": f"line {i + 1}",
            })

    # 5. free(p) without setting p to NULL on the next real line.
    # CWE-416 use-after-free guardrail.
    free_call = re.compile(r"^\s*free\s*\(\s*(\w+)\s*\)\s*;")
    for i, line in enumerate(lines):
        m = free_call.match(line)
        if not m:
            continue
        var = m.group(1)
        for j in range(i + 1, min(i + 3, len(lines))):
            nxt = lines[j].strip()
            if not nxt:
                continue
            if re.match(rf"^{re.escape(var)}\s*=\s*NULL\s*;", nxt):
                break
            smells.append({
                "type": "c_free_without_null",
                "severity": "low",
                "message": (
                    f"'free({var})' not followed by '{var} = NULL;' — "
                    "dangling pointer can be reused (CWE-416)"
                ),
                "location": f"line {i + 1}",
            })
            break

    # 6. system() with a non-string-literal argument — command injection.
    system_pattern = re.compile(r"\bsystem\s*\(\s*(?!\"|NULL\b)(\w+)\s*\)")
    for m in system_pattern.finditer(content):
        smells.append({
            "type": "c_system_non_literal",
            "severity": "high",
            "message": (
                f"'system({m.group(1)})' with a non-literal argument — "
                "command injection (CWE-78); use execve with validated args"
            ),
            "location": f"offset {m.start()}",
        })

    return smells


def check_solid_violations(content: str) -> List[Dict]:
    """Check for potential SOLID principle violations."""
    violations = []

    # OCP: Type checking instead of polymorphism
    type_checks = len(re.findall(r"isinstance\(|type\(.*\)\s*==|typeof\s+\w+\s*===", content))
    if type_checks > 2:
        violations.append({
            "principle": "OCP",
            "name": "Open/Closed Principle",
            "severity": "medium",
            "message": f"Found {type_checks} type checks - consider using polymorphism"
        })

    # LSP/ISP: NotImplementedError
    not_impl = len(re.findall(r"raise\s+NotImplementedError|not\s+implemented", content, re.IGNORECASE))
    if not_impl:
        violations.append({
            "principle": "LSP/ISP",
            "name": "Liskov/Interface Segregation",
            "severity": "low",
            "message": f"Found {not_impl} unimplemented methods - may indicate oversized interface"
        })

    # DIP: Too many direct imports
    imports = len(re.findall(r"^(?:import|from)\s+", content, re.MULTILINE))
    if imports > THRESHOLDS["max_imports"]:
        violations.append({
            "principle": "DIP",
            "name": "Dependency Inversion Principle",
            "severity": "low",
            "message": f"File has {imports} imports - consider dependency injection"
        })

    return violations


def calculate_quality_score(
    line_metrics: Dict,
    functions: List[Dict],
    classes: List[Dict],
    smells: List[Dict],
    violations: List[Dict]
) -> int:
    """Calculate overall quality score (0-100)."""
    score = 100

    # Deduct for code smells
    for smell in smells:
        if smell["severity"] == "high":
            score -= 10
        elif smell["severity"] == "medium":
            score -= 5
        elif smell["severity"] == "low":
            score -= 2

    # Deduct for SOLID violations
    for violation in violations:
        if violation["severity"] == "high":
            score -= 8
        elif violation["severity"] == "medium":
            score -= 4
        elif violation["severity"] == "low":
            score -= 2

    # Bonus for good comment ratio (10-30%)
    if line_metrics["total"] > 0:
        comment_ratio = line_metrics["comment"] / line_metrics["total"]
        if 0.1 <= comment_ratio <= 0.3:
            score += 5

    # Bonus for reasonable function sizes
    if functions:
        avg_lines = sum(f["lines"] for f in functions) / len(functions)
        if avg_lines < 30:
            score += 5

    return max(0, min(100, score))


def get_grade(score: int) -> str:
    """Convert score to letter grade."""
    if score >= 90:
        return "A"
    elif score >= 80:
        return "B"
    elif score >= 70:
        return "C"
    elif score >= 60:
        return "D"
    else:
        return "F"


def analyze_file(filepath: Path) -> Dict:
    """Analyze a single file for code quality."""
    language = detect_language(filepath)
    if not language:
        return {"error": f"Unsupported file type: {filepath.suffix}"}

    content = read_file_content(filepath)
    if not content:
        return {"error": f"Could not read file: {filepath}"}

    line_metrics = count_lines(content, language)
    functions = find_functions(content, language)
    classes = find_classes(content, language, functions)
    smells = check_code_smells(content, functions, classes, language)
    if language == "csharp":
        smells.extend(check_csharp_specific_smells(content))
    if language == "java":
        smells.extend(check_java_specific_smells(content))
    if language == "c":
        smells.extend(check_c_specific_smells(content))
    for smell in smells:
        if smell["location"].startswith("offset "):
            smell["location"] = f"line {content.count(chr(10), 0, int(smell['location'][7:])) + 1}"
    violations = check_solid_violations(content)
    score = calculate_quality_score(line_metrics, functions, classes, smells, violations)

    return {
        "file": str(filepath),
        "language": language,
        "metrics": {
            "lines": line_metrics,
            "functions": len(functions),
            "classes": len(classes),
            "avg_complexity": round(sum(f["complexity"] for f in functions) / max(1, len(functions)), 1)
        },
        "quality_score": score,
        "grade": get_grade(score),
        "smells": smells,
        "solid_violations": violations,
        "function_details": functions[:10],
        "class_details": classes[:10]
    }


def analyze_directory(
    dir_path: Path,
    recursive: bool = True,
    language: Optional[str] = None
) -> Dict:
    """Analyze all files in a directory."""
    results = []
    extensions = []

    if language:
        extensions = LANGUAGE_EXTENSIONS.get(language, [])
    else:
        for exts in LANGUAGE_EXTENSIONS.values():
            extensions.extend(exts)

    pattern = "**/*" if recursive else "*"

    for ext in extensions:
        for filepath in dir_path.glob(f"{pattern}{ext}"):
            if {"node_modules", ".git"} & set(filepath.relative_to(dir_path).parts):
                continue
            result = analyze_file(filepath)
            if "error" not in result:
                results.append(result)

    if not results:
        return {"error": "No supported files found"}

    total_score = sum(r["quality_score"] for r in results)
    avg_score = total_score / len(results)
    total_smells = sum(len(r["smells"]) for r in results)
    total_violations = sum(len(r["solid_violations"]) for r in results)

    return {
        "directory": str(dir_path),
        "files_analyzed": len(results),
        "average_score": round(avg_score, 1),
        "overall_grade": get_grade(int(avg_score)),
        "total_code_smells": total_smells,
        "total_solid_violations": total_violations,
        "files": sorted(results, key=lambda x: x["quality_score"])
    }


def print_report(analysis: Dict) -> None:
    """Print human-readable analysis report."""
    if "error" in analysis:
        print(f"Error: {analysis['error']}")
        return

    print("=" * 60)
    print("CODE QUALITY REPORT")
    print("=" * 60)

    if "file" in analysis:
        print(f"\nFile: {analysis['file']}")
        print(f"Language: {analysis['language']}")
        print(f"Quality Score: {analysis['quality_score']}/100 ({analysis['grade']})")

        metrics = analysis["metrics"]
        print(f"\nLines: {metrics['lines']['total']} ({metrics['lines']['code']} code, {metrics['lines']['comment']} comments)")
        print(f"Functions: {metrics['functions']}")
        print(f"Classes: {metrics['classes']}")
        print(f"Avg Complexity: {metrics['avg_complexity']}")

        if analysis["smells"]:
            print("\n--- CODE SMELLS ---")
            for smell in analysis["smells"][:10]:
                print(f"  [{smell['severity'].upper()}] {smell['message']} ({smell['location']})")
            if len(analysis["smells"]) > 10:
                print(f"  ... and {len(analysis['smells']) - 10} more. Use --json to see all")

        if analysis["solid_violations"]:
            print("\n--- SOLID VIOLATIONS ---")
            for v in analysis["solid_violations"]:
                print(f"  [{v['principle']}] {v['message']}")
    else:
        print(f"\nDirectory: {analysis['directory']}")
        print(f"Files Analyzed: {analysis['files_analyzed']}")
        print(f"Average Score: {analysis['average_score']}/100 ({analysis['overall_grade']})")
        print(f"Total Code Smells: {analysis['total_code_smells']}")
        print(f"Total SOLID Violations: {analysis['total_solid_violations']}")

        print("\n--- FILES BY QUALITY ---")
        for f in analysis["files"][:10]:
            print(f"  {f['quality_score']:3d}/100 [{f['grade']}] {f['file']}")

    print("\n" + "=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Analyze code quality, smells, and SOLID violations"
    )
    parser.add_argument(
        "path",
        help="File or directory to analyze"
    )
    parser.add_argument(
        "--recursive", "-r",
        action="store_true",
        default=True,
        help="Recursively analyze directories (default: true)"
    )
    parser.add_argument(
        "--language", "-l",
        choices=list(LANGUAGE_EXTENSIONS.keys()),
        help="Filter by programming language"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output in JSON format"
    )
    parser.add_argument(
        "--output", "-o",
        help="Write output to file (with --json)"
    )

    args = parser.parse_args()

    target = Path(args.path).resolve()

    if not target.exists():
        print(f"Error: Path does not exist: {target}", file=sys.stderr)
        sys.exit(1)

    if target.is_file():
        analysis = analyze_file(target)
    else:
        analysis = analyze_directory(target, args.recursive, args.language)

    if args.json:
        output = json.dumps(analysis, indent=2, default=str)
        if args.output:
            with open(args.output, "w") as f:
                f.write(output)
            print(f"Results written to {args.output}")
        else:
            print(output)
    else:
        print_report(analysis)
    if "error" in analysis:
        sys.exit(1)


if __name__ == "__main__":
    main()
