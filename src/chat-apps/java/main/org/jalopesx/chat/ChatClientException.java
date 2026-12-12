package org.jalopesx.chat;

/** Raised when the model server cannot be reached or returns an error. */
public class ChatClientException extends Exception {

    private static final long serialVersionUID = 1L;

    public ChatClientException(String message) {
        super(message);
    }

    public ChatClientException(String message, Throwable cause) {
        super(message, cause);
    }
}
