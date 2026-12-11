package org.jalopesx.web.chat;

/** Receives the events of a chat turn (sent to the browser as Server-Sent Events). */
@FunctionalInterface
public interface ChatEvents {

    /**
     * Events: token (text being generated), tool (a tool call and its status), confirmation (a tool call waits for the user), message (the saved
     * answer and its sources), error, done.
     */
    void send(String event, Object data);
}
