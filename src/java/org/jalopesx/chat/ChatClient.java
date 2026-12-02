package org.jalopesx.chat;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import java.util.logging.Logger;
import java.util.stream.Stream;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

/**
 * Minimal client for an OpenAI-compatible /v1 API (e.g. vLLM) that keeps the conversation history and streams answers.
 */
public class ChatClient {

    public static final String DEFAULT_SYSTEM_PROMPT = "És um assistente útil. Responde sempre em português de Portugal.";
    public static final double DEFAULT_TEMPERATURE = 0.7;

    private static final Logger LOGGER = Logger.getLogger(ChatClient.class.getName());
    private static final ObjectMapper MAPPER = new ObjectMapper();
    private static final Duration REQUEST_TIMEOUT = Duration.ofMinutes(5);

    private final String _baseUrl;
    private final String _systemPrompt;
    private final double _temperature;
    private final HttpClient _httpClient;
    private final List<Map<String, String>> _history = new ArrayList<>();
    private final String _model;

    /**
     * @param baseUrl server base url, e.g. http://localhost:8987/v1
     * @param model model id, or null to use the first model loaded on the server
     */
    public ChatClient(String baseUrl, String model, String systemPrompt, double temperature) throws ChatClientException {
        _baseUrl = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        _systemPrompt = systemPrompt;
        _temperature = temperature;
        _httpClient = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(10)).build();
        _model = (model == null || model.isBlank()) ? detectModel() : model;
        reset();
    }

    public String getModel() {
        return _model;
    }

    public List<Map<String, String>> getHistory() {
        return Collections.unmodifiableList(_history);
    }

    /** Clears the conversation, keeping only the system prompt. */
    public void reset() {
        _history.clear();
        if (_systemPrompt != null && !_systemPrompt.isBlank()) {
            _history.add(message("system", _systemPrompt));
        }
    }

    /** Returns the id of the first model loaded on the server. */
    public String detectModel() throws ChatClientException {
        HttpRequest request = baseRequest("/models").GET().build();
        HttpResponse<String> response = execute(request, HttpResponse.BodyHandlers.ofString());
        checkStatus(response.statusCode(), response.body());
        try {
            JsonNode models = MAPPER.readTree(response.body()).path("data");
            if (!models.isArray() || models.isEmpty()) {
                throw new ChatClientException("The server has no model loaded");
            }
            return models.get(0).path("id").asText();
        } catch (IOException e) {
            throw new ChatClientException("Invalid /models response: " + e.getMessage(), e);
        }
    }

    /**
     * Sends a user message with streaming and returns the full answer, which is added to the history. On failure the
     * history is left unchanged.
     */
    public String send(String userMessage, Consumer<String> onToken) throws ChatClientException {
        _history.add(message("user", userMessage));
        try {
            String answer = streamAnswer(onToken);
            _history.add(message("assistant", answer));
            return answer;
        } catch (ChatClientException | RuntimeException e) {
            _history.removeLast();
            throw e;
        }
    }

    private String streamAnswer(Consumer<String> onToken) throws ChatClientException {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("model", _model);
        payload.put("messages", _history);
        payload.put("temperature", _temperature);
        payload.put("stream", true);
        String body;
        try {
            body = MAPPER.writeValueAsString(payload);
        } catch (IOException e) {
            throw new ChatClientException("Cannot serialize request: " + e.getMessage(), e);
        }
        HttpRequest request = baseRequest("/chat/completions").header("Content-Type", "application/json").POST(HttpRequest.BodyPublishers.ofString(body)).build();
        HttpResponse<Stream<String>> response = execute(request, HttpResponse.BodyHandlers.ofLines());
        try (Stream<String> lines = response.body()) {
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                checkStatus(response.statusCode(), String.join("\n", lines.toList()));
            }
            StringBuilder answer = new StringBuilder();
            Iterator<String> iterator = lines.iterator();
            while (iterator.hasNext()) {
                String line = iterator.next().strip();
                if (!line.startsWith("data:")) {
                    continue;
                }
                String data = line.substring("data:".length()).strip();
                if (data.equals("[DONE]")) {
                    break;
                }
                for (JsonNode choice : MAPPER.readTree(data).path("choices")) {
                    JsonNode content = choice.path("delta").path("content");
                    // Leading blank lines (left by some reasoning models) are skipped
                    String token = content.isTextual() ? content.asText() : "";
                    if (answer.isEmpty()) {
                        token = token.stripLeading();
                    }
                    if (!token.isEmpty()) {
                        answer.append(token);
                        if (onToken != null) {
                            onToken.accept(token);
                        }
                    }
                }
            }
            return answer.toString();
        } catch (IOException | java.io.UncheckedIOException e) {
            throw new ChatClientException("Error reading the answer: " + e.getMessage(), e);
        }
    }

    private HttpRequest.Builder baseRequest(String path) {
        return HttpRequest.newBuilder().uri(URI.create(_baseUrl + path)).header("Authorization", "Bearer local-key").timeout(REQUEST_TIMEOUT);
    }

    private <T> HttpResponse<T> execute(HttpRequest request, HttpResponse.BodyHandler<T> handler) throws ChatClientException {
        try {
            return _httpClient.send(request, handler);
        } catch (IOException e) {
            LOGGER.warning("Cannot reach " + _baseUrl + ": " + e);
            throw new ChatClientException("Cannot reach " + _baseUrl + ": " + e, e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new ChatClientException("Request interrupted", e);
        }
    }

    private void checkStatus(int status, String body) throws ChatClientException {
        if (status < 200 || status >= 300) {
            LOGGER.warning("HTTP " + status + ": " + body);
            throw new ChatClientException("HTTP " + status + ": " + body);
        }
    }

    private static Map<String, String> message(String role, String content) {
        Map<String, String> message = new LinkedHashMap<>();
        message.put("role", role);
        message.put("content", content);
        return message;
    }
}
