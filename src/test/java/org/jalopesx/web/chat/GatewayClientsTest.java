package org.jalopesx.web.chat;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

import org.jalopesx.web.chat.LlmGateway.LlmAnswer;
import org.jalopesx.web.chat.McpGateway.McpTool;
import org.jalopesx.web.config.LocalModelsProperties;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import tools.jackson.databind.JsonNode;

/** LlmClient and McpClient against small fake HTTP servers. */
class GatewayClientsTest {

    private HttpServer _server;
    private String _base;
    private final List<JsonNode> _bodies = new ArrayList<>();
    private final List<String> _authorizations = new ArrayList<>();
    private final List<String> _protocols = new ArrayList<>();
    private volatile String _contentType = "text/event-stream";
    private volatile String _response = "";
    private volatile int _status = 200;

    @BeforeEach
    void start() throws IOException {
        _server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        _server.createContext("/", this::handle);
        _server.start();
        _base = "http://127.0.0.1:" + _server.getAddress().getPort();
    }

    @AfterEach
    void stop() {
        _server.stop(0);
    }

    private void handle(HttpExchange exchange) throws IOException {
        _bodies.add(ChatFakes.JSON.readTree(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8)));
        _authorizations.add(exchange.getRequestHeaders().getFirst("Authorization"));
        _protocols.add(exchange.getProtocol());
        byte[] bytes = _response.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().add("Content-Type", _contentType);
        exchange.sendResponseHeaders(_status, bytes.length);
        try (OutputStream out = exchange.getResponseBody()) {
            out.write(bytes);
        }
    }

    private LocalModelsProperties settings() {
        return new LocalModelsProperties(null, new LocalModelsProperties.Llm(_base + "/v1", "Qwen/Qwen3-14B-AWQ", 0.3, 30, false), new LocalModelsProperties.Mcp(_base, 5),
                null, null, null, null);
    }

    @Test
    void llmStreamsTextAndJoinsToolCallDeltas() {
        _response = """
                data: {"choices":[{"delta":{"role":"assistant","content":""}}]}

                data: {"choices":[{"delta":{"content":"Let me "}}]}

                data: {"choices":[{"delta":{"content":"check."}}]}

                data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_1","type":"function","function":{"name":"search_","arguments":""}}]}}]}

                data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"name":"knowledge","arguments":"{\\"query\\":"}}]}}]}

                data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"\\"x\\"}"}}]}}]}

                data: {"choices":[{"delta":{"tool_calls":[{"index":1,"id":"call_2","function":{"name":"list_themes","arguments":"{}"}}]}}]}

                data: [DONE]

                """;
        LlmClient client = new LlmClient(settings(), ChatFakes.JSON);
        List<String> tokens = new ArrayList<>();
        LlmAnswer answer = client.chat(ChatFakes.JSON.createArrayNode(), ChatFakes.JSON.createArrayNode().add(ChatFakes.JSON.createObjectNode()), tokens::add);

        assertEquals("Let me check.", answer.content());
        assertEquals(List.of("Let me ", "check."), tokens);
        assertEquals(2, answer.toolCalls().size());
        assertEquals("search_knowledge", answer.toolCalls().get(0).name());
        assertEquals("{\"query\":\"x\"}", answer.toolCalls().get(0).arguments());
        assertEquals("call_2", answer.toolCalls().get(1).id());
        JsonNode request = _bodies.getFirst();
        assertEquals("Qwen/Qwen3-14B-AWQ", request.path("model").asString());
        assertTrue(request.path("stream").asBoolean());
        assertFalse(request.path("chat_template_kwargs").path("enable_thinking").asBoolean(true));
        assertEquals("auto", request.path("tool_choice").asString());
        assertEquals("HTTP/1.1", _protocols.getFirst(), "vLLM does not accept a clear-text HTTP/2 upgrade");
    }

    @Test
    void llmErrorsAreReported() {
        _status = 400;
        _contentType = "application/json";
        _response = "{\"error\":\"too long\"}";
        LlmClient client = new LlmClient(settings(), ChatFakes.JSON);
        LlmClient.LlmException e = assertThrows(LlmClient.LlmException.class, () -> client.chat(ChatFakes.JSON.createArrayNode(), null, t -> {
        }));
        assertTrue(e.getMessage().contains("400"));
        assertTrue(_bodies.getFirst().path("tools").isMissingNode(), "no tools when none are offered");
    }

    @Test
    void mcpListsToolsWithTheUserToken() {
        _contentType = "application/json";
        _response = """
                {"jsonrpc":"2.0","id":1,"result":{"tools":[
                 {"name":"search_knowledge","description":"Search","inputSchema":{"type":"object"},"annotations":{"readOnlyHint":true}},
                 {"name":"write_file","description":"Write","inputSchema":{"type":"object"},"annotations":{"readOnlyHint":false}},
                 {"name":"no_annotations","description":"?","inputSchema":{"type":"object"}}]}}""";
        McpClient client = new McpClient(settings(), ChatFakes.JSON);
        List<McpTool> tools = client.listTools("abc");

        assertEquals(3, tools.size());
        assertTrue(tools.get(0).readOnly());
        assertFalse(tools.get(1).readOnly());
        assertFalse(tools.get(2).readOnly(), "without readOnlyHint a tool is treated as changing something");
        assertEquals("Bearer abc", _authorizations.getFirst());
        assertEquals("tools/list", _bodies.getFirst().path("method").asString());
    }

    @Test
    void mcpCallsAToolAndReadsAnEventStreamAnswer() {
        _response = "event: message\ndata: {\"jsonrpc\":\"2.0\",\"id\":1,\"result\":{\"content\":[{\"type\":\"text\",\"text\":\"{\\\"ok\\\":1}\"}],\"isError\":false}}\n\n";
        McpClient client = new McpClient(settings(), ChatFakes.JSON);
        McpGateway.ToolResult result = client.callTool("abc", "list_themes", ChatFakes.JSON.createObjectNode());

        assertEquals("{\"ok\":1}", result.text());
        assertFalse(result.error());
        assertEquals("list_themes", _bodies.getFirst().path("params").path("name").asString());
    }

    @Test
    void mcpRefusalIsAnError() {
        _status = 401;
        _contentType = "application/json";
        _response = "{\"error\":\"invalid token\"}";
        McpClient client = new McpClient(settings(), ChatFakes.JSON);
        assertThrows(McpClient.McpException.class, () -> client.listTools("bad"));
    }
}
