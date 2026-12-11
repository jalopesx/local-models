package org.jalopesx.web.backup;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.assertNull;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import org.jalopesx.web.backup.MaintenanceBarrier.Guard;
import org.jalopesx.web.chat.ChatExceptions.ServiceUnavailable;
import org.junit.jupiter.api.Test;

class MaintenanceBarrierTest {

    @Test
    void restoreDrainsActiveMutationsAndRejectsNewOnes() throws Exception {
        MaintenanceBarrier barrier = new MaintenanceBarrier();
        Guard activeTurn = barrier.beginMutation();
        CountDownLatch restoreAcquired = new CountDownLatch(1);
        CountDownLatch finishRestore = new CountDownLatch(1);
        Thread restore = Thread.ofVirtual().start(() -> {
            try (Guard ignored = barrier.beginRestore()) {
                restoreAcquired.countDown();
                finishRestore.await();
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        });

        assertTrue(!restoreAcquired.await(100, TimeUnit.MILLISECONDS), "the restore waits for the active turn");
        assertThrows(ServiceUnavailable.class, barrier::beginMutation, "new mutations are rejected while the restore waits");
        AtomicReference<Throwable> closeFailure = new AtomicReference<>();
        Thread turnWorker = Thread.ofVirtual().start(() -> {
            try {
                activeTurn.close();
                activeTurn.close(); // Guards are safe to close again from asynchronous cleanup paths.
            } catch (Throwable e) {
                closeFailure.set(e);
            }
        });
        turnWorker.join(2000);
        assertNull(closeFailure.get(), "a mutation acquired by the request thread can be released by its worker thread");
        assertTrue(restoreAcquired.await(2, TimeUnit.SECONDS), "the restore starts after the active turn drains");
        assertThrows(ServiceUnavailable.class, barrier::beginMutation, "mutations are rejected during the restore");
        finishRestore.countDown();
        restore.join(2000);

        try (Guard ignored = barrier.beginMutation()) {
            // Mutations resume only after the restore guard closes.
        }
    }
}
