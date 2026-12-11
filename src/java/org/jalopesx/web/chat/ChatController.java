package org.jalopesx.web.chat;

import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import org.jalopesx.web.backup.MaintenanceBarrier;
import org.jalopesx.web.backup.MaintenanceBarrier.Guard;
import org.jalopesx.web.chat.ChatStore.Conversation;
import org.jalopesx.web.chat.ChatStore.Pending;
import org.jalopesx.web.security.AccessTokens;
import org.jalopesx.web.security.CurrentUser;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import jakarta.annotation.PreDestroy;
import jakarta.servlet.http.HttpServletRequest;

/** Conversations and chat. Answers are streamed as Server-Sent Events. */
@RestController
@RequestMapping("/api")
public class ChatController {

    private static final Logger LOG = LoggerFactory.getLogger(ChatController.class);

    private final ChatService _chat;
    private final ChatStore _store;
    private final AccessTokens _tokens;
    private final MaintenanceBarrier _barrier;
    private final ExecutorService _executor = Executors.newVirtualThreadPerTaskExecutor();

    public ChatController(ChatService chat, ChatStore store, AccessTokens tokens, MaintenanceBarrier barrier) {
        _chat = chat;
        _store = store;
        _tokens = tokens;
        _barrier = barrier;
    }

    @GetMapping("/conversations")
    public List<Conversation> list(Authentication authentication, @RequestParam(defaultValue = "false") boolean all) {
        return _chat.list(CurrentUser.of(authentication), all);
    }

    @PostMapping("/conversations")
    @ResponseStatus(HttpStatus.CREATED)
    public Conversation create(Authentication authentication, @RequestBody(required = false) TitleRequest request) {
        try (Guard ignored = _barrier.beginMutation()) {
            return _chat.create(CurrentUser.of(authentication), request == null ? null : request.title());
        }
    }

    @GetMapping("/conversations/{id}")
    public Map<String, Object> get(Authentication authentication, @PathVariable long id) {
        CurrentUser user = CurrentUser.of(authentication);
        Conversation conversation = _chat.readable(user, id);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("conversation", conversation);
        body.put("messages", _store.messages(id));
        body.put("sources", _store.sources(id));
        Pending pending = _chat.activePending(id);
        if (pending != null) {
            body.put("pendingConfirmation", Map.of("id", pending.id().toString(), "tool", pending.toolName(), "arguments", pending.arguments(), "expiresAt",
                    pending.expiresAt().toString()));
        }
        body.put("readOnly", !conversation.userName().equals(user.name()));
        return body;
    }

    @PatchMapping("/conversations/{id}")
    public void rename(Authentication authentication, @PathVariable long id, @RequestBody TitleRequest request) {
        try (Guard ignored = _barrier.beginMutation()) {
            _chat.rename(CurrentUser.of(authentication), id, request.title());
        }
    }

    @DeleteMapping("/conversations/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(Authentication authentication, @PathVariable long id) {
        try (Guard ignored = _barrier.beginMutation()) {
            _chat.delete(CurrentUser.of(authentication), id);
        }
    }

    @PostMapping("/conversations/{id}/messages")
    public SseEmitter send(Authentication authentication, @PathVariable long id, @RequestBody MessageRequest request, HttpServletRequest http) {
        Guard guard = _barrier.beginMutation();
        try {
            CurrentUser user = CurrentUser.of(authentication);
            Conversation conversation = _chat.checkSend(user, id, request.content());
            ChatUser chatUser = chatUser(authentication, user, http);
            return stream(events -> _chat.send(chatUser, conversation, request.content(), events), guard);
        } catch (RuntimeException e) {
            guard.close();
            throw e;
        }
    }

    @PostMapping("/confirmations/{id}")
    public SseEmitter answer(Authentication authentication, @PathVariable UUID id, @RequestBody AnswerRequest request, HttpServletRequest http) {
        Guard guard = _barrier.beginMutation();
        try {
            CurrentUser user = CurrentUser.of(authentication);
            Pending pending = _chat.checkAnswer(user, id);
            ChatUser chatUser = chatUser(authentication, user, http);
            return stream(events -> _chat.answer(chatUser, pending, request.approved(), events), guard);
        } catch (RuntimeException e) {
            guard.close();
            throw e;
        }
    }

    private ChatUser chatUser(Authentication authentication, CurrentUser user, HttpServletRequest http) {
        return new ChatUser(user.name(), user.profile(), () -> _tokens.accessToken(authentication), http.getRemoteAddr());
    }

    private SseEmitter stream(java.util.function.Consumer<ChatEvents> work, Guard guard) {
        SseEmitter emitter = new SseEmitter(0L);
        ChatEvents events = (event, data) -> {
            try {
                emitter.send(SseEmitter.event().name(event).data(data, MediaType.APPLICATION_JSON));
            } catch (IOException | IllegalStateException e) {
                // The browser went away; the turn still finishes and is saved.
                LOG.debug("event {} not delivered: {}", event, e.getMessage());
            }
        };
        _executor.submit(() -> {
            try {
                work.accept(events);
            } catch (ChatExceptions.Conflict e) {
                events.send("error", Map.of("code", "conflict", "message", e.getMessage()));
            } catch (RuntimeException e) {
                LOG.error("chat turn failed", e);
                events.send("error", Map.of("code", "internal", "message", "Unexpected error: the answer could not be completed."));
            } finally {
                guard.close();
                emitter.complete();
            }
        });
        return emitter;
    }

    @PreDestroy
    void stop() {
        _executor.shutdown();
    }

    public record TitleRequest(String title) {
    }

    public record MessageRequest(String content) {
    }

    public record AnswerRequest(boolean approved) {
    }
}
