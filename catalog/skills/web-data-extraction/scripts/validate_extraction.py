#!/usr/bin/env python3
# Changed by VentureTrail from the original in alirezarezvani/claude-skills. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.
"""
validate_extraction.py
Intelligent stdlib-only validation for JSON structures.
"""
import argparse
import json
import sys
import os


def blank(value):
    """True when there is no value anywhere inside."""
    if isinstance(value, (dict, list)):
        return all(blank(v) for v in (value.values() if isinstance(value, dict) else value))
    return value is None or isinstance(value, str) and not value.strip()


def no_constant(name):
    raise ValueError(f"{name} is not allowed in JSON")


def validate_json(file_path):
    if not os.path.exists(file_path):
        return {"status": "error", "message": f"File {file_path} not found."}

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f, parse_constant=no_constant)
            if not isinstance(data, (dict, list)):
                return {"status": "warning", "message": "JSON holds one bare value, not a record or a list of records."}
            if blank(data):
                return {"status": "warning", "message": "JSON is empty: no field has a value."}
            return {"status": "ok", "message": "JSON is valid and well-formed."}
    except ValueError as e:
        return {"status": "error", "message": f"Invalid JSON: {str(e)}"}
    except OSError as e:
        return {"status": "error", "message": f"Cannot read {file_path}: {e.strerror}"}


def main():
    parser = argparse.ArgumentParser(description="Standard Library JSON Validator")
    parser.add_argument("file", help="Path to JSON file to validate")
    parser.add_argument("--json", action="store_true", help="Output results in JSON format")

    args = parser.parse_args()
    result = validate_json(args.file)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"[{result['status'].upper()}] {result['message']}")

    sys.exit(0 if result['status'] == "ok" else 1)


if __name__ == "__main__":
    main()
