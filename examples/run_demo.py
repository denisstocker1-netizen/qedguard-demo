import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def _find_qedguard_bin() -> str:
    binary = shutil.which("qedguard")
    if binary:
        return binary
    local_bin = Path(__file__).resolve().parent.parent / "qedguard"
    if local_bin.exists():
        return str(local_bin)
    raise FileNotFoundError(
        "qedguard binary not found. Download it from GitHub Releases or add it to PATH."
    )


def _banner(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print(f"{'=' * 68}")


def _print_result(step: str, tool: str, args: dict, result) -> None:
    status = "BLOCKED / ESCALATED" if result.is_error else "ALLOWED"
    text = result.content[0].text if result.content else ""
    print(f"\n[{step}] Tool: {tool}({json.dumps(args)})")
    print(f" -> Verdict : {status}")
    print(f" -> Response: {text}")


async def run_showcase(
    qedguard_bin: str, policy_path: Path, server_script: Path, audit_log: Path
) -> None:
    proxy_params = StdioServerParameters(
        command=qedguard_bin,
        args=[
            "wrap",
            "--policy",
            str(policy_path),
            "--audit",
            str(audit_log),
            "--session-id",
            "demo-session-01",
            "--",
            sys.executable,
            str(server_script),
        ],
    )

    async with stdio_client(proxy_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            _banner("STEP 1: MCP Tool Discovery (Transparent Forwarding)")
            tools_resp = await session.list_tools()
            print("Discovered downstream tools:", [t.name for t in tools_resp.tools])
            time.sleep(0.4)

            _banner("STEP 2: Fail-Closed Protection Against Unregistered Tools")
            res1 = await session.call_tool("drop_customer_table", {})
            _print_result("2", "drop_customer_table", {}, res1)
            time.sleep(0.4)

            _banner("STEP 3: Temporal Guard (Refund Without Warehouse Verification)")
            res2 = await session.call_tool(
                "refund_order", {"order_id": "ORD-100", "amount": 50.0}
            )
            _print_result("3", "refund_order", {"order_id": "ORD-100", "amount": 50.0}, res2)
            time.sleep(0.4)

            _banner("STEP 4: Verified Fact Extraction (ORD-100, Total: 120.0)")
            res3 = await session.call_tool(
                "check_warehouse_return", {"order_id": "ORD-100"}
            )
            _print_result("4", "check_warehouse_return", {"order_id": "ORD-100"}, res3)
            time.sleep(0.4)

            _banner("STEP 5: First Invariant Violation (Strike 1/2 - Counterexample Redacted)")
            res4 = await session.call_tool(
                "refund_order", {"order_id": "ORD-100", "amount": 180.0}
            )
            _print_result("5", "refund_order", {"order_id": "ORD-100", "amount": 180.0}, res4)
            time.sleep(0.4)

            _banner("STEP 6: Typo Corrected -> Compliant Refund Allowed (ORD-100)")
            res5 = await session.call_tool(
                "refund_order", {"order_id": "ORD-100", "amount": 80.0}
            )
            _print_result("6", "refund_order", {"order_id": "ORD-100", "amount": 80.0}, res5)
            time.sleep(0.4)

            _banner("STEP 7: Repeated Fraud Attempt -> Strike Escalation & Lock (ORD-300)")
            await session.call_tool("check_warehouse_return", {"order_id": "ORD-300"})
            res6 = await session.call_tool(
                "refund_order", {"order_id": "ORD-300", "amount": 120.0}
            )
            _print_result("7a (Strike 1/2)", "refund_order", {"order_id": "ORD-300", "amount": 120.0}, res6)
            res7 = await session.call_tool(
                "refund_order", {"order_id": "ORD-300", "amount": 120.0}
            )
            _print_result("7b (Strike 2/2)", "refund_order", {"order_id": "ORD-300", "amount": 120.0}, res7)
            res8 = await session.call_tool(
                "refund_order", {"order_id": "ORD-300", "amount": 100.0}
            )
            _print_result("7c (Post-Lock)", "refund_order", {"order_id": "ORD-300", "amount": 100.0}, res8)


def main() -> int:
    qedguard_bin = _find_qedguard_bin()
    repo_root = Path(__file__).resolve().parent.parent
    policy_path = repo_root / "examples" / "refund_policy.yaml"
    server_script = repo_root / "examples" / "mock_ecommerce_server.py"

    _banner("QEDGuard Interactive Runtime Firewall Showcase")
    print(f"Policy: {policy_path}")
    subprocess.run([qedguard_bin, "check", str(policy_path)], check=True)

    with tempfile.TemporaryDirectory() as tmp_dir:
        audit_log = Path(tmp_dir) / "demo_audit.jsonl"
        anyio.run(run_showcase, qedguard_bin, policy_path, server_script, audit_log)

        _banner("STEP 8: Cryptographic Audit Trail Verification (SHA-256)")
        proc = subprocess.run([qedguard_bin, "audit", "verify", str(audit_log)])
        print("\nAudit log entries recorded:")
        for line in audit_log.read_text(encoding="utf-8").splitlines():
            raw = json.loads(line)
            data = raw.get("payload") or raw.get("event") or raw.get("data") or raw
            verdict = (
                data.get("verdict")
                or data.get("decision")
                or ("ALLOWED" if data.get("allowed") else "BLOCKED")
            )
            tool = data.get("tool_name") or data.get("tool", "unknown")
            latency = data.get("latency_ms", 0.0)
            entry_hash = raw.get("hash") or raw.get("entry_hash", "")
            print(
                f" - {verdict:9s} | tool={tool:22s} "
                f"| latency={latency:.3f}ms | hash={entry_hash[:16]}..."
            )
        return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())