# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: generate frontend contracts directly from Pydantic JSON Schema.

Run from apps/api: python -m hris.modules.bpms.export_contract [--check]
"""
import argparse
import json
from pathlib import Path
from .schemas import BPMSDefinition


#: 生成物落在 apps/web/src 下，受版权守卫管辖，因此生成器必须自己把声明写进产物。
#: 与 scripts/check-license-header.mjs 的模板逐字一致；改这里就要同步重新生成产物。
LICENSE_HEADER = (
    "// Copyright (c) 2026 coreHR 项目贡献者\n"
    "// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。"
)


def typescript(schema: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1]
    if "const" in schema:
        return json.dumps(schema["const"], ensure_ascii=False)
    if "enum" in schema:
        return " | ".join(json.dumps(item, ensure_ascii=False) for item in schema["enum"])
    if "anyOf" in schema:
        return " | ".join(typescript(item) for item in schema["anyOf"])
    kind = schema.get("type")
    if kind == "array":
        return f"Array<{typescript(schema['items'])}>"
    if kind == "object":
        if "properties" not in schema:
            additional = schema.get("additionalProperties", {})
            return f"Record<string, {typescript(additional) if isinstance(additional, dict) else 'unknown'}>"
        # Output describes materialized definitions: Pydantic defaults are present.
        fields = [f"  {json.dumps(key)}: {typescript(value)};" for key, value in schema["properties"].items()]
        return "{\n" + "\n".join(fields) + "\n}"
    return {"string": "string", "integer": "number", "number": "number", "boolean": "boolean", "null": "null"}.get(kind, "unknown")


def render() -> tuple[str, str]:
    schema = BPMSDefinition.model_json_schema()
    sections = [LICENSE_HEADER, "// BPMS-20261201: GENERATED from Pydantic. Do not edit manually."]
    for name, definition in schema.get("$defs", {}).items():
        sections.append(f"export type {name} = {typescript(definition)};")
    sections.append(f"export type BPMSDefinition = {typescript(schema)};")
    return "\n\n".join(sections) + "\n", json.dumps(schema, ensure_ascii=False, indent=2) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[6]
    ts, schema = render()
    outputs = {root / "apps/web/src/business/features/bpms/generated.ts": ts, root / "docs/requirements/BPMS/definition.schema.json": schema}
    for path, content in outputs.items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                raise SystemExit(f"契约生成文件已漂移: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
