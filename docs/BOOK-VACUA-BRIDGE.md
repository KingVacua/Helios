# Apollyon ↔ The Book — Communication Line

> How Apollyon communicates with The Book (BOOK-VACUA). This document preserves the connection path; it does not copy BOOK-VACUA knowledge into Helios.

## Boundary rule

BOOK-VACUA knowledge stays in BOOK-VACUA's own context (KingVacua/VacuaInterval, `projects/BOOK-VACUA/`). Apollyon communicates with The Book through the bridge below. Nothing is copied across contexts unless Vacua explicitly names both contexts.

## The BOOK-VACUA MCP snapshot bridge

- **Location:** [KingVacua/VacuaInterval](https://github.com/KingVacua/VacuaInterval) at `projects/BOOK-VACUA/bridge/` (`bridge_core.py`, `server.py`, `keygen.py`, `smoke.py`, `test_bridge_core.py`).
- **Nature:** read-only Streamable HTTP MCP service. It is a deployed snapshot exporter, not a live synchronized application.
- **Exports:** Law/Index/BOOK-VACUA from Brain, trusted BOOK-VACUA rules, root `WORKING-BIBLE*.md`, and BOOK-VACUA context Markdown/JSON.
- **Hosting:** built from the authorized Render checkout; auto-deploy refreshes only after successful deployments. Every response identifies the deployed snapshot, not live GitHub HEAD. No runtime GitHub token required.
- **Authentication:** bearer key with SHA-256 hash configured in Render (`MCP_API_KEY_SHA256`); `keygen.py` writes the raw key outside Git with mode 0600 and prints only its hash. Without a configured hash, private MCP requests fail closed. No credential is issued by saving the code.

## Usage notes

- Health is not end-to-end readiness.
- Scope/content/selection limits are enforced; last-chunk delivery is not complete-file receipt.
- Static-key mode has one principal; no OAuth or publisher.
- Run: install `requirements.txt`, run the bridge unittest suite, `bridge_core.py` to create `context_snapshot.json`, `smoke.py` for loopback MCP testing; serve with `python3 -m uvicorn server:app --app-dir projects/BOOK-VACUA/bridge`.
- Full source of truth: `projects/BOOK-VACUA/bridge/README.md` in KingVacua/VacuaInterval.

## Related systems

- **ApollyonCore CI watch** (automation, created 2026-10-31): timed check reporting ApollyonCore CI pass/failure once per completed run.
- **ApollyonCore review kernel**: recommendation-only task/evidence review with append-only hash-chained ledger.
