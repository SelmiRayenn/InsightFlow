"""Two in-process MCP servers. Each data session is scoped to one immutable CSV."""
import re
import httpx
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
from data_science.engine import profile, parse, cleaning_experiment
from meta_learning.ranker import rank

def identifier(name):
    return bool(re.search(r'(^|[ _.-])(id|uuid|index|identifier|email|phone|postcode|zip|record|guid)($|[ _.-])',
                          re.sub(r'([a-z])([A-Z])',r'\1_\2',name).lower()))


def science(text, model=None):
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
        order = rank(frame[[target,*predictors]],target,model)
        result = cleaning_experiment(text,dict(target=target,predictors=predictors,order=order))
        return dict(result,ranking=order,predictors=predictors,ranker=(model or {}).get('version','public-v1'))

    return server
