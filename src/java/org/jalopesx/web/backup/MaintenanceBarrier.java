package org.jalopesx.web.backup;

import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.locks.ReentrantReadWriteLock;

import org.jalopesx.web.chat.ChatExceptions.Conflict;
import org.jalopesx.web.chat.ChatExceptions.ServiceUnavailable;
import org.springframework.stereotype.Component;

/** Drains active conversation mutations before a restore and rejects new mutations until the restore reaches a safe state. */
@Component
public class MaintenanceBarrier {

    private final ReentrantReadWriteLock _lock = new ReentrantReadWriteLock(true);
    private final AtomicBoolean _restorePending = new AtomicBoolean();

    public Guard beginMutation() {
        if (_restorePending.get() || !_lock.readLock().tryLock()) {
            throw new ServiceUnavailable("a restore is starting or running");
        }
        if (_restorePending.get()) {
            _lock.readLock().unlock();
            throw new ServiceUnavailable("a restore is starting or running");
        }
        return _lock.readLock()::unlock;
    }

    public Guard beginRestore() {
        if (!_restorePending.compareAndSet(false, true)) {
            throw new Conflict("a restore is already starting or running");
        }
        _lock.writeLock().lock();
        return () -> {
            _lock.writeLock().unlock();
            _restorePending.set(false);
        };
    }

    @FunctionalInterface
    public interface Guard extends AutoCloseable {
        @Override
        void close();
    }
}
