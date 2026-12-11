package org.jalopesx.web.chat;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;

import java.util.UUID;

import org.jalopesx.web.audit.AuditService;
import org.jalopesx.web.chat.ChatFakes.Events;
import org.jalopesx.web.chat.ChatFakes.FakeLlm;
import org.jalopesx.web.chat.ChatFakes.FakeMcp;
import org.jalopesx.web.chat.ChatStore.Conversation;
import org.jalopesx.web.chat.ChatStore.Pending;
import org.jalopesx.web.security.CurrentUser;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/** Access rules of conversations and the confirmation flow (approve, reject, expire, other user). */
class ChatServiceTest {

    private static final CurrentUser ANA = new CurrentUser("ana", false);
    private static final CurrentUser BRUNO = new CurrentUser("bruno", false);
    private static final CurrentUser ADMIN = new CurrentUser("admin", true);

    private MemoryChatStore _store;
    private FakeLlm _llm;
    private FakeMcp _mcp;
    private ChatService _service;

    @BeforeEach
    void setUp() {
        _store = new MemoryChatStore();
        _llm = new FakeLlm();
        _mcp = new FakeMcp();
        AuditService audit = mock(AuditService.class);
        ChatEngine engine = new ChatEngine(_llm, _mcp, _store, audit, ChatFakes.JSON, new SystemPrompt("s"), ChatFakes.settings());
        _service = new ChatService(_store, engine, audit, ChatFakes.settings());
    }

    private static ChatUser chatUser(CurrentUser user) {
        return new ChatUser(user.name(), user.profile(), () -> "token", "127.0.0.1");
    }

    @Test
    void usersSeeOnlyTheirConversationsAndAdministratorsSeeAll() {
        Conversation ana = _service.create(ANA, "Ana's");
        _service.create(BRUNO, "Bruno's");

        assertEquals(1, _service.list(ANA, false).size());
        assertThrows(ChatExceptions.Forbidden.class, () -> _service.list(ANA, true));
        assertEquals(2, _service.list(ADMIN, true).size());

        assertThrows(ChatExceptions.NotFound.class, () -> _service.readable(BRUNO, ana.id()), "another user's conversation is not revealed");
        assertEquals(ana.id(), _service.readable(ADMIN, ana.id()).id());
        assertThrows(ChatExceptions.Forbidden.class, () -> _service.owned(ADMIN, ana.id()), "an administrator reads but does not write");
        assertThrows(ChatExceptions.NotFound.class, () -> _service.delete(BRUNO, ana.id()));
    }

    @Test
    void firstMessageNamesTheConversation() {
        Conversation c = _service.create(ANA, null);
        _llm.text("hi");
        _service.send(chatUser(ANA), _service.checkSend(ANA, c.id(), "What is the holiday policy?"), "What is the holiday policy?", new Events());
        assertEquals("What is the holiday policy?", _store.find(c.id()).orElseThrow().title());
    }

    @Test
    void messagesAreChecked() {
        Conversation c = _service.create(ANA, null);
        assertThrows(ChatExceptions.BadRequest.class, () -> _service.checkSend(ANA, c.id(), " "));
        assertThrows(ChatExceptions.BadRequest.class, () -> _service.checkSend(ANA, c.id(), "x".repeat(8001)));
        assertThrows(ChatExceptions.NotFound.class, () -> _service.checkSend(BRUNO, c.id(), "hello"));
    }

    @Test
    void confirmationOnlyByTheOwnerAndOnlyOnce() {
        Conversation c = _service.create(ANA, null);
        Pending pending = askWrite(c);

        assertThrows(ChatExceptions.Conflict.class, () -> _service.checkSend(ANA, c.id(), "another question"), "answer the confirmation first");
        assertThrows(ChatExceptions.Forbidden.class, () -> _service.checkAnswer(BRUNO, pending.id()));
        assertThrows(ChatExceptions.Forbidden.class, () -> _service.checkAnswer(ADMIN, pending.id()));
        assertThrows(ChatExceptions.NotFound.class, () -> _service.checkAnswer(ANA, UUID.randomUUID()));

        _llm.text("written");
        _service.answer(chatUser(ANA), _service.checkAnswer(ANA, pending.id()), true, new Events());
        assertEquals(1, _mcp.calls.size());
        assertThrows(ChatExceptions.NotFound.class, () -> _service.checkAnswer(ANA, pending.id()), "already answered");
        assertThrows(ChatExceptions.Conflict.class, () -> _service.answer(chatUser(ANA), pending, true, new Events()));
        assertEquals(1, _mcp.calls.size(), "never executed twice");
    }

    @Test
    void pendingConfirmationExposesTheExactArgumentsAsStructuredJson() {
        Conversation c = _service.create(ANA, null);
        askWrite(c);

        ChatService.PendingConfirmation confirmation = _service.activePending(ANA, c.id());
        assertEquals("write_file", confirmation.tool());
        assertEquals("a.txt", confirmation.arguments().path("filename").asString());
        assertEquals("a", confirmation.arguments().path("content").asString());
        assertTrue(confirmation.arguments().isObject());
    }

    @Test
    void malformedConfirmationIsDiscardedInsteadOfBeingDisplayed() {
        Conversation c = _service.create(ANA, null);
        Pending pending = askWrite(c);
        _store.pending.put(pending.id(),
                new Pending(pending.id(), pending.conversationId(), pending.userName(), pending.toolName(), "not json", pending.state(), pending.createdAt(), pending.expiresAt()));

        assertNull(_service.activePending(ANA, c.id()));
        assertTrue(_mcp.calls.isEmpty());
        assertTrue(_store.pending.isEmpty());
        assertTrue(_store.messages(c.id()).getLast().content().startsWith("invalid confirmation data"));
    }

    @Test
    void divergentConfirmationCannotBeApproved() {
        Conversation c = _service.create(ANA, null);
        Pending pending = askWrite(c);
        _store.pending.put(pending.id(), new Pending(pending.id(), pending.conversationId(), pending.userName(), pending.toolName(),
                "{\"filename\":\"different.txt\",\"content\":\"hidden\"}", pending.state(), pending.createdAt(), pending.expiresAt()));

        assertThrows(ChatExceptions.Conflict.class, () -> _service.checkAnswer(ANA, pending.id()));
        assertTrue(_mcp.calls.isEmpty());
        assertTrue(_store.pending.isEmpty());
    }

    @Test
    void expiredConfirmationIsNotExecuted() {
        Conversation c = _service.create(ANA, null);
        Pending pending = askWrite(c);
        _store.expire(pending.id());

        assertThrows(ChatExceptions.Conflict.class, () -> _service.checkAnswer(ANA, pending.id()));
        assertTrue(_mcp.calls.isEmpty());
        assertTrue(_store.pending.isEmpty());
        assertTrue(_store.messages(c.id()).getLast().content().startsWith("not confirmed within 10 minutes"));
        // The conversation goes on.
        _llm.text("ok");
        _service.send(chatUser(ANA), _service.checkSend(ANA, c.id(), "next"), "next", new Events());
        assertEquals("ok", _store.messages(c.id()).getLast().content());
    }

    private Pending askWrite(Conversation c) {
        _llm.call("write_file", "{\"filename\":\"a.txt\",\"content\":\"a\"}");
        _service.send(chatUser(ANA), _service.checkSend(ANA, c.id(), "write a.txt"), "write a.txt", new Events());
        return _store.pendingOf(c.id()).orElseThrow();
    }
}
