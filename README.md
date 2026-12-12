# QEDGuard

**Deterministic, SMT-verified runtime policy firewall for AI agents using the Model Context Protocol (MCP).**

QEDGuard sits as a transparent `stdio` proxy between an MCP host (such as Claude Desktop, Cursor, or an agent runtime) and downstream MCP tool servers. Before any tool call is forwarded, QEDGuard evaluates temporal execution guards and formal mathematical invariants using the [Z3 SMT solver](https://github.com/Z3Prover/z3), recording every decision in a tamper-evident SHA-256 hash-chained audit log.

---

## Why QEDGuard?

Prompt-based guardrails and LLM-as-a-judge checks are probabilistic and can be bypassed via prompt injection or multi-step reasoning drift. QEDGuard enforces deterministic, non-bypassable invariants at the protocol boundary:

- **Fail-Closed by Default:** Unregistered tools, missing entity correlation keys, malformed arguments, or Z3 solver timeouts default to `BLOCKED`.
- **Two-Stage Verification:**
  1. **Temporal & State Guards:** Enforces prerequisite tool calls (`must_precede`), call limits (`max_calls`), and verified session state conditions (`where`) scoped per entity (e.g., `order_id`).
  2. **Z3 SMT Invariants:** Compiles policy formulas via a restricted Python AST compiler (no `eval()`) into Z3 constraints and proves that no counterexample violates the rule.
- **Static Startup Validation:** Policies are checked for schema validity and Z3 satisfiability before the proxy starts, catching contradictory rules at load time.
- **Tamper-Evident Audit Trail:** Appends every `ALLOWED` / `BLOCKED` decision, latency metric, and counterexample to a SHA-256 hash-chained JSONL log.

---

## Architecture

```text
  MCP Host (Agent / IDE)
        │  JSON-RPC 2.0 (stdin / stdout)
        ▼
┌───────────────────────────────────────────────────────┐
│                 QEDGuard MCP Proxy                    │
│                                                       │
│  1. tools/list  ──► forwarded to downstream server    │
│  2. tools/call  ──► PolicyEngine.verify_call()        │
│       ├─ Stage 1: Temporal & Session State Guards     │
│       ├─ Stage 2: Z3 SMT Invariant Verification       │
│       ├─ BLOCKED ──► CallToolResult(is_error=True)    │
│       └─ ALLOWED ──► forward to downstream server     │
│                        └─ on success: record_result() │
│                            (extract typed facts)      │
│  3. Every decision ──► SHA-256 AuditLogger (.jsonl)   │
└───────┬───────────────────────────────────────────────┘
        │  JSON-RPC 2.0 (subprocess stdin / stdout)
        ▼
  Downstream MCP Server (Database, Payments, ERP, ...)
```

---

## Installation

Requires Python 3.10+.

```bash
git clone https://github.com/<your-username>/qedGuard.git
cd qedGuard
python3 -m venv .venv
source .venv/bin/activate
pip install .
```

Verify the CLI installation:

```bash
qedguard --help
```

---

## Quickstart

### 1. Define a Policy (`examples/refund_policy.yaml`)

```yaml
version: "1.0"
name: "ecommerce-refund-guard"
default_mode: "fail_closed"
solver_timeout_ms: 50

tools:
  check_warehouse_return:
    extract_facts:
      entity_key: "args.order_id"
      fields:
        return_status:
          path: "status"
          type: "str"
        order_total:
          path: "total"
          type: "float"

  refund_order:
    entity_key: "args.order_id"
    rules:
      - id: "require-verified-return"
        stage: "temporal"
        must_precede: "check_warehouse_return"
        where: "facts.return_status == 'RECEIVED'"
        max_calls: 1
        message: "Warehouse return must be RECEIVED and refunded at most once."

      - id: "enforce-refund-bounds"
        stage: "invariant"
        variables:
          amount: "args.amount"
          order_total: "facts.order_total"
          max_limit: 250.0
        formula: "0 < amount <= max_limit and amount <= order_total"
        message: "Refund amount must be positive, <= 250.0, and <= verified order total."
```

### 2. Validate Policy Schema & Z3 Satisfiability

Run static verification before deploying a policy (suitable for CI/CD gates):

```bash
qedguard check examples/refund_policy.yaml
```

### 3. Wrap Any Downstream MCP Server

Prefix your existing MCP server command with `qedguard wrap`:

```bash
qedguard wrap \
  --policy examples/refund_policy.yaml \
  --audit qedguard_audit.jsonl \
  -- python3 path/to/your_mcp_server.py
```

### 4. Verify Audit Log Integrity

Check that no log entries have been modified, deleted, or reordered:

```bash
qedguard audit verify qedguard_audit.jsonl
```

---

## MCP Host Integration (e.g., Claude Desktop)

Wrap an existing MCP server entry in `claude_desktop_config.json` without changing the downstream server code:

```json
{
  "mcpServers": {
    "ecommerce-guarded": {
      "command": "/path/to/.venv/bin/qedguard",
      "args": [
        "wrap",
        "--policy",
        "/path/to/examples/refund_policy.yaml",
        "--audit",
        "/path/to/qedguard_audit.jsonl",
        "--",
        "python3",
        "/path/to/your_mcp_server.py"
      ]
    }
  }
}
```

---

## Project Structure

```text
qedGuard/
├── examples/
│   └── refund_policy.yaml          # Reference e-commerce refund policy
├── src/qedGuard/
│   ├── adapters/
│   │   └── mcp_stdio.py            # Transparent MCP stdio proxy adapter
│   ├── core/
│   │   ├── audit.py                # SHA-256 hash-chained JSONL audit logger & verifier
│   │   ├── compiler.py             # Safe Python AST -> Z3 expression compiler
│   │   ├── engine.py               # Two-stage PolicyEngine (Temporal + Z3 SMT)
│   │   └── session.py              # Entity-isolated session execution & fact store
│   ├── policy/
│   │   ├── loader.py               # YAML loader + static Z3 satisfiability check
│   │   └── schema.py               # Pydantic policy models
│   └── cli.py                      # CLI entrypoint (check, wrap, audit verify)
├── test/
│   ├── test_audit.py               # Hash-chain & tamper-detection tests
│   ├── test_compiler_and_session.py# AST safety, Z3 types, and entity isolation tests
│   ├── test_engine.py              # End-to-end engine & counterexample tests
│   ├── test_mcp_e2e.py             # Full subprocess MCP client/proxy/server E2E test
│   └── test_policy_loader.py       # Schema & contradictory invariant rejection tests
└── pyproject.toml
```

---

## Running the Test Suite

```bash
pytest -v
```

---

## License

MIT