package org.jalopesx.web.chat;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/** Storage of conversations (implemented by ConversationRepository; an in-memory version is used in the unit tests). */
public interface ChatStore {

    Conversation create(String userName, String title);

    Optional<Conversation> find(long id);

    List<Conversation> list(String userName, int limit);

    void rename(long id, String title);

    void delete(long id);

    long addMessage(long conversationId, String role, String content, String toolName);

    List<Message> messages(long conversationId);

    List<String> userTexts(long conversationId);

    void addSources(long messageId, List<Source> sources);

    List<StoredSource> sources(long conversationId);

    void savePending(UUID id, long conversationId, String userName, String toolName, String argumentsJson, String stateJson, OffsetDateTime expiresAt);

    Optional<Pending> findPending(UUID id);

    Optional<Pending> pendingOf(long conversationId);

    boolean deletePending(UUID id);

    record Conversation(long id, String userName, String title, OffsetDateTime createdAt, OffsetDateTime lastMessageAt) {
    }

    record Message(long id, String role, String content, String toolName, OffsetDateTime createdAt) {
    }

    record Source(String kind, String title, Long documentId, String url, String theme, Integer page, String section, Double score, String excerpt) {
    }

    record StoredSource(long messageId, String kind, String title, Long documentId, String url, String theme, Integer page, String section, Double score,
            String excerpt) {
    }

    record Pending(UUID id, long conversationId, String userName, String toolName, String arguments, String state, OffsetDateTime createdAt,
            OffsetDateTime expiresAt) {
    }
}
