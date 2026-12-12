package org.jalopesx.web.security;

import java.io.IOException;

import org.jalopesx.web.backup.MaintenanceMode;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.web.filter.OncePerRequestFilter;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

/** During a restore every API request is refused with 503, except the restore status and the current user (and the backups after a failed restore). */
public class MaintenanceFilter extends OncePerRequestFilter {

    private final MaintenanceMode _maintenance;

    public MaintenanceFilter(MaintenanceMode maintenance) {
        _maintenance = maintenance;
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain) throws ServletException, IOException {
        String path = request.getRequestURI();
        if (_maintenance.isActive() && path.startsWith("/api/") && !allowed(request)) {
            response.setStatus(HttpStatus.SERVICE_UNAVAILABLE.value());
            response.setContentType(MediaType.APPLICATION_JSON_VALUE);
            response.getWriter().write("{\"error\":\"maintenance\",\"message\":\"A restore is running. The application will be back in a few minutes.\"}");
            return;
        }
        chain.doFilter(request, response);
    }

    /**
     * Allowed during maintenance: the current user, the status and the restore progress; after a failed restore also the backups (list and restore),
     * so that an administrator can restore again (for example the safety backup). The role is checked before this filter.
     */
    private boolean allowed(HttpServletRequest request) {
        String path = request.getRequestURI();
        if (path.equals("/api/me") || path.equals("/api/status") || path.startsWith("/api/admin/restores")) {
            return true;
        }
        if (!MaintenanceMode.STEP_FAILED.equals(_maintenance.step())) {
            return false;
        }
        if ("GET".equals(request.getMethod()) && path.equals("/api/admin/backups")) {
            return true;
        }
        return "POST".equals(request.getMethod()) && path.matches("/api/admin/backups/[0-9]+/restore");
    }

    @Override
    protected boolean shouldNotFilterAsyncDispatch() {
        return true;
    }
}
