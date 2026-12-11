package org.jalopesx.spike;

import java.net.http.HttpRequest;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

import io.kubernetes.client.openapi.ApiClient;
import io.modelcontextprotocol.client.McpClient;
import io.modelcontextprotocol.client.McpSyncClient;
import io.modelcontextprotocol.client.transport.HttpClientStreamableHttpTransport;
import io.modelcontextprotocol.spec.McpSchema;

@RestController
public class SpikeController {

    private final JdbcTemplate _jdbc;
    private final String _mcpUrl;
    private final String _mcpToken;

    public SpikeController(JdbcTemplate jdbc, @Value("${spike.mcp.url}") String mcpUrl, @Value("${spike.mcp.token}") String mcpToken) {
        _jdbc = jdbc;
        _mcpUrl = mcpUrl;
        _mcpToken = mcpToken;
    }

    @GetMapping("/api/me")
    public Map<String, Object> me(Authentication authentication) {
        return Map.of("name", authentication.getName(), "authorities", authentication.getAuthorities().stream().map(Object::toString).sorted().toList());
    }

    @GetMapping("/api/admin/ping")
    public Map<String, Object> adminPing() {
        return Map.of("admin", "ok");
    }

    @GetMapping("/api/db")
    public Map<String, Object> db() {
        Integer rows = _jdbc.queryForObject("select count(*) from spike_conversations", Integer.class);
        String version = _jdbc.queryForObject("select version from flyway_schema_history order by installed_rank desc limit 1", String.class);
        return Map.of("flywayVersion", version, "rows", rows);
    }

    @GetMapping("/api/mcp")
    public Map<String, Object> mcp() {
        HttpClientStreamableHttpTransport transport = HttpClientStreamableHttpTransport.builder(_mcpUrl).endpoint("/mcp/").requestBuilder(HttpRequest.newBuilder().header("Authorization", "Bearer " + _mcpToken)).build();
        try (McpSyncClient client = McpClient.sync(transport).requestTimeout(Duration.ofSeconds(10)).build()) {
            client.initialize();
            Map<String, Object> result = new LinkedHashMap<>();
            List<Map<String, Object>> tools = client.listTools().tools().stream().map(tool -> Map.<String, Object>of("name", tool.name(), "readOnlyHint", String.valueOf(tool.annotations() == null ? null : tool.annotations().readOnlyHint()))).toList();
            result.put("tools", tools);
            McpSchema.CallToolResult call = client.callTool(new McpSchema.CallToolRequest("search_knowledge", Map.of("query", "allowance")));
            result.put("callIsError", String.valueOf(call.isError()));
            result.put("callContent", call.content().toString());
            return result;
        }
    }

    @GetMapping("/api/k8s")
    public Map<String, Object> k8s() {
        ApiClient client = new ApiClient();
        return Map.of("basePath", client.getBasePath(), "clientClass", client.getClass().getName());
    }
}
