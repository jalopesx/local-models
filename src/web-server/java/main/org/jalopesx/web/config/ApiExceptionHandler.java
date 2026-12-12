package org.jalopesx.web.config;

import java.util.Map;

import org.jalopesx.web.chat.ChatExceptions;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

/** Errors of the REST API as JSON: {"error": "..."} with the matching HTTP status. */
@RestControllerAdvice
public class ApiExceptionHandler {

    @ExceptionHandler(ChatExceptions.NotFound.class)
    ResponseEntity<Map<String, String>> notFound(RuntimeException e) {
        return error(HttpStatus.NOT_FOUND, e);
    }

    @ExceptionHandler(ChatExceptions.Forbidden.class)
    ResponseEntity<Map<String, String>> forbidden(RuntimeException e) {
        return error(HttpStatus.FORBIDDEN, e);
    }

    @ExceptionHandler(ChatExceptions.Conflict.class)
    ResponseEntity<Map<String, String>> conflict(RuntimeException e) {
        return error(HttpStatus.CONFLICT, e);
    }

    @ExceptionHandler(ChatExceptions.BadRequest.class)
    ResponseEntity<Map<String, String>> badRequest(RuntimeException e) {
        return error(HttpStatus.BAD_REQUEST, e);
    }

    @ExceptionHandler(ChatExceptions.ServiceUnavailable.class)
    ResponseEntity<Map<String, String>> serviceUnavailable(RuntimeException e) {
        return error(HttpStatus.SERVICE_UNAVAILABLE, e);
    }

    private static ResponseEntity<Map<String, String>> error(HttpStatus status, RuntimeException e) {
        return ResponseEntity.status(status).body(Map.of("error", e.getMessage()));
    }
}
