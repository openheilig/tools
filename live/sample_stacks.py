"""Sourced by GDB after starti. Stop only the owned inferior, never a PID by name."""
import os
import signal
import threading

import gdb


def sample():
    first = int(os.environ['SAMPLE_AFTER'])
    count = int(os.environ['SAMPLE_COUNT'])
    if first < 1 or count < 1:
        raise gdb.GdbError('sample delay and count must be positive')
    inferior = gdb.selected_inferior()
    fd = os.pidfd_open(inferior.pid)
    stops = []
    gdb.events.stop.connect(stops.append)
    try:
        for index in range(count):
            stops.clear()
            cancel = threading.Event()

            def interrupt(delay=first if index == 0 else 6):
                if not cancel.wait(delay):
                    signal.pidfd_send_signal(fd, signal.SIGSTOP)

            timer = gdb.Thread(target=interrupt)
            timer.start()
            try:
                # Synchronous resume returns only once GDB has processed the stop.
                gdb.execute('signal 0')
            finally:
                cancel.set()
                timer.join()
            if not stops or getattr(stops[-1], 'stop_signal', '') != 'SIGSTOP':
                raise gdb.GdbError('inferior exited or stopped unexpectedly before sample')
            print(f'===== SAMPLE {index} =====')
            gdb.execute('thread apply all bt 15')
    finally:
        gdb.events.stop.disconnect(stops.append)
        os.close(fd)


sample()
