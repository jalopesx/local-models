package org.jalopesx.web.chat;

import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicLong;

/** In-memory ChatStore for the unit tests. */
public class MemoryChatStore implements ChatStore {

    private final AtomicLong _ids = new AtomicLong();
    final Map<Long, Conversation> conversations = new LinkedHashMap<>();
    final Map<Long, List<Message>> messages = new LinkedHashMap<>();
    final List<StoredSource> sources = new ArrayList<>();
    final Map<UUID, Pending> pending = new LinkedHashMap<>();

    @Override
    public synchronized Conversation create(String userName, String title) {
        Conversation c = new Conversation(_ids.incrementAndGet(), userName, title, OffsetDateTime.now(), OffsetDateTime.now());
        conversations.put(c.id(), c);
        messages.put(c.id(), new ArrayList<>());
        return c;
    }

    @Override
    public synchronized Optional<Conversation> find(long id) {
        return Optional.ofNullable(conversations.get(id));
    }

    @Override
    public synchronized List<Conversation> list(String userName, int limit) {
        return conversations.values().stream().filter(c -> userName == null || c.userName().equals(userName)).limit(limit).toList();
    }

    @Override
    public synchronized void rename(long id, String title) {
        Conversation c = conversations.get(id);
        conversations.put(id, new Conversation(id, c.userName(), title, c.createdAt(), c.lastMessageAt()));
    }

    @Override
    public synchronized void delete(long id) {
        conversations.remove(id);
        messages.remove(id);
    }

    @Override
    public synchronized long addMessage(long conversationId, String role, String content, String toolName) {
        long id = _ids.incrementAndGet();
        messages.get(conversationId).add(new Message(id, role, content, toolName, OffsetDateTime.now()));
        return id;
    }

    @Override
    public synchronized List<Message> messages(long conversationId) {
        return List.copyOf(messages.get(conversationId));
    }

    @Override
    public synchronized List<String> userTexts(long conversationId) {
        return messages.get(conversationId).stream().filter(m -> m.role().equals("user")).map(Message::content).toList();
    }

    @Override
    public synchronized void addSources(long messageId, List<Source> list) {
        for (Source s : list) {
            sources.add(new StoredSource(messageId, s.kind(), s.title(), s.documentId(), s.url(), s.theme(), s.page(), s.section(), s.score(), s.excerpt()));
        }
    }

    @Override
    public synchronized List<StoredSource> sources(long conversationId) {
        return List.copyOf(sources);
    }

    @Override
    public synchronized void savePending(UUID id, long conversationId, String userName, String toolName, String argumentsJson, String stateJson,
            OffsetDateTime expiresAt) {
        pending.put(id, new Pending(id, conversationId, userName, toolName, argumentsJson, stateJson, OffsetDateTime.now(), expiresAt));
    }

    @Override
    public synchronized Optional<Pending> findPending(UUID id) {
        return Optional.ofNullable(pending.get(id));
    }

    @Override
    public synchronized Optional<Pending> pendingOf(long conversationId) {
        return pending.values().stream().filter(p -> p.conversationId() == conversationId).findFirst();
    }

    @Override
    public synchronized boolean deletePending(UUID id) {
        return pending.remove(id) != null;
    }

    /** Makes a pending confirmation expire. */
    synchronized void expire(UUID id) {
        Pending p = pending.get(id);
        pending.put(id, new Pending(p.id(), p.conversationId(), p.userName(), p.toolName(), p.arguments(), p.state(), p.createdAt(), OffsetDateTime.now().minusSeconds(1)));
    }
}
