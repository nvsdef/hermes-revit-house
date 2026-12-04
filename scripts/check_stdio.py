"""Launch the bundled MCP and list tools without contacting Revit."""
import asyncio,json,sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
ROOT=Path(__file__).resolve().parents[1]/'mcp/revit-mcp-server'
async def main():
    params=StdioServerParameters(command=sys.executable,args=[str(ROOT/'main.py')])
    async with stdio_client(params) as (reader,writer), ClientSession(reader,writer) as session:
        await session.initialize()
        tools=await session.list_tools()
        names={tool.name for tool in tools.tools}
        if names!=set(json.loads((ROOT/'tests/tool_contract.json').read_text())):raise RuntimeError('MCP tool set differs from contract')
        print(f'PASS: {len(names)} MCP tools discovered over stdio; no tool invoked.')
if __name__=='__main__':asyncio.run(asyncio.wait_for(main(),45))
