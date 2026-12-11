package org.jalopesx.web.knowledge;

import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.Set;

import org.jalopesx.web.config.LocalModelsProperties;
import org.jalopesx.web.security.AccessTokens;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import jakarta.servlet.http.HttpServletRequest;

/**
 * Knowledge base (themes and documents): every request is forwarded to the administration API of the mcp-server with the user's access
 * token. The web-server never reads the knowledge database. Reading is allowed to every user; changes only to administrators (checked here
 * by SecurityConfig and again by the mcp-server).
 */
@RestController
public class KnowledgeProxyController {

    static final String PREFIX = "/api/knowledge";
    private static final Set<String> METHODS = Set.of("GET", "POST", "PUT", "DELETE");

    private final String _adminApi;
    private final long _maxBodyBytes;
    private final AccessTokens _tokens;
    private final HttpClient _http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).proxy(HttpClient.Builder.NO_PROXY).build();

    public KnowledgeProxyController(LocalModelsProperties properties, AccessTokens tokens, org.springframework.core.env.Environment environment) {
        _adminApi = properties.mcp().url().replaceAll("/+$", "") + "/admin/api";
        _maxBodyBytes = environment.getProperty("local-models.knowledge.max-request-bytes", Long.class, 22L * 1024 * 1024);
        _tokens = tokens;
    }

    @RequestMapping(PREFIX + "/**")
    public ResponseEntity<byte[]> forward(Authentication authentication, HttpServletRequest request) throws IOException, InterruptedException {
        String method = request.getMethod();
        if (!METHODS.contains(method)) {
            return ResponseEntity.status(HttpStatus.METHOD_NOT_ALLOWED).build();
        }
        String path = request.getRequestURI().substring(PREFIX.length());
        if (path.isEmpty() || path.contains("..")) {
            return ResponseEntity.notFound().build();
        }
        long length = request.getContentLengthLong();
        if (length > _maxBodyBytes) {
            return json(HttpStatus.PAYLOAD_TOO_LARGE, "{\"error\":\"the request is larger than the maximum upload size\"}");
        }
        String query = request.getQueryString();
        HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create(_adminApi + path + (query == null ? "" : "?" + query)))
                .timeout(Duration.ofMinutes(5))
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + _tokens.accessToken(authentication))
                .header(HttpHeaders.ACCEPT, MediaType.APPLICATION_JSON_VALUE);
        if ("POST".equals(method) || "PUT".equals(method)) {
            if (length < 0) {
                return json(HttpStatus.LENGTH_REQUIRED, "{\"error\":\"Content-Length is required\"}");
            }
            String contentType = request.getContentType();
            if (contentType != null) {
                builder.header(HttpHeaders.CONTENT_TYPE, contentType);
            }
            InputStream body = request.getInputStream();
            builder.method(method, HttpRequest.BodyPublishers.fromPublisher(HttpRequest.BodyPublishers.ofInputStream(() -> body), length));
        } else {
            builder.method(method, HttpRequest.BodyPublishers.noBody());
        }
        HttpResponse<byte[]> response;
        try {
            response = _http.send(builder.build(), HttpResponse.BodyHandlers.ofByteArray());
        } catch (IOException e) {
            return json(HttpStatus.BAD_GATEWAY, "{\"error\":\"the mcp-server cannot be reached\"}");
        }
        ResponseEntity.BodyBuilder answer = ResponseEntity.status(response.statusCode());
        response.headers().firstValue(HttpHeaders.CONTENT_TYPE).ifPresent(type -> answer.header(HttpHeaders.CONTENT_TYPE, type));
        return answer.body(response.body());
    }

    private static ResponseEntity<byte[]> json(HttpStatus status, String body) {
        return ResponseEntity.status(status).contentType(MediaType.APPLICATION_JSON).body(body.getBytes(java.nio.charset.StandardCharsets.UTF_8));
    }
}
