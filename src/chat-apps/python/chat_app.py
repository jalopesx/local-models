"""Interactive console chat with the model served by a local OpenAI-compatible server (vLLM).

Usage:
    python src/chat-apps/python/chat_app.py [--host localhost] [--port 8987] [--model ID] [--system TEXT]

The user interface is in Portuguese; code and logs are in English.
Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import urllib.error
import urllib.request
from typing import Callable, Iterator

LOGGER = logging.getLogger("chat_app")

DEFAULT_HOST = "localhost"
DEFAULT_PORT = 8987
DEFAULT_SYSTEM_PROMPT = "És um assistente útil. Responde sempre em português de Portugal."
DEFAULT_TEMPERATURE = 0.7
REQUEST_TIMEOUT_SECONDS = 300


class ChatClientError(Exception):
    """Raised when the model server cannot be reached or returns an error."""


class ChatClient:
    """Minimal client for an OpenAI-compatible /v1 API that keeps the conversation history."""

    def __init__(self, base_url: str, model: str | None = None, system_prompt: str = DEFAULT_SYSTEM_PROMPT,
                 temperature: float = DEFAULT_TEMPERATURE, api_key: str = "local-key") -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._temperature = temperature
        self._system_prompt = system_prompt
        self._history: list[dict[str, str]] = []
        self._model = model or self.detect_model()
        self.reset()

    @property
    def model(self) -> str:
        return self._model

    @property
    def history(self) -> list[dict[str, str]]:
        return list(self._history)

    def reset(self) -> None:
        """Clears the conversation, keeping only the system prompt."""
        self._history = [{"role": "system", "content": self._system_prompt}] if self._system_prompt else []

    def detect_model(self) -> str:
        """Returns the id of the first model loaded on the server."""
        data = json.loads(self._request("GET", "/models").read().decode("utf-8"))
        models = data.get("data") or []
        if not models:
            raise ChatClientError("The server has no model loaded")
        return models[0]["id"]

    def send(self, user_message: str, on_token: Callable[[str], None] | None = None) -> str:
        """Sends a user message (streaming) and returns the full answer, which is added to the history."""
        self._history.append({"role": "user", "content": user_message})
        payload = {
            "model": self._model,
            "messages": self._history,
            "temperature": self._temperature,
            "stream": True,
        }
        try:
            parts: list[str] = []
            for token in self._stream_tokens(payload):
                if not parts:
                    # Leading blank lines (left by some reasoning models) are skipped
                    token = token.lstrip()
                    if not token:
                        continue
                parts.append(token)
                if on_token:
                    on_token(token)
        except Exception:
            self._history.pop()
            raise
        answer = "".join(parts)
        self._history.append({"role": "assistant", "content": answer})
        return answer

    def _stream_tokens(self, payload: dict) -> Iterator[str]:
        response = self._request("POST", "/chat/completions", payload)
        with response:
            for raw_line in response:
                line = raw_line.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                data = line[len("data:"):].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                for choice in chunk.get("choices", []):
                    content = (choice.get("delta") or {}).get("content")
                    if content:
                        yield content

    def _request(self, method: str, path: str, payload: dict | None = None):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(self._base_url + path, data=body, method=method)
        request.add_header("Authorization", f"Bearer {self._api_key}")
        if body is not None:
            request.add_header("Content-Type", "application/json")
        try:
            return urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS)
        except urllib.error.HTTPError as error:
            with error:
                detail = error.read().decode("utf-8", errors="replace")
            LOGGER.error("HTTP %s on %s: %s", error.code, path, detail)
            raise ChatClientError(f"HTTP {error.code}: {detail}") from error
        except (urllib.error.URLError, OSError) as error:
            LOGGER.error("Cannot reach %s: %s", self._base_url, error)
            raise ChatClientError(str(error)) from error


HELP_TEXT = """Comandos disponíveis:
  /ajuda    mostra esta ajuda
  /limpar   começa uma conversa nova
  /modelo   mostra o modelo em uso
  /sair     termina a aplicação"""


def run_console(client: ChatClient, read_line: Callable[[str], str] = input,
                write: Callable[[str], None] = lambda text: print(text, end="", flush=True)) -> None:
    """Interactive read-eval-print loop. Ends on /sair, EOF or Ctrl+C."""
    write(f"Ligado ao modelo '{client.model}'. Escreve /ajuda para ver os comandos.\n")
    while True:
        try:
            message = read_line("\nTu: ").strip()
        except (EOFError, KeyboardInterrupt):
            write("\nAté logo!\n")
            return
        if not message:
            continue
        command = message.lower()
        if command in ("/sair", "/exit", "/quit"):
            write("Até logo!\n")
            return
        if command == "/ajuda":
            write(HELP_TEXT + "\n")
            continue
        if command == "/limpar":
            client.reset()
            write("Conversa reiniciada.\n")
            continue
        if command == "/modelo":
            write(f"Modelo: {client.model}\n")
            continue
        write("Modelo: ")
        try:
            client.send(message, on_token=write)
            write("\n")
        except ChatClientError as error:
            write(f"\n[Erro ao comunicar com o modelo: {error}]\n")
        except KeyboardInterrupt:
            write("\n[Resposta interrompida]\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Chat em consola com o modelo local (API compatível com OpenAI).")
    parser.add_argument("--host", default=DEFAULT_HOST, help="servidor do modelo (por omissão: localhost)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="porta do servidor (por omissão: 8987)")
    parser.add_argument("--model", default=None, help="id do modelo (por omissão: o modelo carregado no servidor)")
    parser.add_argument("--system", default=DEFAULT_SYSTEM_PROMPT, help="prompt de sistema")
    parser.add_argument("--temperature", type=float, default=DEFAULT_TEMPERATURE, help="temperatura (por omissão: 0.7)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    base_url = f"http://{args.host}:{args.port}/v1"
    try:
        client = ChatClient(base_url, model=args.model, system_prompt=args.system, temperature=args.temperature)
    except ChatClientError as error:
        print(f"Não foi possível ligar ao servidor em {base_url}: {error}", file=sys.stderr)
        return 1
    run_console(client)
    return 0


if __name__ == "__main__":
    sys.exit(main())
