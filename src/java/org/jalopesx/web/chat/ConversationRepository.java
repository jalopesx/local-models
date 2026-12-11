package org.jalopesx.web.chat;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/** Conversations, messages, sources and pending confirmations in the webapp database. */
@Repository
public class ConversationRepository implements ChatStore {

    private final JdbcClient _jdbc;

    public ConversationRepository(JdbcClient jdbc) {
        _jdbc = jdbc;
    }

    @Override
    public Conversation create(String userName, String title) {
        return _jdbc.sql("INSERT INTO conversations (user_name, title) VALUES (?, ?) RETURNING id, user_name, title, created_at, last_message_at")
                .params(userName, title)
                .query(Conversation.class)
                .single();
    }

    @Override
    public Optional<Conversation> find(long id) {
        return _jdbc.sql("SELECT id, user_name, title, created_at, last_message_at FROM conversations WHERE id = ?").param(id).query(Conversation.class).optional();
    }

    /** Conversations of one user, or of everybody when userName is null; newest first. */
    @Override
    public List<Conversation> list(String userName, int limit) {
        return _jdbc.sql("""
                SELECT id, user_name, title, created_at, last_message_at FROM conversations
                WHERE CAST(:user AS text) IS NULL OR user_name = :user
                ORDER BY last_message_at DESC, id DESC LIMIT :limit""")
                .param("user", userName)
                .param("limit", limit)
                .query(Conversation.class)
                .list();
    }

    @Override
    public void rename(long id, String title) {
        _jdbc.sql("UPDATE conversations SET title = ? WHERE id = ?").params(title, id).update();
    }

    @Override
    public void delete(long id) {
        _jdbc.sql("DELETE FROM conversations WHERE id = ?").param(id).update();
    }

    @Override
    public long addMessage(long conversationId, String role, String content, String toolName) {
        _jdbc.sql("UPDATE conversations SET last_message_at = now() WHERE id = ?").param(conversationId).update();
        return _jdbc.sql("INSERT INTO messages (conversation_id, role, content, tool_name) VALUES (?, ?, ?, ?) RETURNING id")
                .params(conversationId, role, content, toolName)
                .query(Long.class)
                .single();
    }

    @Override
    public List<Message> messages(long conversationId) {
        return _jdbc.sql("SELECT id, role, content, tool_name, created_at FROM messages WHERE conversation_id = ? ORDER BY id").param(conversationId).query(Message.class).list();
    }

    /** Texts written by the user in the conversation (for the read_url address check). */
    @Override
    public List<String> userTexts(long conversationId) {
        return _jdbc.sql("SELECT content FROM messages WHERE conversation_id = ? AND role = 'user' ORDER BY id").param(conversationId).query(String.class).list();
    }

    @Override
    public void addSources(long messageId, List<Source> sources) {
        for (Source s : sources) {
            _jdbc.sql("""
                    INSERT INTO message_sources (message_id, kind, title, document_id, url, theme, page, section, score, excerpt)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""")
                    .params(messageId, s.kind(), s.title(), s.documentId(), s.url(), s.theme(), s.page(), s.section(), s.score(), s.excerpt())
                    .update();
        }
    }

    @Override
    public List<StoredSource> sources(long conversationId) {
        return _jdbc.sql("""
                SELECT s.message_id, s.kind, s.title, s.document_id, s.url, s.theme, s.page, s.section, s.score, s.excerpt
                FROM message_sources s JOIN messages m ON m.id = s.message_id
                WHERE m.conversation_id = ? ORDER BY s.id""")
                .param(conversationId)
                .query(StoredSource.class)
                .list();
    }

    @Override
    public void savePending(UUID id, long conversationId, String userName, String toolName, String argumentsJson, String stateJson, OffsetDateTime expiresAt) {
        _jdbc.sql("""
                INSERT INTO pending_confirmations (id, conversation_id, user_name, tool_name, arguments, state, expires_at)
                VALUES (?, ?, ?, ?, CAST(? AS jsonb), CAST(? AS jsonb), ?)""")
                .params(id, conversationId, userName, toolName, argumentsJson, stateJson, expiresAt)
                .update();
    }

    @Override
    public Optional<Pending> findPending(UUID id) {
        return _jdbc.sql("""
                SELECT id, conversation_id, user_name, tool_name, CAST(arguments AS text) AS arguments, CAST(state AS text) AS state, created_at, expires_at
                FROM pending_confirmations WHERE id = ?""")
                .param(id)
                .query(Pending.class)
                .optional();
    }

    @Override
    public Optional<Pending> pendingOf(long conversationId) {
        return _jdbc.sql("""
                SELECT id, conversation_id, user_name, tool_name, CAST(arguments AS text) AS arguments, CAST(state AS text) AS state, created_at, expires_at
                FROM pending_confirmations WHERE conversation_id = ? ORDER BY created_at DESC LIMIT 1""")
                .param(conversationId)
                .query(Pending.class)
                .optional();
    }

    /** Removes the confirmation; false when somebody else already answered it. */
    @Override
    public boolean deletePending(UUID id) {
        return _jdbc.sql("DELETE FROM pending_confirmations WHERE id = ?").param(id).update() == 1;
    }
}
