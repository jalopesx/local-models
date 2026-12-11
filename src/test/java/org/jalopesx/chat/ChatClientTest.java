package org.jalopesx.chat;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.io.PrintStream;
import java.io.StringReader;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

/** Tests ChatClient and ChatApp against a fake OpenAI-compatible server. */
public class ChatClientTest {

    private static final ObjectMapper MAPPER = new ObjectMapper();

    private HttpServer _server;
    private String _baseUrl;
    private final List<JsonNode> _requests = new ArrayList<>();
    private volatile boolean _failChat;

    @BeforeEach
    public void startServer() throws IOException {
        _server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        _server.createContext("/v1/models", exchange -> respond(exchange, 200, "application/json", "{\"object\":\"list\",\"data\":[{\"id\":\"fake/model-1\"}]}"));
        _server.createContext("/v1/chat/completions", exchange -> {
            _requests.add(MAPPER.readTree(exchange.getRequestBody()));
            if (_failChat) {
                respond(exchange, 500, "text/plain", "boom");
                return;
            }
            String sse = """
                    data: {"choices":[{"delta":{"role":"assistant"}}]}

                    data: {"choices":[{"delta":{"reasoning_content":"thinking..."}}]}

                    data: {"choices":[{"delta":{"content":"\\n\\n"}}]}

                    data: {"choices":[{"delta":{"content":"Olá"}}]}

                    data: {"choices":[{"delta":{"content":", mundo!"}}]}

                    data: [DONE]

                    """;
            respond(exchange, 200, "text/event-stream", sse);
        });
        _server.start();
        _baseUrl = "http://127.0.0.1:" + _server.getAddress().getPort() + "/v1";
    }

    @AfterEach
    public void stopServer() {
        _server.stop(0);
    }

    @Test
    public void detectsModelFromServer() throws Exception {
        ChatClient client = new ChatClient(_baseUrl, null, "sys", 0.2);
        assertEquals("fake/model-1", client.getModel());
    }

    @Test
    public void sendStreamsTokensAndKeepsHistory() throws Exception {
        ChatClient client = new ChatClient(_baseUrl, null, "sys", 0.2);
        List<String> tokens = new ArrayList<>();
        assertEquals("Olá, mundo!", client.send("Olá?", tokens::add));
        assertEquals(List.of("Olá", ", mundo!"), tokens);

        client.send("Outra vez", null);
        JsonNode sent = _requests.getLast();
        assertTrue(sent.path("stream").asBoolean());
        assertEquals("fake/model-1", sent.path("model").asText());
        List<String> roles = new ArrayList<>();
        sent.path("messages").forEach(m -> roles.add(m.path("role").asText()));
        assertEquals(List.of("system", "user", "assistant", "user"), roles);
        assertEquals(5, client.getHistory().size());
    }

    @Test
    public void resetKeepsOnlySystemPrompt() throws Exception {
        ChatClient client = new ChatClient(_baseUrl, "x", "sys", 0.2);
        client.send("Olá", null);
        client.reset();
        assertEquals(1, client.getHistory().size());
        assertEquals("system", client.getHistory().getFirst().get("role"));
    }

    @Test
    public void serverErrorRaisesAndRollsBackHistory() throws Exception {
        ChatClient client = new ChatClient(_baseUrl, "x", "sys", 0.2);
        _failChat = true;
        try {
            client.send("Olá", null);
            fail("Expected ChatClientException");
        } catch (ChatClientException e) {
            assertTrue(e.getMessage().contains("500"));
        }
        assertEquals(1, client.getHistory().size());
    }

    @Test
    public void unreachableServerRaises() {
        assertThrows(ChatClientException.class, () -> new ChatClient("http://127.0.0.1:1/v1", null, "sys", 0.2));
    }

    @Test
    public void consoleHandlesCommandsAndChat() throws Exception {
        ChatClient client = new ChatClient(_baseUrl, null, "sys", 0.2);
        String output = runConsole(client, "/modelo\n\nOlá\n/limpar\n/sair\n");
        assertTrue(output.contains("Modelo: fake/model-1"));
        assertTrue(output.contains("Olá, mundo!"));
        assertTrue(output.contains("Conversa reiniciada."));
        assertTrue(output.strip().endsWith("Até logo!"));
        assertEquals(1, _requests.size());
    }

    @Test
    public void consoleEndsOnEndOfInput() throws Exception {
        ChatClient client = new ChatClient(_baseUrl, "x", "sys", 0.2);
        assertTrue(runConsole(client, "").contains("Até logo!"));
    }

    @Test
    public void terminalCharsetFollowsStdoutEncodingWhenNoConsole() {
        assertEquals(java.nio.charset.Charset.forName("IBM850"), ChatApp.terminalCharset(null, "Cp850"));
        assertEquals(StandardCharsets.UTF_8, ChatApp.terminalCharset(null, null));
        assertEquals(StandardCharsets.UTF_8, ChatApp.terminalCharset(null, "no-such-charset"));
    }

    private static String runConsole(ChatClient client, String input) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        PrintStream out = new PrintStream(bytes, true, StandardCharsets.UTF_8);
        new ChatApp(client, new BufferedReader(new StringReader(input)), out).run();
        return bytes.toString(StandardCharsets.UTF_8);
    }

    private static void respond(HttpExchange exchange, int status, String contentType, String body) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", contentType);
        exchange.sendResponseHeaders(status, bytes.length);
        try (OutputStream os = exchange.getResponseBody()) {
            os.write(bytes);
        }
    }
}
