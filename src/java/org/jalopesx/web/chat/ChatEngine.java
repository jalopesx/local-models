package org.jalopesx.web.chat;

import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import org.jalopesx.web.audit.AuditService;
import org.jalopesx.web.chat.ChatStore.Message;
import org.jalopesx.web.chat.ChatStore.Pending;
import org.jalopesx.web.chat.ChatStore.Source;
import org.jalopesx.web.chat.LlmGateway.LlmAnswer;
import org.jalopesx.web.chat.LlmGateway.ToolCall;
import org.jalopesx.web.chat.McpGateway.McpTool;
import org.jalopesx.web.chat.McpGateway.ToolResult;
import org.jalopesx.web.config.LocalModelsProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/**
 * The chat orchestration: the web-server calls the llm-server, executes the returned tool calls on the mcp-server and sends their results
 * back, for at most max-tool-rounds rounds. A tool that changes something (readOnlyHint false) is not executed: the turn is saved as a
 * pending confirmation and continues when the user answers. read_url only opens addresses written by the user in the conversation.
 */
@Service
public class ChatEngine {

    static final String READ_URL = "read_url";
    static final String SEARCH_KNOWLEDGE = "search_knowledge";
    private static final Logger LOG = LoggerFactory.getLogger(ChatEngine.class);
    private static final int MAX_TOOL_RESULT_CHARS = 12_000;
    private static final int MAX_STORED_TOOL_CHARS = 4_000;
    private static final int MAX_EXCERPT_CHARS = 600;

    private final LlmGateway _llm;
    private final McpGateway _mcp;
    private final ChatStore _store;
    private final AuditService _audit;
    private final JsonMapper _json;
    private final SystemPrompt _systemPrompt;
    private final LocalModelsProperties _settings;

    public ChatEngine(LlmGateway llm, McpGateway mcp, ChatStore store, AuditService audit, JsonMapper json, SystemPrompt systemPrompt,
            LocalModelsProperties settings) {
        _llm = llm;
        _mcp = mcp;
        _store = store;
        _audit = audit;
        _json = json;
        _systemPrompt = systemPrompt;
        _settings = settings;
    }

    /** A new user message: saved, then answered (streamed to events). */
    public void send(ChatUser user, long conversationId, String text, ChatEvents events) {
        List<Message> earlier = _store.messages(conversationId);
        _store.addMessage(conversationId, "user", text, null);
        _audit.record(user.name(), user.profile(), "chat message", "conversation " + conversationId, "ok", user.clientIp());
        Turn turn = new Turn();
        turn.messages = history(earlier, text);
        run(user, conversationId, turn, events);
    }

    /** The user's answer to a pending confirmation: the tool is executed (approved) or not, and the turn continues. */
    public void answer(ChatUser user, Pending pending, boolean approved, ChatEvents events) {
        Turn turn = Turn.fromJson(_json, pending.state());
        ToolCall call = turn.calls.get(turn.index);
        String result;
        if (approved) {
            _audit.record(user.name(), user.profile(), "confirm " + call.name(), describe(call), "approved", user.clientIp());
            events.send("tool", Map.of("name", call.name(), "status", "approved"));
            result = execute(user, pending.conversationId(), turn, call, events);
        } else {
            _audit.record(user.name(), user.profile(), "confirm " + call.name(), describe(call), "rejected", user.clientIp());
            events.send("tool", Map.of("name", call.name(), "status", "rejected"));
            result = "The user rejected this " + call.name() + " request. Nothing was changed. Do not try again unless the user asks.";
            _store.addMessage(pending.conversationId(), "tool", "rejected by the user: " + describe(call), call.name());
        }
        addToolMessage(turn, call, result);
        turn.index++;
        run(user, pending.conversationId(), turn, events);
    }

    /** Returns the stored arguments only when they are an object and match the tool call that will be executed. */
    JsonNode confirmationArguments(Pending pending) {
        JsonNode stored = parseArguments(pending.arguments());
        if (stored == null || !stored.isObject()) {
            throw new IllegalArgumentException("the stored arguments are not a JSON object");
        }
        Turn turn = Turn.fromJson(_json, pending.state());
        if (turn.index < 0 || turn.index >= turn.calls.size()) {
            throw new IllegalArgumentException("the stored turn has no matching tool call");
        }
        ToolCall call = turn.calls.get(turn.index);
        JsonNode executable = parseArguments(call.arguments());
        if (executable == null || !executable.isObject() || !stored.equals(executable) || !pending.toolName().equals(call.name())) {
            throw new IllegalArgumentException("the stored arguments do not match the tool call");
        }
        return stored;
    }

    /** Runs the loop until a final answer, a confirmation request or an error. */
    private void run(ChatUser user, long conversationId, Turn turn, ChatEvents events) {
        try {
            List<McpTool> tools = _mcp.listTools(user.accessToken().get());
            Map<String, McpTool> byName = new HashMap<>();
            tools.forEach(tool -> byName.put(tool.name(), tool));
            ArrayNode toolDefinitions = toolDefinitions(tools);
            int maxRounds = _settings.mcp().maxToolRounds();
            while (true) {
                if (!runCalls(user, conversationId, turn, byName, events)) {
                    return; // waiting for the user's confirmation
                }
                boolean allowTools = turn.round < maxRounds;
                LlmAnswer answer = _llm.chat(turn.messages, allowTools ? toolDefinitions : null, text -> events.send("token", Map.of("text", text)));
                if (answer.toolCalls().isEmpty() || !allowTools) {
                    finish(conversationId, turn, answer.content(), events);
                    return;
                }
                turn.round++;
                ObjectNode assistant = turn.messages.addObject();
                assistant.put("role", "assistant");
                assistant.put("content", answer.content() == null ? "" : answer.content());
                ArrayNode calls = assistant.putArray("tool_calls");
                for (ToolCall call : answer.toolCalls()) {
                    ObjectNode node = calls.addObject();
                    node.put("id", call.id());
                    node.put("type", "function");
                    node.putObject("function").put("name", call.name()).put("arguments", call.arguments());
                }
                turn.calls = new ArrayList<>(answer.toolCalls());
                turn.index = 0;
            }
        } catch (LlmClient.LlmException e) {
            LOG.warn("chat failed in conversation {}: {}", conversationId, e.getMessage());
            _audit.record(user.name(), user.profile(), "chat answer", "conversation " + conversationId, "failed: " + e.getMessage(), user.clientIp());
            events.send("error", Map.of("code", "llm_unavailable", "message", "The model is not available right now. Your message was saved; try again in a few minutes."));
        } catch (McpClient.McpException e) {
            LOG.warn("chat failed in conversation {}: {}", conversationId, e.getMessage());
            _audit.record(user.name(), user.profile(), "chat answer", "conversation " + conversationId, "failed: " + e.getMessage(), user.clientIp());
            events.send("error", Map.of("code", "tools_unavailable", "message", "The tool server is not available right now. Your message was saved; try again in a few minutes."));
        }
    }

    /** Executes the remaining tool calls of the turn; false when one waits for the user's confirmation. */
    private boolean runCalls(ChatUser user, long conversationId, Turn turn, Map<String, McpTool> tools, ChatEvents events) {
        while (turn.index < turn.calls.size()) {
            ToolCall call = turn.calls.get(turn.index);
            McpTool tool = tools.get(call.name());
            String result;
            if (tool == null) {
                result = "Error: there is no tool named " + call.name() + ".";
            } else if (!tool.readOnly()) {
                askConfirmation(user, conversationId, turn, call, events);
                return false;
            } else {
                result = execute(user, conversationId, turn, call, events);
            }
            addToolMessage(turn, call, result);
            turn.index++;
        }
        return true;
    }

    private void askConfirmation(ChatUser user, long conversationId, Turn turn, ToolCall call, ChatEvents events) {
        UUID id = UUID.randomUUID();
        OffsetDateTime expiresAt = OffsetDateTime.now().plusMinutes(_settings.chat().confirmationTimeoutMinutes());
        JsonNode arguments = parseArguments(call.arguments());
        _store.savePending(id, conversationId, user.name(), call.name(), _json.writeValueAsString(arguments == null ? _json.createObjectNode() : arguments),
                turn.toJson(_json), expiresAt);
        _audit.record(user.name(), user.profile(), "confirmation requested", describe(call), "waiting", user.clientIp());
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("id", id.toString());
        data.put("tool", call.name());
        data.put("arguments", arguments == null ? Map.of() : arguments);
        data.put("expiresAt", expiresAt.toString());
        events.send("confirmation", data);
        events.send("done", Map.of("waiting", true));
    }

    /** One tool call on the mcp-server, with the read_url checks. Returns the text for the model. */
    private String execute(ChatUser user, long conversationId, Turn turn, ToolCall call, ChatEvents events) {
        JsonNode arguments = parseArguments(call.arguments());
        if (arguments == null || !arguments.isObject()) {
            return "Error: the arguments of " + call.name() + " are not a valid JSON object.";
        }
        if (READ_URL.equals(call.name())) {
            String url = arguments.path("url").asString("");
            Set<String> written = new java.util.LinkedHashSet<>();
            _store.userTexts(conversationId).forEach(text -> written.addAll(UrlGuard.addressesIn(text)));
            if (!UrlGuard.isAllowed(url, written)) {
                _audit.record(user.name(), user.profile(), "read_url blocked", url, "blocked: address not written by the user", user.clientIp());
                events.send("tool", Map.of("name", READ_URL, "status", "blocked", "url", url));
                _store.addMessage(conversationId, "tool", "blocked address (not written by the user): " + url, READ_URL);
                return "Blocked: " + url + " was not written by the user in this conversation. Only addresses that the user wrote can be read. "
                        + "Tell the user that you cannot open it.";
            }
            if (turn.pagesRead >= _settings.readUrl().maxPagesPerMessage()) {
                events.send("tool", Map.of("name", READ_URL, "status", "blocked", "url", url));
                return "Blocked: at most " + _settings.readUrl().maxPagesPerMessage() + " pages can be read for one message.";
            }
            turn.pagesRead++;
        }
        events.send("tool", Map.of("name", call.name(), "status", "started", "arguments", arguments));
        ToolResult result;
        try {
            result = _mcp.callTool(user.accessToken().get(), call.name(), arguments);
        } catch (McpClient.McpException e) {
            result = new ToolResult("Error: " + e.getMessage(), true);
        }
        events.send("tool", Map.of("name", call.name(), "status", result.error() ? "error" : "ok"));
        _store.addMessage(conversationId, "tool", shorten(describe(call) + "\n" + result.text(), MAX_STORED_TOOL_CHARS), call.name());
        if (!result.error()) {
            turn.sources.addAll(sources(call.name(), result.text()));
        }
        return shorten(result.text(), MAX_TOOL_RESULT_CHARS);
    }

    private void finish(long conversationId, Turn turn, String content, ChatEvents events) {
        String text = content == null || content.isBlank() ? "(no answer)" : content.strip();
        long messageId = _store.addMessage(conversationId, "assistant", text, null);
        List<Source> sources = distinct(turn.sources);
        _store.addSources(messageId, sources);
        events.send("message", Map.of("id", messageId, "content", text, "sources", sources));
        events.send("done", Map.of("waiting", false));
    }

    /** System prompt, the earlier user and assistant messages that fit in the history budget, and the new message. */
    ArrayNode history(List<Message> earlier, String text) {
        ArrayNode messages = _json.createArrayNode();
        messages.addObject().put("role", "system").put("content", _systemPrompt.text());
        int budgetChars = _settings.chat().historyTokenBudget() * 4;
        List<Message> kept = new ArrayList<>();
        int used = 0;
        for (int i = earlier.size() - 1; i >= 0; i--) {
            Message message = earlier.get(i);
            if (!"user".equals(message.role()) && !"assistant".equals(message.role())) {
                continue;
            }
            used += message.content().length();
            if (used > budgetChars) {
                break;
            }
            kept.addFirst(message);
        }
        // The history must start with a user message.
        while (!kept.isEmpty() && !"user".equals(kept.getFirst().role())) {
            kept.removeFirst();
        }
        for (Message message : kept) {
            messages.addObject().put("role", message.role()).put("content", message.content());
        }
        messages.addObject().put("role", "user").put("content", text);
        return messages;
    }

    /** OpenAI function definitions for vLLM, from the MCP tools/list answer. */
    ArrayNode toolDefinitions(List<McpTool> tools) {
        ArrayNode definitions = _json.createArrayNode();
        for (McpTool tool : tools) {
            ObjectNode function = definitions.addObject().put("type", "function").putObject("function");
            function.put("name", tool.name());
            function.put("description", tool.description());
            JsonNode schema = tool.inputSchema();
            function.set("parameters", schema == null || schema.isMissingNode() || schema.isNull() ? _json.createObjectNode().put("type", "object") : schema);
        }
        return definitions;
    }

    private List<Source> sources(String toolName, String text) {
        List<Source> sources = new ArrayList<>();
        JsonNode result;
        try {
            result = _json.readTree(text);
        } catch (JacksonException e) {
            return sources;
        }
        if (SEARCH_KNOWLEDGE.equals(toolName)) {
            for (JsonNode r : result.path("results")) {
                sources.add(new Source("knowledge", r.path("document").asString("document"), r.hasNonNull("document_id") ? r.path("document_id").asLong() : null,
                        null, r.path("theme").asString(null), r.hasNonNull("page") ? r.path("page").asInt() : null, r.path("section").asString(null),
                        r.hasNonNull("score") ? r.path("score").asDouble() : null, shorten(r.path("text").asString(""), MAX_EXCERPT_CHARS)));
            }
        } else if (READ_URL.equals(toolName) && result.hasNonNull("url")) {
            String url = result.path("final_url").asString(result.path("url").asString());
            String title = result.path("title").asString("");
            sources.add(new Source("web", title.isBlank() ? url : title, null, url, null, null, null, null, null));
        }
        return sources;
    }

    private static List<Source> distinct(List<Source> sources) {
        Map<String, Source> unique = new LinkedHashMap<>();
        for (Source s : sources) {
            unique.putIfAbsent(s.kind() + "|" + s.documentId() + "|" + s.url() + "|" + s.page() + "|" + s.section() + "|" + s.excerpt(), s);
        }
        return List.copyOf(unique.values());
    }

    private void addToolMessage(Turn turn, ToolCall call, String result) {
        turn.messages.addObject().put("role", "tool").put("tool_call_id", call.id()).put("content", result);
    }

    private JsonNode parseArguments(String arguments) {
        try {
            return _json.readTree(arguments == null || arguments.isBlank() ? "{}" : arguments);
        } catch (JacksonException e) {
            return null;
        }
    }

    private static String describe(ToolCall call) {
        return shorten(call.name() + " " + call.arguments(), 300);
    }

    static String shorten(String text, int max) {
        if (text == null || text.length() <= max) {
            return text;
        }
        return text.substring(0, max) + "\n[... cut: " + (text.length() - max) + " more characters]";
    }

    /** State of one turn; saved as JSON while a confirmation waits. */
    static final class Turn {
        ArrayNode messages;
        List<ToolCall> calls = new ArrayList<>();
        int index;
        int round;
        int pagesRead;
        List<Source> sources = new ArrayList<>();

        String toJson(JsonMapper json) {
            ObjectNode node = json.createObjectNode();
            node.set("messages", messages);
            node.set("calls", json.valueToTree(calls));
            node.put("index", index);
            node.put("round", round);
            node.put("pagesRead", pagesRead);
            node.set("sources", json.valueToTree(sources));
            return json.writeValueAsString(node);
        }

        static Turn fromJson(JsonMapper json, String text) {
            JsonNode node = json.readTree(text);
            Turn turn = new Turn();
            turn.messages = (ArrayNode) node.path("messages");
            for (JsonNode call : node.path("calls")) {
                turn.calls.add(new ToolCall(call.path("id").asString(), call.path("name").asString(), call.path("arguments").asString()));
            }
            turn.index = node.path("index").asInt();
            turn.round = node.path("round").asInt();
            turn.pagesRead = node.path("pagesRead").asInt();
            for (JsonNode s : node.path("sources")) {
                turn.sources.add(json.treeToValue(s, Source.class));
            }
            return turn;
        }
    }
}
