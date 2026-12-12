package org.jalopesx.web.chat;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.TreeMap;
import java.util.function.Consumer;

import org.jalopesx.web.config.LocalModelsProperties;
import org.springframework.stereotype.Component;

import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/** Streaming client of the llm-server (/v1/chat/completions). Reasoning text (Qwen3 thinking) is not shown to the user. */
@Component
public class LlmClient implements LlmGateway {

    private final URI _endpoint;
    private final LocalModelsProperties.Llm _settings;
    private final JsonMapper _json;
    private final HttpClient _http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).proxy(HttpClient.Builder.NO_PROXY)
            .version(HttpClient.Version.HTTP_1_1).build();

    public LlmClient(LocalModelsProperties properties, JsonMapper json) {
        _settings = properties.llm();
        _endpoint = URI.create(_settings.url().replaceAll("/+$", "") + "/chat/completions");
        _json = json;
    }

    @Override
    public LlmAnswer chat(ArrayNode messages, ArrayNode tools, Consumer<String> onText) {
        ObjectNode body = _json.createObjectNode();
        body.put("model", _settings.model());
        body.put("temperature", _settings.temperature());
        body.put("stream", true);
        body.set("messages", messages);
        if (tools != null && !tools.isEmpty()) {
            body.set("tools", tools);
            body.put("tool_choice", "auto");
        }
        body.putObject("chat_template_kwargs").put("enable_thinking", _settings.enableThinking());
        HttpRequest request = HttpRequest.newBuilder(_endpoint)
                .timeout(Duration.ofSeconds(_settings.timeoutSeconds()))
                .header("Content-Type", "application/json")
                .header("Accept", "text/event-stream")
                .POST(HttpRequest.BodyPublishers.ofString(_json.writeValueAsString(body)))
                .build();
        try {
            HttpResponse<java.io.InputStream> response = _http.send(request, HttpResponse.BodyHandlers.ofInputStream());
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(response.body(), StandardCharsets.UTF_8))) {
                if (response.statusCode() != 200) {
                    throw new LlmException("the llm-server answered HTTP " + response.statusCode() + ": " + String.join("\n", reader.lines().toList()));
                }
                return read(reader, onText);
            }
        } catch (IOException e) {
            throw new LlmException("the llm-server cannot be reached: " + e.getMessage());
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new LlmException("interrupted");
        }
    }

    /** Reads the SSE stream: text deltas go to onText; tool-call deltas are joined by index. */
    LlmAnswer read(BufferedReader reader, Consumer<String> onText) throws IOException {
        StringBuilder content = new StringBuilder();
        TreeMap<Integer, String[]> calls = new TreeMap<>(); // index -> id, name, arguments
        String line;
        while ((line = reader.readLine()) != null) {
            if (!line.startsWith("data:")) {
                continue;
            }
            String data = line.substring(5).trim();
            if (data.equals("[DONE]")) {
                break;
            }
            JsonNode chunk = _json.readTree(data);
            if (chunk.has("error")) {
                throw new LlmException("llm-server error: " + chunk.path("error").path("message").asString(chunk.path("error").toString()));
            }
            for (JsonNode choice : chunk.path("choices")) {
                JsonNode delta = choice.path("delta");
                String text = delta.path("content").asString(null);
                if (text != null && !text.isEmpty()) {
                    content.append(text);
                    if (onText != null) {
                        onText.accept(text);
                    }
                }
                for (JsonNode call : delta.path("tool_calls")) {
                    String[] parts = calls.computeIfAbsent(call.path("index").asInt(calls.size()), i -> new String[]{null, "", ""});
                    if (call.hasNonNull("id")) {
                        parts[0] = call.path("id").asString();
                    }
                    JsonNode function = call.path("function");
                    if (function.hasNonNull("name")) {
                        parts[1] += function.path("name").asString();
                    }
                    if (function.hasNonNull("arguments")) {
                        parts[2] += function.path("arguments").asString();
                    }
                }
            }
        }
        List<ToolCall> toolCalls = new ArrayList<>();
        calls.forEach((index, parts) -> toolCalls.add(new ToolCall(parts[0] == null ? "call_" + index : parts[0], parts[1], parts[2].isBlank() ? "{}" : parts[2])));
        return new LlmAnswer(content.toString(), toolCalls);
    }

    public static class LlmException extends RuntimeException {
        public LlmException(String message) {
            super(message);
        }
    }
}
