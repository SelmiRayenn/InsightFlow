from mcp.server.fastmcp import FastMCP
import httpx
from .client import session_for, call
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


async def public_csv(name):
    async with session_for(catalog) as session:
        return await call(session,'import_public_dataset',name=name)
