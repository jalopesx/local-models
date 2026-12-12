package org.jalopesx.web.backup;

import java.util.LinkedHashMap;
import java.util.Map;

import org.springframework.stereotype.Component;

/** Maintenance mode: on while a restore runs (and after a failed restore, until an administrator restores again). */
@Component
public class MaintenanceMode {

    /** Steps of a restore, shown on the maintenance page. */
    public static final String STEP_SAFETY_BACKUP = "safety-backup";
    public static final String STEP_RESTORE = "restore";
    public static final String STEP_RESTART = "restart";
    public static final String STEP_FAILED = "failed";

    private volatile boolean _active;
    private volatile String _message = "";
    private volatile String _step = "";
    private volatile String _startedBy = "";
    private volatile String _backup = "";

    public boolean isActive() {
        return _active;
    }

    public String message() {
        return _message;
    }

    public String step() {
        return _step;
    }

    public void enter(String message) {
        enter(message, "", "");
    }

    /** Starts maintenance mode for a restore: who started it and the date of the backup being restored. */
    public void enter(String message, String startedBy, String backup) {
        _message = message;
        _step = STEP_SAFETY_BACKUP;
        _startedBy = startedBy == null ? "" : startedBy;
        _backup = backup == null ? "" : backup;
        _active = true;
    }

    public void update(String message) {
        _message = message;
    }

    public void update(String step, String message) {
        _step = step;
        _message = message;
    }

    public void leave() {
        _active = false;
        _message = "";
        _step = "";
        _startedBy = "";
        _backup = "";
    }

    /** State for the status endpoints (readable by every signed-in user, also during maintenance). */
    public Map<String, Object> snapshot() {
        Map<String, Object> state = new LinkedHashMap<>();
        state.put("maintenance", _active);
        state.put("message", _message);
        state.put("step", _step);
        state.put("startedBy", _startedBy);
        state.put("backup", _backup);
        return state;
    }
}
