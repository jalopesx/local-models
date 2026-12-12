# Local Model Chat Apps

Two minimal console applications to chat with the model of the `llm-server` (OpenAI-compatible API, vLLM). They run on the PC, not in the cluster, so they are not an image: their folder `src/chat-apps/` has no `docker/`, `helm/` or `k8s/`. The `llm-server` is only reachable inside the cluster, so open a port-forward first and keep it running while you chat (the apps use `localhost:8987` by default):

```powershell
kubectl -n local-models port-forward svc/llm-server 8987:8000
```

The model id is detected automatically from `GET /v1/models` unless `--model` is given. Both apps stream the answer, keep the conversation history, and share the same commands (user interface in Portuguese): `/ajuda`, `/limpar`, `/modelo`, `/sair`.

## Structure

```text
src/chat-apps/
├── pom.xml                         Maven module (jar with Jackson 2 only)
├── build-chat-apps.ps1/.sh         build of this folder (no image)
├── java/main/org/jalopesx/chat/    ChatApp, ChatClient (Java app)
├── java/main/org/jalopesx/model/   LocalLlmClient (minimal client, not used by the apps)
├── java/test/                      JUnit 5 tests (fake in-process server)
└── python/
    ├── chat_app.py                 Python app (standard library only)
    ├── local_llm_client.py         minimal client example (needs the openai package)
    └── tests/test_chat_app.py      unit tests (fake in-process server)
```

## Build

```powershell
.\src\chat-apps\build-chat-apps.ps1
```

It runs `mvn -pl src/chat-apps -am package` (Spotless check, compile, tests) and writes `target/chat-apps/chat-apps.jar` and a copy of the Python app in `target/chat-apps/python/`.

## Run

- Java: `java -jar target/chat-apps/chat-apps.jar [--host localhost] [--port 8987] [--model ID] [--system TEXT] [--temperature 0.7]`
- Python: `python src/chat-apps/python/chat_app.py [--host localhost] [--port 8987] [--model ID] [--system TEXT]`

## Tests

- Java: `mvn verify` (or `build-chat-apps.ps1`).
- Python: `python -m unittest discover -s src/chat-apps/python/tests`

## Notes

- The Java `HttpClient` is forced to HTTP/1.1: its default HTTP/2 upgrade makes vLLM drop the request body (HTTP 400).
- Reasoning text (`reasoning_content`) is not shown; only the final answer. With Qwen3, append `/no_think` to a message to skip thinking.
- Tests use a fake in-process server, so they do not need the model running.
