package org.jalopesx.web.chat;

import java.util.List;

import tools.jackson.databind.JsonNode;

/** The MCP endpoint of the mcp-server, called with the user's access token. */
public interface McpGateway {

    List<McpTool> listTools(String accessToken);

    ToolResult callTool(String accessToken, String name, JsonNode arguments);

    /** A tool from tools/list. readOnly is the readOnlyHint annotation (false when absent, as in the MCP specification). */
    record McpTool(String name, String description, JsonNode inputSchema, boolean readOnly) {
    }

    /** Text content of a tools/call answer; error is the isError flag. */
    record ToolResult(String text, boolean error) {
    }
}
