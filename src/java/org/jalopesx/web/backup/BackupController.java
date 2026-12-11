package org.jalopesx.web.backup;

import java.util.List;
import java.util.Map;

import org.jalopesx.web.backup.BackupService.BackupRecord;
import org.jalopesx.web.backup.BackupService.RestoreRecord;
import org.jalopesx.web.audit.AuditService;
import org.jalopesx.web.chat.ChatExceptions.BadRequest;
import org.jalopesx.web.security.CurrentUser;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody;

import jakarta.servlet.http.HttpServletRequest;

/** Backups and restores (administrators only: /api/admin/** in SecurityConfig). */
@RestController
@RequestMapping("/api/admin")
public class BackupController {

    /** Text the administrator must type to confirm a restore. */
    static final String RESTORE_CONFIRMATION = "RESTORE";

    private final BackupService _backups;
    private final MaintenanceMode _maintenance;
    private final AuditService _audit;

    public BackupController(BackupService backups, MaintenanceMode maintenance, AuditService audit) {
        _backups = backups;
        _maintenance = maintenance;
        _audit = audit;
    }

    @GetMapping("/backups")
    public List<BackupRecord> list() {
        return _backups.list();
    }

    @PostMapping("/backups")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public BackupRecord create(Authentication authentication, HttpServletRequest request) {
        return _backups.startBackup(CurrentUser.of(authentication), request.getRemoteAddr());
    }

    @GetMapping("/backups/{id}/download")
    public ResponseEntity<StreamingResponseBody> download(Authentication authentication, @PathVariable long id, HttpServletRequest request) {
        BackupRecord backup = _backups.get(id);
        CurrentUser user = CurrentUser.of(authentication);
        if (!"completed".equals(backup.status())) {
            throw new org.jalopesx.web.chat.ChatExceptions.Conflict("only a completed backup can be downloaded");
        }
        _audit.record(user.name(), user.profile(), "backup download", backup.folder(), "ok", request);
        StreamingResponseBody body = out -> _backups.writeZip(backup, out);
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=\"" + backup.folder() + ".zip\"")
                .contentType(MediaType.parseMediaType("application/zip"))
                .body(body);
    }

    @PostMapping("/backups/{id}/restore")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public Map<String, Object> restore(Authentication authentication, @PathVariable long id, @RequestBody RestoreRequest request, HttpServletRequest http) {
        if (request == null || !RESTORE_CONFIRMATION.equals(request.confirmation())) {
            throw new BadRequest("type " + RESTORE_CONFIRMATION + " to confirm the restore");
        }
        _backups.startRestore(CurrentUser.of(authentication), id, http.getRemoteAddr());
        return status();
    }

    @GetMapping("/restores")
    public List<RestoreRecord> restores() {
        return _backups.restores();
    }

    @GetMapping("/restores/current")
    public Map<String, Object> status() {
        Map<String, Object> status = _maintenance.snapshot();
        status.put("running", _backups.isRunning());
        return status;
    }

    public record RestoreRequest(String confirmation) {
    }
}
