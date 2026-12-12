package org.jalopesx.web.chat;

import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;

import org.springframework.stereotype.Component;

/** The system prompt of the model (src/web-server/java/resources/prompts/system-prompt.txt). */
@Component
public class SystemPrompt {

    private final String _text;

    public SystemPrompt() {
        try (InputStream in = SystemPrompt.class.getResourceAsStream("/prompts/system-prompt.txt")) {
            if (in == null) {
                throw new IllegalStateException("prompts/system-prompt.txt is missing");
            }
            _text = new String(in.readAllBytes(), StandardCharsets.UTF_8).strip();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    public SystemPrompt(String text) {
        _text = text;
    }

    public String text() {
        return _text;
    }
}
