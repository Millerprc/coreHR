# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-CANVAS-20261201: layout metadata stays bounded and execution-neutral."""
import pytest
from pydantic import ValidationError

from hris.modules.bpms.schemas import BPMSDefinition
from hris.modules.bpms.validation import validate_definition


def payload():
    return {
        "code": "canvas", "name": "Canvas synthetic",
        "nodes": [{"id": "start", "label": "Start", "type": "start"},
                  {"id": "end", "label": "End", "type": "end"}],
        "edges": [{"source": "start", "target": "end"}],
    }


def test_old_definitions_load_without_layout():
    definition = BPMSDefinition.model_validate(payload())
    assert all(node.position is None for node in definition.nodes)
    validate_definition(definition)


def test_layout_roundtrip_preserves_graph_rules():
    body = payload()
    body["nodes"][0]["position"] = {"x": -100000, "y": 100000}
    definition = BPMSDefinition.model_validate(body)
    validate_definition(definition)
    restored = BPMSDefinition.model_validate_json(definition.model_dump_json())
    assert restored == definition
    assert restored.nodes[0].position.x == -100000
    assert restored.edges[0].target == "end"
    restored.edges[0].target = "start"
    with pytest.raises(ValueError):
        validate_definition(restored)


@pytest.mark.parametrize("position", [
    {"x": float("nan"), "y": 0}, {"x": float("inf"), "y": 0},
    {"x": 0, "y": float("-inf")}, {"x": 100001, "y": 0},
    {"x": 0, "y": -100001}, {"x": 0},
    {"x": 0, "y": 0, "script": "ignored?"},
    {"x": True, "y": 0}, {"x": "10", "y": 0},
])
def test_invalid_layout_is_rejected(position):
    body = payload()
    body["nodes"][0]["position"] = position
    with pytest.raises(ValidationError):
        BPMSDefinition.model_validate(body)
