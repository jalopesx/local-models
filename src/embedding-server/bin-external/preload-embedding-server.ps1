<#
.SYNOPSIS
    Downloads the container image and the model files of the embedding-server, so that it can then run
    with no internet access.

.DESCRIPTION
    Run once, before the first deployment (and again only to change the model or the image).
    - Pulls the Text Embeddings Inference image into Docker Desktop.
    - Downloads BAAI/bge-m3 (only the files the CPU embedding server uses: ONNX weights, tokenizer and
      configuration) into the Hugging Face cache folder, which the pod mounts from the host.
    The download runs in a disposable Python container (huggingface_hub is installed there), so nothing
    is installed on the PC. Files already in the cache are not downloaded again.
    Run it from target/embedding-server (the build writes the image version into this copy).

.EXAMPLE
    .\preload-embedding-server.ps1
#>
param(
    # Windows folder mounted by the pod (values.yaml / manifests: huggingface cache hostPath).
    [string]$CacheDir = (Join-Path $env:USERPROFILE ".cache\huggingface"),
    [string]$EmbeddingImage = "@embedding-server.image@",
    [string]$EmbeddingModel = "BAAI/bge-m3",
    [string]$DownloadImage = "python:3.12-slim-trixie"
)

$ErrorActionPreference = "Stop"

function Invoke-Docker {
    param([string[]]$Arguments)
    # docker writes progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
    $ErrorActionPreference = "Continue"
    & docker $Arguments
    if ($LASTEXITCODE -ne 0) { throw "docker $($Arguments[0]) failed (exit code $LASTEXITCODE)" }
}

New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null

Write-Host "Pulling $EmbeddingImage"
Invoke-Docker -Arguments "pull", $EmbeddingImage

# The Python code is written to a temporary folder mounted in the container: Windows PowerShell 5.1 does not
# escape double quotes in native arguments, so no quoted code is passed on the command line.
$work = Join-Path ([IO.Path]::GetTempPath()) ("preload-embedding-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $work | Out-Null
$download = @"
import os
from huggingface_hub import snapshot_download

embedding = snapshot_download(os.environ['EMBEDDING_MODEL'], allow_patterns=[
    'config.json', 'config_sentence_transformers.json', 'sentence_bert_config.json', 'modules.json',
    'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json',
    '1_Pooling/*', 'onnx/model.onnx', 'onnx/model.onnx_data',
])
print('Embedding model:', embedding)
"@
[IO.File]::WriteAllText((Join-Path $work "download.py"), $download)

try {
    Write-Host "Downloading $EmbeddingModel into $CacheDir"
    Invoke-Docker -Arguments "run", "--rm", "-e", "EMBEDDING_MODEL=$EmbeddingModel", "-e", "HF_HOME=/root/.cache/huggingface",
        "-v", "${CacheDir}:/root/.cache/huggingface", "-v", "${work}:/work:ro", $DownloadImage,
        "sh", "-c", "pip install --quiet --no-cache-dir huggingface_hub && python /work/download.py"
} finally {
    Remove-Item -Recurse -Force -Path $work -ErrorAction SilentlyContinue
}

Write-Host "Done. The embedding-server can now run offline."
