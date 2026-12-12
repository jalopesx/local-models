<#
.SYNOPSIS
    Downloads the container image and the model files of the llm-server, so that it can then run
    with no internet access.

.DESCRIPTION
    Run once, before the first deployment (and again only to change the model or the image).
    - Pulls the vLLM image into Docker Desktop.
    - Downloads Qwen/Qwen3-14B-AWQ (all files) into the Hugging Face cache folder, which the pod
      mounts from the host.
    The download runs inside the vLLM image (it already contains huggingface_hub), so nothing
    is installed on the PC. Files already in the cache are not downloaded again.
    Run it from target/llm-server (the build writes the image version into this copy).

.EXAMPLE
    .\preload-llm-server.ps1
#>
param(
    # Windows folder mounted by the pod (values.yaml / manifests: huggingface cache hostPath).
    [string]$CacheDir = (Join-Path $env:USERPROFILE ".cache\huggingface"),
    [string]$LlmImage = "@llm-server.image@",
    [string]$LlmModel = "Qwen/Qwen3-14B-AWQ"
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

Write-Host "Pulling $LlmImage"
Invoke-Docker -Arguments "pull", $LlmImage

# The model is passed as an environment variable, so the Python code below is a fixed text.
# Single quotes only: Windows PowerShell 5.1 does not escape double quotes in native arguments.
$download = "import os; from huggingface_hub import snapshot_download; print('LLM model:', snapshot_download(os.environ['LLM_MODEL']))"

Write-Host "Downloading $LlmModel into $CacheDir"
Invoke-Docker -Arguments "run", "--rm", "--entrypoint", "python3", "-e", "LLM_MODEL=$LlmModel",
    "-v", "${CacheDir}:/root/.cache/huggingface", $LlmImage, "-c", $download

Write-Host "Done. The llm-server can now run offline."
