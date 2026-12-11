package org.jalopesx.web.audit;

import java.io.IOException;

import org.jalopesx.web.security.CurrentUser;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

/** Every request to the REST API is written to the audit log: user, profile, method and path, HTTP status. */
public class ApiAuditFilter extends OncePerRequestFilter {

    private final AuditService _audit;

    public ApiAuditFilter(AuditService audit) {
        _audit = audit;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        return !request.getRequestURI().startsWith("/api/");
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain) throws ServletException, IOException {
        try {
            chain.doFilter(request, response);
        } finally {
            Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
            CurrentUser user = authentication != null && authentication.isAuthenticated() && !"anonymousUser".equals(authentication.getName())
                    ? CurrentUser.of(authentication)
                    : null;
            String target = request.getQueryString() == null ? request.getRequestURI() : request.getRequestURI() + "?" + request.getQueryString();
            _audit.record(user == null ? null : user.name(), user == null ? null : user.profile(), "api " + request.getMethod(), target,
                    String.valueOf(response.getStatus()), request);
        }
    }
}
