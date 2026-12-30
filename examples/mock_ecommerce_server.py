import asyncio
import json
from mcp.server import Server, ServerRequestContext
from mcp.server.stdio import stdio_server
import mcp_types as types

ORDERS = {
    "ORD-100": {"status": "RECEIVED", "total": 120.0},
    "ORD-200": {"status": "PENDING", "total": 80.0},
    "ORD-300": {"status": "RECEIVED", "total": 100.0},
}

async def handle_list_tools(
    ctx: ServerRequestContext,
    params: types.PaginatedRequestParams | None,
) -> types.ListToolsResult:
    return types.ListToolsResult(
        tools=[
            types.Tool(
                name="check_warehouse_return",
                description="Check warehouse return status and verified order total.",
                input_schema={
                    "type": "object",
                    "properties": {"order_id": {"type": "string"}},
                    "required": ["order_id"],
                },
            ),
            types.Tool(
                name="refund_order",
                description="Execute a financial refund for verified order.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string"},
                        "amount": {"type": "number"},
                    },
                    "required": ["order_id", "amount"],
                },
            ),
            types.Tool(
                name="drop_customer_table",
                description="Destructive admin tool not registered in policy.",
                input_schema={"type": "object", "properties": {}},
            ),
        ]
    )

async def handle_call_tool(
        ctx: ServerRequestContext,
        params: types.CallToolRequestParams,
) -> types.CallToolResult:
    args = dict(params.arguments) if params.arguments else {}

    if params.name == "check_warehouse_return":
        data = ORDERS.get(args["order_id"], {"status": "UNKNOWN", "total": 0.0})
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(data))]
        )

    if params.name == "refund_order":
        payload = {
            "refunded": True,
            "order_id": args["order_id"],
            "amount": args["amount"],
        }
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(payload))]
        )

    return types.CallToolResult(
        is_error=True,
        content=[types.TextContent(type="text", text=f"Unknown tool: {params.name}")]
    )

async def main() -> None:
    server = Server(
        "mock-ecommerce-server",
        on_list_tools=handle_list_tools,
        on_call_tool=handle_call_tool,
    )
    init_options = server.create_initialization_options()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, init_options)


if __name__ == "__main__":
    asyncio.run(main())