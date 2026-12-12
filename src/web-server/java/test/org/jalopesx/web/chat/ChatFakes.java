package org.jalopesx.web.chat;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

import org.jalopesx.web.config.LocalModelsProperties;

import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ArrayNode;

/** Fakes of the llm-server and the mcp-server for the chat unit tests. */
final class ChatFakes {

    static final JsonMapper JSON = JsonMapper.builder().build();

    private ChatFakes() {
    }

    static LocalModelsProperties settings() {
        return new LocalModelsProperties(null, new LocalModelsProperties.Llm("http://llm", "model", 0.3, 60, false), new LocalModelsProperties.Mcp("http://mcp", 5),
                new LocalModelsProperties.Chat(10, 2500, 8000), new LocalModelsProperties.ReadUrl(3), new LocalModelsProperties.Housekeeping(30, 30, "0 0 3 * * *"),
                null);
    }

    /** Scripted model: answers are taken in order; each request (messages and whether tools were offered) is recorded. */
    static final class FakeLlm implements LlmGateway {
        final Deque<LlmAnswer> answers = new ArrayDeque<>();
        final List<ArrayNode> requests = new ArrayList<>();
        final List<Boolean> toolsOffered = new ArrayList<>();
        RuntimeException failure;

        FakeLlm text(String text) {
            answers.add(new LlmAnswer(text, List.of()));
            return this;
        }

        FakeLlm call(String name, String arguments) {
            answers.add(new LlmAnswer("", List.of(new ToolCall("call_" + answers.size(), name, arguments))));
            return this;
        }

        @Override
        public LlmAnswer chat(ArrayNode messages, ArrayNode tools, Consumer<String> onText) {
            requests.add(messages.deepCopy());
            toolsOffered.add(tools != null);
            if (failure != null) {
                throw failure;
            }
            LlmAnswer answer = answers.isEmpty() ? new LlmAnswer("final", List.of()) : answers.removeFirst();
            if (!answer.content().isEmpty()) {
                onText.accept(answer.content());
            }
            return answer;
        }

        /** The last message of the last request (usually the newest tool result). */
        JsonNode lastMessage() {
            ArrayNode last = requests.getLast();
            return last.get(last.size() - 1);
        }
    }

    static final class FakeMcp implements McpGateway {
        final List<String> tokens = new ArrayList<>();
        final List<String> calls = new ArrayList<>();
        final List<JsonNode> arguments = new ArrayList<>();
        Map<String, String> results = Map.of();

        @Override
        public List<McpTool> listTools(String accessToken) {
            tokens.add(accessToken);
            JsonNode schema = JSON.readTree("{\"type\":\"object\",\"properties\":{}}");
            return List.of(new McpTool("search_knowledge", "Search", schema, true), new McpTool("read_url", "Read a page", schema, true),
                    new McpTool("list_themes", "Themes", schema, true), new McpTool("write_file", "Write a file", schema, false));
        }

        @Override
        public ToolResult callTool(String accessToken, String name, JsonNode args) {
            tokens.add(accessToken);
            calls.add(name);
            arguments.add(args);
            return new ToolResult(results.getOrDefault(name, "{\"ok\":true}"), false);
        }
    }

    /** Records the events sent to the browser. */
    static final class Events implements ChatEvents {
        final List<String> names = new ArrayList<>();
        final List<Object> data = new ArrayList<>();

        @Override
        public void send(String event, Object value) {
            names.add(event);
            data.add(value);
        }

        @SuppressWarnings("unchecked")
        Map<String, Object> first(String event) {
            int i = names.indexOf(event);
            return i < 0 ? null : (Map<String, Object>) data.get(i);
        }
    }
}
