package org.jalopesx.web.chat;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

import org.jalopesx.web.audit.AuditService;
import org.jalopesx.web.chat.ChatExceptions.BadRequest;
import org.jalopesx.web.chat.ChatExceptions.Conflict;
import org.jalopesx.web.chat.ChatExceptions.Forbidden;
import org.jalopesx.web.chat.ChatExceptions.NotFound;
import org.jalopesx.web.chat.ChatStore.Conversation;
import org.jalopesx.web.chat.ChatStore.Pending;
import org.jalopesx.web.config.LocalModelsProperties;
import org.jalopesx.web.security.CurrentUser;
import org.springframework.stereotype.Service;

import tools.jackson.databind.JsonNode;

/**
 * Access rules of conversations: a user reads only their own conversations, an administrator reads all of them; only the owner writes in a
 * conversation and answers its confirmations. One turn at a time per conversation.
 */
@Service
public class ChatService {

    private static final int TITLE_LENGTH = 60;

    private final ChatStore _store;
    private final ChatEngine _engine;
    private final AuditService _audit;
    private final LocalModelsProperties _settings;
    private final Set<Long> _busy = ConcurrentHashMap.newKeySet();

    public ChatService(ChatStore store, ChatEngine engine, AuditService audit, LocalModelsProperties settings) {
        _store = store;
        _engine = engine;
        _audit = audit;
        _settings = settings;
    }

    public List<Conversation> list(CurrentUser user, boolean all) {
        if (all && !user.administrator()) {
            throw new Forbidden("only an administrator can see the conversations of all users");
        }
        return _store.list(all ? null : user.name(), 500);
    }

    public Conversation create(CurrentUser user, String title) {
        String clean = title == null || title.isBlank() ? "New conversation" : shortTitle(title);
        return _store.create(user.name(), clean);
    }

    /** A conversation the user can read (own, or any for an administrator). */
    public Conversation readable(CurrentUser user, long id) {
        Conversation conversation = _store.find(id).orElseThrow(() -> new NotFound("conversation " + id + " not found"));
        if (!conversation.userName().equals(user.name()) && !user.administrator()) {
            // Same answer as for a missing conversation: other users' conversations are not revealed.
            throw new NotFound("conversation " + id + " not found");
        }
        return conversation;
    }

    /** A conversation the user can write in: only their own. */
    public Conversation owned(CurrentUser user, long id) {
        Conversation conversation = readable(user, id);
        if (!conversation.userName().equals(user.name())) {
            throw new Forbidden("only the owner of the conversation can write in it");
        }
        return conversation;
    }

    public void delete(CurrentUser user, long id) {
        readable(user, id);
        _store.delete(id);
    }

    public void rename(CurrentUser user, long id, String title) {
        owned(user, id);
        if (title == null || title.isBlank()) {
            throw new BadRequest("the title is empty");
        }
        _store.rename(id, shortTitle(title));
    }

    /** The pending confirmation of a conversation, if it has not expired and its stored data is safe to display and execute. */
    public PendingConfirmation activePending(CurrentUser user, long conversationId) {
        Pending pending = _store.pendingOf(conversationId).filter(p -> p.expiresAt().isAfter(OffsetDateTime.now())).orElse(null);
        if (pending == null) {
            return null;
        }
        try {
            return new PendingConfirmation(pending.id(), pending.toolName(), _engine.confirmationArguments(pending), pending.expiresAt());
        } catch (RuntimeException e) {
            discardInvalid(user, pending);
            return null;
        }
    }

    /** Checks a new message before the stream starts (errors are then plain HTTP errors). */
    public Conversation checkSend(CurrentUser user, long conversationId, String text) {
        Conversation conversation = owned(user, conversationId);
        if (text == null || text.isBlank()) {
            throw new BadRequest("the message is empty");
        }
        if (text.length() > _settings.chat().maxMessageChars()) {
            throw new BadRequest("the message is longer than " + _settings.chat().maxMessageChars() + " characters");
        }
        _store.pendingOf(conversationId).ifPresent(pending -> {
            if (pending.expiresAt().isAfter(OffsetDateTime.now())) {
                throw new Conflict("answer the pending " + pending.toolName() + " confirmation first");
            }
            _store.deletePending(pending.id()); // expired: the request is dropped
        });
        return conversation;
    }

    public void send(ChatUser user, Conversation conversation, String text, ChatEvents events) {
        lock(conversation.id());
        try {
            if (_store.messages(conversation.id()).isEmpty() && "New conversation".equals(conversation.title())) {
                _store.rename(conversation.id(), shortTitle(text));
            }
            _engine.send(user, conversation.id(), text.strip(), events);
        } finally {
            _busy.remove(conversation.id());
        }
    }

    /** Checks an answer to a confirmation: it must exist, belong to the user and not be expired. */
    public Pending checkAnswer(CurrentUser user, UUID confirmationId) {
        Pending pending = _store.findPending(confirmationId).orElseThrow(() -> new NotFound("confirmation not found or already answered"));
        if (!pending.userName().equals(user.name())) {
            throw new Forbidden("only the owner of the conversation can answer this confirmation");
        }
        if (!pending.expiresAt().isAfter(OffsetDateTime.now())) {
            _store.deletePending(pending.id());
            _store.addMessage(pending.conversationId(), "tool", "not confirmed within " + _settings.chat().confirmationTimeoutMinutes() + " minutes: "
                    + pending.toolName() + " was not executed", pending.toolName());
            _audit.record(user.name(), user.profile(), "confirm " + pending.toolName(), "conversation " + pending.conversationId(), "expired", (String) null);
            throw new Conflict("the confirmation expired: " + pending.toolName() + " was not executed");
        }
        try {
            _engine.confirmationArguments(pending);
        } catch (RuntimeException e) {
            discardInvalid(user, pending);
            throw new Conflict("the confirmation data is invalid: " + pending.toolName() + " was not executed");
        }
        return pending;
    }

    public void answer(ChatUser user, Pending pending, boolean approved, ChatEvents events) {
        lock(pending.conversationId());
        try {
            if (!_store.deletePending(pending.id())) {
                throw new Conflict("the confirmation was already answered");
            }
            _engine.answer(user, pending, approved, events);
        } finally {
            _busy.remove(pending.conversationId());
        }
    }

    private void lock(long conversationId) {
        if (!_busy.add(conversationId)) {
            throw new Conflict("the conversation is already answering a message");
        }
    }

    private void discardInvalid(CurrentUser user, Pending pending) {
        if (_store.deletePending(pending.id())) {
            _store.addMessage(pending.conversationId(), "tool", "invalid confirmation data: " + pending.toolName() + " was not executed", pending.toolName());
            _audit.record(user.name(), user.profile(), "confirm " + pending.toolName(), "conversation " + pending.conversationId(), "invalid", (String) null);
        }
    }

    static String shortTitle(String text) {
        String line = text.strip().replaceAll("\\s+", " ");
        return line.length() <= TITLE_LENGTH ? line : line.substring(0, TITLE_LENGTH - 1) + "…";
    }

    public record PendingConfirmation(UUID id, String tool, JsonNode arguments, OffsetDateTime expiresAt) {
    }
}
