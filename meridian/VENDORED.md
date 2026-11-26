# Vendored copy

Copied unchanged (except `__pycache__/`) from the course repo:

- Source: `gen-ai-course/meridian/`
- Commit: `090dde4` (2026-11-18)

Why a copy and not a dependency: the course package also installs chromadb, which pulls onnxruntime, and onnxruntime
has no wheel for this Mac on newer Python. The simulator itself needs only `pyyaml` (plus `fastmcp`, `pydantic-ai`
and `streamlit` for its optional MCP servers, agent runtime and lab UI, added in the steps that use them).
The vendored tests (`tests/test_simulator.py`) also need `pytest` and `fastmcp`; they are not run until those are added.

Do not edit files here. Project behaviour goes in `src/incident_center/`; to update, copy again and change the commit.
