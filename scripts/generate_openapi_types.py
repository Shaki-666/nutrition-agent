"""Write the FastAPI OpenAPI contract and dependency-free TypeScript schema types."""
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.main import app  # noqa: E402


def ts_type(schema):
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    if "anyOf" in schema:
        return " | ".join(dict.fromkeys(ts_type(item) for item in schema["anyOf"]))
    if "enum" in schema:
        return " | ".join(json.dumps(item, ensure_ascii=False) for item in schema["enum"])
    kind = schema.get("type")
    if kind == "array":
        return f"Array<{ts_type(schema.get('items', {}))}>"
    if kind == "object":
        if schema.get("additionalProperties") is not False and "additionalProperties" in schema:
            value = schema["additionalProperties"]
            return f"Record<string, {ts_type(value) if isinstance(value, dict) else 'unknown'}>"
        required = set(schema.get("required", []))
        fields = [f"{json.dumps(name, ensure_ascii=False)}{'?' if name not in required else ''}: {ts_type(value)}"
                  for name, value in schema.get("properties", {}).items()]
        return "{ " + "; ".join(fields) + " }"
    return {"integer": "number", "number": "number", "string": "string",
            "boolean": "boolean", "null": "null"}.get(kind, "unknown")


def render(openapi):
    lines = ["// Generated from frontend/openapi.json. Run: python scripts/generate_openapi_types.py",
             "// Do not edit by hand.", ""]
    for name, schema in sorted(openapi["components"]["schemas"].items()):
        if schema.get("type") == "object" and schema.get("additionalProperties") in (None, False):
            required = set(schema.get("required", []))
            lines.append(f"export interface {name} {{")
            for field, value in schema.get("properties", {}).items():
                lines.append(f"  {json.dumps(field, ensure_ascii=False)}{'?' if field not in required else ''}: {ts_type(value)};")
            lines.append("}\n")
        else:
            lines.append(f"export type {name} = {ts_type(schema)};\n")
    lines.append("export interface ApiOperationMap {")
    for path, path_item in sorted(openapi["paths"].items()):
        for method in ("get", "post", "put", "patch", "delete"):
            if method not in path_item:
                continue
            operation = path_item[method]
            parameters = operation.get("parameters", [])
            params = "{ " + "; ".join(
                f"{json.dumps(item['name'], ensure_ascii=False)}{'?' if not item.get('required') else ''}: {ts_type(item.get('schema', {}))}"
                for item in parameters) + " }"
            body_schema = operation.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema")
            body = ts_type(body_schema) if body_schema else "never"
            success = next((value for code, value in operation.get("responses", {}).items()
                            if str(code).startswith("2")), {})
            response_schema = success.get("content", {}).get("application/json", {}).get("schema")
            response = ts_type(response_schema) if response_schema else "void"
            lines.append(f"  {json.dumps(method.upper() + ' ' + path)}: {{ params: {params}; body: {body}; response: {response} }};")
    lines.append("}\n")
    return "\n".join(lines)


def main():
    target = ROOT / "frontend"
    target.mkdir(exist_ok=True)
    contract = app.openapi()
    (target / "openapi.json").write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    types = target / "types"
    types.mkdir(exist_ok=True)
    (types / "api.ts").write_text(render(contract), encoding="utf-8")


if __name__ == "__main__":
    main()
