# Logging & Observability

How to control log verbosity and agent trace detail. Two env vars: `SIKICH_LOG_LEVEL` and `AGENT_TRACE_LEVEL`.

---

## Business Value at a Glance

| Setting | Business value |
|---|---|
| **`SIKICH_LOG_LEVEL`** | Right-size operational visibility — DEBUG when troubleshooting (full forensic trail), INFO in steady state (compact, low-storage) |
| **`AGENT_TRACE_LEVEL`** | Choose how much "thinking" to show users — full transparency builds trust in chat UIs; concise/none is cleaner for embedded integrations |
| **Per-query trace override** | Different surfaces (admin console vs. mobile app) can request different verbosity from the same backend — no separate deployment needed |
| **Daily log rotation** | Predictable disk usage; old logs are easy to ship off-server for retention/compliance |
| **Source-of-truth logs** | Every error, every failed retrieval, every long-running call is captured — supports root-cause analysis without re-running the issue |

Bottom line: observability is what turns "the assistant is slow today" into a fixable, measurable problem.

---

## Log Verbosity: `SIKICH_LOG_LEVEL`

**Default**: `"INFO"` — read at `settings.py:46`

Standard Python logging levels, in order of verbosity:

| Level | What gets logged |
|---|---|
| `DEBUG` | Everything — internal function calls, intermediate values, chunk counts, token counts |
| `INFO` (default) | Major events — ingestion start/finish, query received, tool calls, errors |
| `WARNING` | Unexpected but non-fatal conditions — deprecated calls, slow operations, fallbacks |
| `ERROR` | Failures — exceptions caught, failed API calls |

### Where logs go
`logs/sikich_rag_YYYYMMDD.log` — daily-rotating file plus console output.

### When to change

| Want | Set to |
|---|---|
| **Troubleshooting a specific issue** | `DEBUG` (warning: very large log files) |
| **Normal operation** | `INFO` (default) |
| **Quieter production logs** | `WARNING` |
| **Minimal logs, errors only** | `ERROR` |

### How to change
```env
SIKICH_LOG_LEVEL=DEBUG
```
Restart backend.

### Log file growth

At DEBUG level, a busy backend can generate 50–500MB of logs per day. Monitor disk space. At INFO, typically under 10MB/day.

The logger rotates daily, so old logs accumulate under `logs/`. Clean up periodically or set up external log rotation if disk space matters.

---

## Agent Response Detail: `AGENT_TRACE_LEVEL`

**Default**: `"full"` — read at `settings.py:49–51`

Controls how much agent reasoning detail is included in **API responses** (not log files). Useful for frontend display vs. lean integrations.

| Level | What the API returns |
|---|---|
| `full` (default) | Plan, all tool calls, arguments, tool results, final answer, sources |
| `concise` | Final answer and sources only; no tool trace |
| `none` | Final answer only; no sources, no tool trace |

### When to change

| Scenario | Set to |
|---|---|
| Default chat UI — show users the agent's work | `full` |
| Embedded in another app that just needs the answer | `concise` |
| Minimal payload for mobile/low-bandwidth | `none` |
| Debugging what the agent did | `full` |

### How to change
```env
AGENT_TRACE_LEVEL=concise
```
Restart backend.

Invalid values fall back to `full` automatically (`settings.py:51`).

---

## Per-Query Override

The API also accepts a `trace_level` parameter at query time. If the caller sets it, the env var default is overridden for that query:

```
POST /api/query/agent
{
  "query": "...",
  "trace_level": "concise"
}
```

This allows the frontend to request different trace levels per user preference without changing server config.

---

## Debugging a Specific Query

When something goes wrong with a query:

1. Enable maximum verbosity:
   ```env
   SIKICH_LOG_LEVEL=DEBUG
   AGENT_TRACE_LEVEL=full
   ```
2. Restart backend.
3. Re-run the problem query.
4. Inspect:
   - **The API response** — `full` trace shows plan, tool calls, arguments, results
   - **`logs/sikich_rag_YYYYMMDD.log`** — DEBUG logs show chunk counts, retrieval scores, LLM inputs/outputs
5. Remember to turn DEBUG back off afterward to avoid log bloat.

---

## What Is Logged vs. Traced

| Info | Where to find it |
|---|---|
| HTTP request received | Log file (middleware) |
| Tool call arguments | API trace (`full`) AND log file (DEBUG) |
| Retrieval scores | Log file only (DEBUG level) |
| LLM token counts | Log file only (DEBUG level) |
| Error stacktraces | Log file always; API response only if `API_DEBUG=true` |
| Final answer | API response (always); log file (INFO) |
| User-facing sources | API response only |

---

## What You Cannot Configure Here

- ❌ Log file path/location (fixed to `logs/sikich_rag_YYYYMMDD.log`)
- ❌ Log rotation cadence (fixed to daily)
- ❌ Log format (fixed; defined in `core/utils/logger.py`)
- ❌ Per-module log levels (global only)
- ❌ Sending logs to external systems (App Insights, CloudWatch, etc.) — requires code integration

To change any of these, edit `core/utils/logger.py`.
