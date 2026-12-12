# QEDGuard

**Deterministic, Z3 SMT-verified runtime policy firewall for AI agents using the Model Context Protocol (MCP).**

QEDGuard sits as a transparent `stdio` proxy between an MCP host (such as Claude Desktop, Cursor, or a custom agent runtime) and downstream MCP tool servers. Before any tool call is forwarded, QEDGuard evaluates temporal execution guards and formal mathematical invariants using the Z3 SMT solver, recording every decision in a tamper-evident SHA-256 hash-chained audit log.

---

## Why QEDGuard?

Prompt-based guardrails and LLM-as-a-judge checks are probabilistic and can be bypassed via prompt injection or multi-step reasoning drift. QEDGuard enforces deterministic invariants at the protocol boundary:

- **Fail-Closed by Default:** Unregistered tools, missing entity correlation keys, malformed arguments, or Z3 solver timeouts default to `BLOCKED`.
- **Two-Stage Verification:**
  1. **Temporal & State Guards:** Enforces prerequisite tool calls (`must_precede`), call limits (`max_calls`), and verified session state conditions (`where`) scoped per entity (e.g., `order_id`).
  2. **Z3 SMT Invariants:** Compiles policy formulas into Z3 constraints and proves that no counterexample violates the rule.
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

## Installation (Prebuilt CLI Binary)

Download the standalone `qedguard` CLI binary (includes the bundled Z3 SMT solver — no Python package dependencies required):

```bash
# Linux (x86_64)
curl -fL https://github.com/denisstocker1-netizen/qedguard-demo/releases/latest/download/qedguard -o qedguard
chmod +x qedguard
sudo mv qedguard /usr/local/bin/
```

Verify the CLI installation:

```bash
qedguard --help
```

---

## Interactive Showcase Demo

Clone this repository to run the end-to-end E-Commerce MCP firewall showcase (requires Python 3.10+ with `mcp` and `anyio` for the mock server and client):

```bash
git clone https://github.com/denisstocker1-netizen/qedguard-demo.git
cd qedguard-demo
pip install mcp anyio
python3 examples/run_demo.py
```

The showcase demonstrates:
1. Transparent MCP tool discovery (`tools/list`)
2. Fail-closed blocking of unregistered tools (`drop_customer_table`)
3. Temporal enforcement (`check_warehouse_return` must precede `refund_order`)
4. Verified fact extraction from downstream tool responses (`order_total = 120.0`)
5. Z3 counterexample generation on prompt-injected over-refund attempts (`amount = 180.0`)
6. Compliant execution within proven bounds (`amount = 80.0`)
7. Cryptographic verification of the SHA-256 audit log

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
      "command": "/usr/local/bin/qedguard",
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

## Repository Contents

```text
qedguard-demo/
├── examples/
│   ├── mock_ecommerce_server.py    # Reference downstream MCP server
│   ├── refund_policy.yaml          # Reference e-commerce refund policy
│   └── run_demo.py                 # Interactive 7-step showcase script
├── LICENSE                         # Evaluation & Binary Use License
└── README.md
```

---

## License & Enterprise Access

The `qedguard` CLI binary and example policies are provided under the [Evaluation & Binary Use License](LICENSE).  
For source access, multi-node deployments, or custom enterprise policy support, visit [qedguard.com](https://qedguard.com) or contact `denis@qedguard.com`.
