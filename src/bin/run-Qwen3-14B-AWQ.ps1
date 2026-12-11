docker run --gpus all `
  --ipc=host -p 8987:8000 `
  -v ~/.cache/huggingface:/root/.cache/huggingface `
  vllm/vllm-openai:latest Qwen/Qwen3-14B-AWQ `
  --max-model-len 8192 `
  --max-num-seqs 1 `
  --gpu-memory-utilization 0.80 `
  --enable-prefix-caching `
  --enable-auto-tool-choice `
  --tool-call-parser hermes `
  --reasoning-parser deepseek_r1
  
  