# Local Model Chat Apps

Two minimal console applications to chat with the model currently loaded on the local
OpenAI-compatible server (vLLM, port `8987`). The server is either the `llm-server` in Kubernetes,
reached through `kubectl -n local-models port-forward svc/llm-server 8987:8000` (it is only
reachable inside the cluster), or a container started with `src/bin/run-Qwen3-14B-AWQ.ps1`.
The model id is detected automatically from `GET /v1/models` unless `--model` is given.

Both apps stream the answer, keep the conversation history, and share the same commands
(user interface in Portuguese): `/ajuda`, `/limpar`, `/modelo`, `/sair`.

## Python

- Source: `src/python/chat_app.py` (standard library only)
- Run: `python src/python/chat_app.py [--host localhost] [--port 8987] [--model ID] [--system TEXT] [--temperature 0.7]`
- Tests: `python -m unittest discover -s src/python`

## Java

- Source: `src/java/org/jalopesx/chat/` (`ChatClient`, `ChatApp`), Jackson for JSON
- Build and test: `mvn verify` (Spotless check, compile, JUnit 4 tests, runnable jar)
- Run: `java -jar target/local-models-chat.jar [--host localhost] [--port 8987] [--model ID] [--system TEXT] [--temperature 0.7]`

## Notes

- The Java `HttpClient` is forced to HTTP/1.1: its default HTTP/2 upgrade makes vLLM drop the request body (HTTP 400).
- Reasoning text (`reasoning_content`) is not shown; only the final answer. With Qwen3, append `/no_think` to a message to skip thinking.
- Tests use a fake in-process server, so they do not need the model running.
