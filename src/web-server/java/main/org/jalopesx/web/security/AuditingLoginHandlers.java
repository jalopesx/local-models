package org.jalopesx.web.security;

import java.io.IOException;

import org.jalopesx.web.audit.AuditService;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.AuthenticationException;
import org.springframework.security.web.authentication.AuthenticationFailureHandler;
import org.springframework.security.web.authentication.SavedRequestAwareAuthenticationSuccessHandler;
import org.springframework.security.web.authentication.SimpleUrlAuthenticationFailureHandler;
import org.springframework.security.web.authentication.logout.LogoutHandler;

import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

/** Writes logins, failed logins and logouts to the audit log. */
final class AuditingLoginHandlers {

    private AuditingLoginHandlers() {
    }

    static final class Success extends SavedRequestAwareAuthenticationSuccessHandler {
        private final AuditService _audit;

        Success(AuditService audit) {
            _audit = audit;
            setDefaultTargetUrl("/");
        }

        @Override
        public void onAuthenticationSuccess(HttpServletRequest request, HttpServletResponse response, Authentication authentication)
                throws ServletException, IOException {
            CurrentUser user = CurrentUser.of(authentication);
            _audit.record(user.name(), user.profile(), "login", null, "ok", request);
            super.onAuthenticationSuccess(request, response, authentication);
        }
    }

    static final class Failure implements AuthenticationFailureHandler {
        private final AuditService _audit;
        private final SimpleUrlAuthenticationFailureHandler _delegate = new SimpleUrlAuthenticationFailureHandler("/login?error");

        Failure(AuditService audit) {
            _audit = audit;
        }

        @Override
        public void onAuthenticationFailure(HttpServletRequest request, HttpServletResponse response, AuthenticationException exception)
                throws IOException, ServletException {
            _audit.record(null, null, "login", null, "failed: " + exception.getMessage(), request);
            _delegate.onAuthenticationFailure(request, response, exception);
        }
    }

    static final class Logout implements LogoutHandler {
        private final AuditService _audit;

        Logout(AuditService audit) {
            _audit = audit;
        }

        @Override
        public void logout(HttpServletRequest request, HttpServletResponse response, Authentication authentication) {
            if (authentication != null) {
                CurrentUser user = CurrentUser.of(authentication);
                _audit.record(user.name(), user.profile(), "logout", null, "ok", request);
            }
        }
    }
}
