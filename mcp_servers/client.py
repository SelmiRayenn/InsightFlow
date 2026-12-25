from mcp.shared.memory import create_connected_server_and_client_session
async def call(session, tool, **kwargs):
    result = await session.call_tool(tool, kwargs)
    if result.isError or not result.structuredContent:
        raise ValueError('Could not complete '+tool)
    return result.structuredContent


def session_for(server):
    return create_connected_server_and_client_session(server)
