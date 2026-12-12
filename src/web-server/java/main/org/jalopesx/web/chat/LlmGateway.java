package org.jalopesx.web.chat;

import java.util.List;
import java.util.function.Consumer;

import tools.jackson.databind.node.ArrayNode;

/** The llm-server (vLLM, OpenAI-compatible chat completions with tool calls). */
public interface LlmGateway {

    /**
     * One completion. Text is passed to onText as it is generated; tool calls are returned complete.
     *
     * @param tools OpenAI tool definitions, or null to ask for a final answer without tools
     */
    LlmAnswer chat(ArrayNode messages, ArrayNode tools, Consumer<String> onText);

    record LlmAnswer(String content, List<ToolCall> toolCalls) {
    }

    record ToolCall(String id, String name, String arguments) {
    }
}
