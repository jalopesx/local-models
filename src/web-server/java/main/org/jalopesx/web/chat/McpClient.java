package org.jalopesx.web.chat;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicLong;

import org.jalopesx.web.config.LocalModelsProperties;
import org.springframework.stereotype.Component;

import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ObjectNode;

/**
 * MCP client of the mcp-server: JSON-RPC 2.0 over streamable HTTP (stateless server, so no session is kept). Every request carries the
 * user's access token. Answers can be JSON or a Server-Sent Events stream.
 */
@Component
public class McpClient implements McpGateway {

    private final URI _endpoint;
    private final HttpClient _http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).proxy(HttpClient.Builder.NO_PROXY).build();
    private final JsonMapper _json;
    private final AtomicLong _ids = new AtomicLong();

    public McpClient(LocalModelsProperties properties, JsonMapper json) {
        _endpoint = URI.create(properties.mcp().url().replaceAll("/+$", "") + "/mcp/");
        _json = json;
    }

    @Override
    public List<McpTool> listTools(String accessToken) {
        JsonNode result = request(accessToken, "tools/list", _json.createObjectNode());
        List<McpTool> tools = new ArrayList<>();
        for (JsonNode tool : result.path("tools")) {
            boolean readOnly = tool.path("annotations").path("readOnlyHint").asBoolean(false);
            tools.add(new McpTool(tool.path("name").asString(), tool.path("description").asString(""), tool.path("inputSchema"), readOnly));
        }
        return tools;
    }

    @Override
    public ToolResult callTool(String accessToken, String name, JsonNode arguments) {
        ObjectNode params = _json.createObjectNode();
        params.put("name", name);
        params.set("arguments", arguments == null ? _json.createObjectNode() : arguments);
        JsonNode result = request(accessToken, "tools/call", params);
        StringBuilder text = new StringBuilder();
        for (JsonNode content : result.path("content")) {
            if ("text".equals(content.path("type").asString())) {
                text.append(content.path("text").asString());
            }
        }
        return new ToolResult(text.toString(), result.path("isError").asBoolean(false));
    }

    private JsonNode request(String accessToken, String method, ObjectNode params) {
        ObjectNode body = _json.createObjectNode();
        body.put("jsonrpc", "2.0");
        body.put("id", _ids.incrementAndGet());
        body.put("method", method);
        body.set("params", params);
        HttpRequest request = HttpRequest.newBuilder(_endpoint)
                .timeout(Duration.ofSeconds(180))
                .header("Authorization", "Bearer " + accessToken)
                .header("Content-Type", "application/json")
                .header("Accept", "application/json, text/event-stream")
                .POST(HttpRequest.BodyPublishers.ofString(_json.writeValueAsString(body)))
                .build();
        HttpResponse<String> response;
        try {
            response = _http.send(request, HttpResponse.BodyHandlers.ofString());
        } catch (IOException e) {
            throw new McpException("the mcp-server cannot be reached: " + e.getMessage(), e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new McpException("interrupted", e);
        }
        if (response.statusCode() != 200) {
            throw new McpException("the mcp-server answered HTTP " + response.statusCode() + ": " + response.body(), null);
        }
        JsonNode message = parse(response.headers().firstValue("Content-Type").orElse(""), response.body());
        if (message.has("error")) {
            throw new McpException("MCP error: " + message.path("error").path("message").asString(), null);
        }
        return message.path("result");
    }

    /** A JSON answer, or the last JSON-RPC message of an SSE stream. */
    JsonNode parse(String contentType, String body) {
        if (!contentType.startsWith("text/event-stream")) {
            return _json.readTree(body);
        }
        JsonNode last = null;
        for (String line : body.split("\r?\n")) {
            if (line.startsWith("data:")) {
                JsonNode node = _json.readTree(line.substring(5).trim());
                if (node.has("result") || node.has("error")) {
                    last = node;
                }
            }
        }
        if (last == null) {
            throw new McpException("empty answer from the mcp-server", null);
        }
        return last;
    }

    public static class McpException extends RuntimeException {
        public McpException(String message, Throwable cause) {
            super(message, cause);
        }
    }
}
