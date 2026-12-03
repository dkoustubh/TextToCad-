# INSTALLATION.md — Setup & Run Instructions

## 1. Backend Workbench (macOS / Linux / Windows)

```bash
cd /Users/admin/Desktop/CAD
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.api:app --host 0.0.0.0 --port 9999
```

Open `http://127.0.0.1:9999` in your browser.

## 2. Environment Variables (`.env`)

- `VLLM_API_BASE` — Gemma 4 31B / Mistral vLLM OpenAI-compatible endpoint (default `http://127.0.0.1:8000/v1`)
- `DEFAULT_WORKSTATION_IP` — Windows CAD workstation IP (default `192.168.11.150`)
- `INVENTOR_AGENT_PORT` — Workstation agent port (default `8001`)
- `WORKBENCH_PUBLIC_HOST` — Reachable IP/hostname of the OmniCAD backend for the Windows workstation
- `MODERN_CAD_MCP_ENABLED` — Optional (`false` by default). Set `true` only with a licensed Modern CAD MCP server.
- `MODERN_CAD_MCP_URL` / `MODERN_CAD_MCP_COMMAND` — Optional endpoint/command for Modern CAD MCP.

## 3. Windows Autodesk Inventor Workstation Agent

On the Windows PC with Autodesk Inventor 2025+ installed:

```bat
cd workstation_agent
pip install -r requirements.txt pywin32
run_inventor_agent.bat
```

## 4. Running Automated Tests

```bash
.venv/bin/pytest -v
```
