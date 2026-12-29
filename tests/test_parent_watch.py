"""The engine must not outlive the app that started it."""
import subprocess
import sys
import time
import unittest

import tests._isolation  # noqa: F401
from sidecar.parent_watch import _alive, watch


class ParentWatchTests(unittest.TestCase):
    def test_a_running_process_is_alive_and_an_ended_one_is_not(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            self.assertTrue(_alive(proc.pid))
        finally:
            proc.kill()
            proc.wait()
        self.assertFalse(_alive(proc.pid))

    def test_the_callback_runs_once_the_parent_is_gone(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        gone = []
        watch(proc.pid, interval=0.1, on_gone=lambda: gone.append(True))
        proc.kill()
        proc.wait()
        deadline = time.time() + 5
        while not gone and time.time() < deadline:
            time.sleep(0.1)
        self.assertEqual(gone, [True])


if __name__ == "__main__":
    unittest.main()
