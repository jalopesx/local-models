package org.jalopesx.web.backup;

import org.springframework.stereotype.Component;

/** Maintenance mode: on while a restore runs (and after a failed restore, until an administrator restores again). */
@Component
public class MaintenanceMode {

    private volatile boolean _active;
    private volatile String _message = "";

    public boolean isActive() {
        return _active;
    }

    public String message() {
        return _message;
    }

    public void enter(String message) {
        _message = message;
        _active = true;
    }

    public void update(String message) {
        _message = message;
    }

    public void leave() {
        _active = false;
        _message = "";
    }
}
