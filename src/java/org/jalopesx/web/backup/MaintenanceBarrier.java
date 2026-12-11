package org.jalopesx.web.backup;

import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.locks.Condition;
import java.util.concurrent.locks.ReentrantLock;

import org.jalopesx.web.chat.ChatExceptions.Conflict;
import org.jalopesx.web.chat.ChatExceptions.ServiceUnavailable;
import org.springframework.stereotype.Component;

/** Drains active conversation mutations before a restore and rejects new mutations until the restore reaches a safe state. */
@Component
public class MaintenanceBarrier {

    private final ReentrantLock _lock = new ReentrantLock(true);
    private final Condition _drained = _lock.newCondition();
    private boolean _restorePending;
    private int _activeMutations;

    public Guard beginMutation() {
        _lock.lock();
        try {
            if (_restorePending) {
                throw new ServiceUnavailable("a restore is starting or running");
            }
            _activeMutations++;
        } finally {
            _lock.unlock();
        }
        AtomicBoolean closed = new AtomicBoolean();
        return () -> {
            if (!closed.compareAndSet(false, true)) {
                return;
            }
            _lock.lock();
            try {
                _activeMutations--;
                if (_activeMutations == 0) {
                    _drained.signalAll();
                }
            } finally {
                _lock.unlock();
            }
        };
    }

    public Guard beginRestore() {
        _lock.lock();
        try {
            if (_restorePending) {
                throw new Conflict("a restore is already starting or running");
            }
            _restorePending = true;
            while (_activeMutations > 0) {
                _drained.awaitUninterruptibly();
            }
        } finally {
            _lock.unlock();
        }
        AtomicBoolean closed = new AtomicBoolean();
        return () -> {
            if (!closed.compareAndSet(false, true)) {
                return;
            }
            _lock.lock();
            try {
                _restorePending = false;
            } finally {
                _lock.unlock();
            }
        };
    }

    @FunctionalInterface
    public interface Guard extends AutoCloseable {
        @Override
        void close();
    }
}
