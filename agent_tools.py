"""Two in-process MCP servers. Each data session is scoped to one immutable CSV."""
import re
import httpx
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
from data_engine import profile, parse, cleaning_experiment
from meta_ranker import rank

catalog = FastMCP('Public data')


@catalog.tool()
def import_public_dataset(name: str) -> dict[str, object]:
    """Read a named public teaching dataset. No arbitrary URLs or paths."""
    from sklearn.datasets import load_iris, load_wine
    if name in ('iris','wine'):
        frame = {'iris':load_iris,'wine':load_wine}[name](as_frame=True).frame
        return {'csv_text':frame.to_csv(index=False),'source':'scikit-learn / '+name}
    if name == 'uci-wine-red':
        url = 'https://archive.ics.uci.edu/ml/machine-learning-databases/wine-quality/winequality-red.csv'
        response = httpx.get(url,timeout=12)
        response.raise_for_status()
        import pandas as pd
        import io
        frame = pd.read_csv(io.BytesIO(response.content),sep=';')
        if len(frame)!=1599 or 'quality' not in frame:
            raise ValueError('Unexpected UCI schema')
        return {'csv_text':frame.to_csv(index=False),'source':url}
    raise ValueError('Unknown public dataset')


def identifier(name):
    return bool(re.search(r'(^|[ _.-])(id|uuid|index|identifier|email|phone|postcode|zip|record|guid)($|[ _.-])',
                          re.sub(r'([a-z])([A-Z])',r'\1_\2',name).lower()))


def science(text):
    server = FastMCP('Data science')
    frame = parse(text)

    @server.tool()
    def inspect_quality() -> dict[str, object]:
        """Summarize missingness and candidate columns without returning source rows."""
        summary = profile(text)
        for column in summary['columns']:
            name = column['name']
            column['identifier'] = identifier(name)
            column['trim'] = int((frame[name]!=frame[name].str.strip()).sum())
            column.pop('categories',None)
            column.pop('histogram',None)
        summary.pop('preview')
        return summary

    @server.tool()
    def compare_methods(target: str, predictors: list[str]) -> dict[str, object]:
        """Rank and validate four methods on this session's CSV."""
        if identifier(target) or any(identifier(p) for p in predictors):
            raise ValueError('Identifier excluded')
        order = rank(frame[[target,*predictors]],target)
        result = cleaning_experiment(text,dict(target=target,predictors=predictors,order=order))
        return dict(result,ranking=order,predictors=predictors)

    return server


async def call(session, tool, **kwargs):
    result = await session.call_tool(tool, kwargs)
    if result.isError or not result.structuredContent:
        raise ValueError('Could not complete '+tool)
    return result.structuredContent


def session_for(server):
    return create_connected_server_and_client_session(server)


async def public_csv(name):
    async with session_for(catalog) as session:
        return await call(session,'import_public_dataset',name=name)

