#!/usr/bin/env python3
"""Validate the store index against schema/index.schema.json without jsonschema."""
import base64
import json
import re
import urllib.request
from pathlib import Path

CFG = Path.home() / "workspace/.work/ce-clone/.git/config"
TOK = re.search(r"https://x-access-token:([^@]+)@github\.com", CFG.read_text(encoding="utf-8")).group(1)


def get(url):
    req = urllib.request.Request(url)
    req.add_header("Authorization", f"Bearer {TOK}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "validator")
    return urllib.request.urlopen(req, timeout=60).read()


schema = json.loads(get("https://raw.githubusercontent.com/jieapi/AiCode-Plugins-Store/main/schema/index.schema.json"))
ref = json.loads(get("https://api.github.com/repos/Mira-dawn/https-github.com-jieapi-AiCode-Plugins-Store-fork"
                     "/contents/index.json?ref=update-dsh.purge-1.0.8"))
doc = json.loads(base64.b64decode(ref["content"]).decode())

defs = schema["$defs"]
errors = []


def check(inst, sch, path):
    if "$ref" in sch:
        return check(inst, defs[sch["$ref"].split("/")[-1]], path)
    if "oneOf" in sch:
        matches = 0
        for sub in sch["oneOf"]:
            mark = len(errors)
            check(inst, sub, path)
            if len(errors) == mark:
                matches += 1
            else:
                del errors[mark:]
        if matches != 1:
            errors.append(f"{path}: matches {matches} oneOf branches")
        return
    t = sch.get("type")
    if t == "object":
        if not isinstance(inst, dict):
            errors.append(f"{path}: not object")
            return
        for key in sch.get("required", []):
            if key not in inst:
                errors.append(f"{path}: missing {key}")
        props = sch.get("properties", {})
        if sch.get("additionalProperties") is False:
            for key in inst:
                if key not in props:
                    errors.append(f"{path}: extra key {key}")
        for key, val in inst.items():
            if key in props:
                check(val, props[key], f"{path}.{key}")
    elif t == "array":
        if not isinstance(inst, list):
            errors.append(f"{path}: not array")
            return
        if "minItems" in sch and len(inst) < sch["minItems"]:
            errors.append(f"{path}: fewer than minItems")
        if "maxItems" in sch and len(inst) > sch["maxItems"]:
            errors.append(f"{path}: more than maxItems")
        if sch.get("uniqueItems") and len({json.dumps(x, sort_keys=True) for x in inst}) != len(inst):
            errors.append(f"{path}: duplicate items")
        for i, val in enumerate(inst):
            check(val, sch.get("items", {}), f"{path}[{i}]")
    elif t == "string":
        if not isinstance(inst, str):
            errors.append(f"{path}: not string")
            return
        if "minLength" in sch and len(inst) < sch["minLength"]:
            errors.append(f"{path}: shorter than minLength")
        if "maxLength" in sch and len(inst) > sch["maxLength"]:
            errors.append(f"{path}: longer than maxLength")
        if "pattern" in sch and not re.search(sch["pattern"], inst):
            errors.append(f"{path}: does not match {sch['pattern']}")
        if "enum" in sch and inst not in sch["enum"]:
            errors.append(f"{path}: not in enum")
    if "const" in sch and inst != sch["const"]:
        errors.append(f"{path}: const mismatch")


check(doc, schema, "$")
print("entries:", len(doc["plugins"]))
print("errors:", errors or "none")
print("valid:", not errors)
