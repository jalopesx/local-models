import json
from openai import OpenAI

# Ligação ao servidor local na porta 8987
client = OpenAI(
    base_url="http://localhost:8987/v1",
    api_key="local-key",  # Necessário pelo SDK, mesmo sem autenticação local
)

MODEL_NAME = "Qwen/Qwen3-14B-AWQ"  # Substitui pelo ID exato devolvido em /v1/models

# Exemplo de ferramenta (tool) opcional
tools = [
    {
        "type": "function",
        "function": {
            "name": "calcular_potencia",
            "description": "Calcula base elevada a um expoente inteiro.",
            "parameters": {
                "type": "object",
                "properties": {
                    "base": {"type": "number"},
                    "expoente": {"type": "integer"},
                },
                "required": ["base", "expoente"],
            },
        },
    }
]

def calcular_potencia(base: float, expoente: int) -> float:
    return base ** expoente

def perguntar(prompt: str, usar_tools: bool = False) -> str:
    messages = [
        {"role": "system", "content": "És um assistente técnico direto e preciso."},
        {"role": "user", "content": prompt},
    ]

    kwargs = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": 0.2,
    }
    if usar_tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    response = client.chat.completions.create(**kwargs)
    msg = response.choices[0].message

    # Se o modelo decidiu chamar uma ferramenta
    if msg.tool_calls:
        messages.append(msg)
        for tool_call in msg.tool_calls:
            if tool_call.function.name == "calcular_potencia":
                args = json.loads(tool_call.function.arguments)
                resultado = calcular_potencia(args["base"], args["expoente"])
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps({"resultado": resultado}),
                })

        segunda_resposta = client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            temperature=0.2,
        )
        return segunda_resposta.choices[0].message.content or ""

    return msg.content or ""

if __name__ == "__main__":
    print("--- Chat simples ---")
    print(perguntar("Explica em 3 linhas o que é o prefix caching no vLLM."))

    print("\n--- Teste com tool calling ---")
    print(perguntar("Quanto é 2 elevado a 10?", usar_tools=True))