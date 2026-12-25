"""Machine-readable product boundaries.

Diagnosis is read-only. Generated code and exports are explicit user actions.
The policy is exposed through /api/health so clients (CLI, IDE, web) can show
the same boundary instead of each re-implementing it.
"""

from __future__ import annotations

PRODUCT_PERMISSIONS = {
    "read_project": True,
    "run_local_tools": True,
    "write_project_files": False,
    "auto_apply_suggestions": False,
    "requires_confirmation": ["vivado_bundle", "generate_code_insert"],
    "network_model_calls": "only_when_an_ai_feature_is_invoked",
    "note": "诊断默认只读；生成代码和导出包都需要用户明确触发。",
}
