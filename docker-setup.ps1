$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path .private/llm/model.gguf -PathType Leaf)) { throw 'Install the local model first with install_local_model.py' }
foreach ($key in 'IF_DB_PASSWORD','IF_MODEL_KEY') {
    if (!(Test-Path .env) -or !(Select-String -Path .env -Pattern "^$key=" -Quiet)) {
        $bytes = New-Object byte[] 32
        [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
        $value = [BitConverter]::ToString($bytes).Replace('-','')
        [IO.File]::AppendAllText((Join-Path $PSScriptRoot '.env'), [Environment]::NewLine + "$key=$value" + [Environment]::NewLine)
    }
}
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Invalid Compose configuration' }
