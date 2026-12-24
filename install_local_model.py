"""Download and verify the optional Windows CPU chat runtime and model."""
from pathlib import Path
import hashlib
import zipfile
import httpx
import time
from concurrent.futures import ThreadPoolExecutor

root = Path(__file__).resolve().parent / '.private' / 'llm'


def obtain(url, name, size, digest):
    target = root / name
    def valid(path):
        if not path.exists() or path.stat().st_size != size:
            return False
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest() == digest
    if valid(target):
        return target
    part = root / (name + '.download')
    step = 4194304
    def fetch(start):
        end = min(size, start + step) - 1
        for attempt in range(6):
            try:
                result = client.get(url, headers={'Range': f'bytes={start}-{end}'})
                result.raise_for_status()
                if result.headers.get('content-range') != f'bytes {start}-{end}/{size}' or len(result.content) != end-start+1:
                    raise ValueError('Unexpected download range')
                return result.content
            except (httpx.HTTPError, ValueError):
                if attempt == 5:
                    raise
                time.sleep(2**attempt)
    with httpx.Client(follow_redirects=True, timeout=60) as client, part.open('ab') as out, ThreadPoolExecutor(6) as pool:
        while out.tell() < size:
            start = out.tell()
            for chunk in pool.map(fetch, range(start, min(size, start + 12*step), step)):
                out.write(chunk)
    if not valid(part):
        raise ValueError('Checksum mismatch for ' + name)
    part.replace(target)
    return target


if __name__ == '__main__':
    root.mkdir(parents=True, exist_ok=True)
    archive = obtain('https://github.com/ggml-org/llama.cpp/releases/download/b13683/llama-b13683-bin-win-cpu-x64.zip',
                     'runtime.zip', 27768909, 'ccda6033fdd95d62093ff3239e4ffc5edaf4eb08691e7457c2bc840f85c8e545')
    if not (root / 'runtime' / 'llama-server.exe').exists():
        with zipfile.ZipFile(archive) as package:
            package.extractall(root / 'runtime')
    obtain('https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf',
           'model.gguf', 1117320736, '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e')
