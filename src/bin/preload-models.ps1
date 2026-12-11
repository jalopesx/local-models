<#
.SYNOPSIS
    Downloads the container images and the model files used by the llm-server and the
    embedding-server, so that both servers can then run with no internet access.

.DESCRIPTION
    Run once, before the first deployment (and again only to change a model or an image).
    - Pulls the vLLM and Text Embeddings Inference images into Docker Desktop.
    - Downloads Qwen/Qwen3-14B-AWQ (all files) and BAAI/bge-m3 (only the files the CPU
      embedding server uses: ONNX weights, tokenizer and configuration) into the Hugging Face
      cache folder, which the pods mount from the host.
    The download runs inside the vLLM image (it already contains huggingface_hub), so nothing
    is installed on the PC. Files already in the cache are not downloaded again.

.EXAMPLE
    .\src\bin\preload-models.ps1
#>
param(
    # Windows folder mounted by the pods (values.yaml / manifests: huggingface cache hostPath).
    [string]$CacheDir = (Join-Path $env:USERPROFILE ".cache\huggingface"),
    [string]$LlmImage = "vllm/vllm-openai:v0.34.0",
    [string]$EmbeddingImage = "ghcr.io/huggingface/text-embeddings-inference:cpu-1.10.1",
    [string]$LlmModel = "Qwen/Qwen3-14B-AWQ",
    [string]$EmbeddingModel = "BAAI/bge-m3"
)

$ErrorActionPreference = "Stop"

function Invoke-Docker {
    param([string[]]$Arguments)
    # docker writes progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
    $ErrorActionPreference = "Continue"
    & docker @Arguments
    if ($LASTEXITCODE -ne 0) { throw "docker $($Arguments[0]) failed (exit code $LASTEXITCODE)" }
}

New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null

Write-Host "Pulling $LlmImage and $EmbeddingImage"
Invoke-Docker @("pull", $LlmImage)
Invoke-Docker @("pull", $EmbeddingImage)

# The models are passed as environment variables, so the Python code below is a fixed text.
# Single quotes only: Windows PowerShell 5.1 does not escape double quotes in native arguments.
$download = @"
import os
from huggingface_hub import snapshot_download

llm = snapshot_download(os.environ['LLM_MODEL'])
print('LLM model:', llm)
embedding = snapshot_download(os.environ['EMBEDDING_MODEL'], allow_patterns=[
    'config.json', 'config_sentence_transformers.json', 'sentence_bert_config.json', 'modules.json',
    'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json',
    '1_Pooling/*', 'onnx/model.onnx', 'onnx/model.onnx_data',
])
print('Embedding model:', embedding)
"@

Write-Host "Downloading $LlmModel and $EmbeddingModel into $CacheDir"
Invoke-Docker @("run", "--rm", "--entrypoint", "python3",
    "-e", "LLM_MODEL=$LlmModel", "-e", "EMBEDDING_MODEL=$EmbeddingModel",
    "-v", "${CacheDir}:/root/.cache/huggingface",
    $LlmImage, "-c", $download)

Write-Host "Done. The llm-server and the embedding-server can now run offline."
