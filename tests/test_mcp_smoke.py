import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def _parse_tool_payload(result) -> dict:
    """Extract JSON payload returned by a FastMCP tool call."""
    assert result.content, "Empty tool response content"
    text = result.content[0].text
    return json.loads(text)


async def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    server_script = repo_root / "mcp_server.py"
    sample_file = repo_root / "tests" / "sample.md"

    with tempfile.TemporaryDirectory() as allowed_tmp, tempfile.TemporaryDirectory() as blocked_tmp:
        allowed_dir = Path(allowed_tmp).resolve()
        blocked_dir = Path(blocked_tmp).resolve()

        allowed_doc = allowed_dir / "runbook.md"
        allowed_doc.write_text("Click Save.\n", encoding="utf-8")

        blocked_doc = blocked_dir / "secret.md"
        blocked_doc.write_text("Click Save.\n", encoding="utf-8")

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["STE_ALLOWED_DIRS"] = str(allowed_dir)

        params = StdioServerParameters(
            command=sys.executable,
            args=[str(server_script)],
            env=env,
        )

        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init_res = await session.initialize()
                server_info = getattr(init_res, "server_info", None) or getattr(init_res, "serverInfo")
                print(f"[PASS] initialize: {server_info.name}")

                tools_res = await session.list_tools()
                tool_names = {t.name for t in tools_res.tools}
                assert {"validate_ste", "validate_ste_text"} <= tool_names, f"Missing tools: {tool_names}"
                print(f"[PASS] tools/list: {sorted(tool_names)}")

                # 1. validate_ste on an allowed file
                res_file = await session.call_tool(
                    "validate_ste",
                    {"file_path": str(allowed_doc), "mode": "procedure"},
                )
                payload_file = _parse_tool_payload(res_file)
                assert payload_file.get("ok") is not False, f"Expected allowed file to pass sandbox: {payload_file}"
                print("[PASS] validate_ste (allowed file)")

                # 2. validate_ste_text in memory
                res_text = await session.call_tool(
                    "validate_ste_text",
                    {"text": "Utilize the CLI to restart the service.", "mode": "procedure"},
                )
                payload_text = _parse_tool_payload(res_text)
                assert payload_text.get("ok") is not False, f"Expected text check to run: {payload_text}"
                print("[PASS] validate_ste_text (in-memory draft)")

                # 3. STE_ALLOWED_DIRS rejection on blocked file
                res_blocked = await session.call_tool(
                    "validate_ste",
                    {"file_path": str(blocked_doc), "mode": "procedure"},
                )
                payload_blocked = _parse_tool_payload(res_blocked)
                assert payload_blocked.get("ok") is False, f"Expected rejection for blocked path: {payload_blocked}"
                err_text = f"{payload_blocked.get('error', '')} {payload_blocked.get('message', '')}".lower()
                assert "rejected" in err_text, f"Unexpected error: {payload_blocked}"
                print("[PASS] STE_ALLOWED_DIRS rejection (outside path)")

                # Optional check if repo sample exists
                if sample_file.exists():
                    print(f"[INFO] sample fixture present at {sample_file}")

    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
