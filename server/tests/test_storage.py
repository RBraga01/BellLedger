import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from server.app import create_app
from server.storage import WatchAlreadyOpen, exclusive_watch_directory
from server.watch import Watch


class WatchFolderTests(unittest.TestCase):
    def test_two_services_cannot_restore_the_same_watch(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Path(folder)
            with TestClient(create_app(Watch(store))):
                with self.assertRaisesRegex(WatchAlreadyOpen, "--data-dir"):
                    with TestClient(create_app(Watch(store))):
                        self.fail("Second service started with the same watch folder")
                with TestClient(create_app(Watch(store / "other")), base_url="http://localhost") as other:
                    self.assertEqual(other.get("/api/watch").json()["state"], "idle")

    def test_lock_is_released_by_os_after_owning_process_ends(self):
        code = (
            "import sys; from pathlib import Path; from server.storage import exclusive_watch_directory; "
            "lock = exclusive_watch_directory(Path(sys.argv[1])); lock.__enter__(); "
            "print('locked', flush=True); sys.stdin.read()"
        )
        with tempfile.TemporaryDirectory() as folder:
            with subprocess.Popen([sys.executable, "-c", code, folder], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True) as child:
                try:
                    self.assertEqual(child.stdout.readline().strip(), "locked")
                    with self.assertRaises(WatchAlreadyOpen):
                        with exclusive_watch_directory(Path(folder)):
                            self.fail("Another process already holds the folder")
                finally:
                    child.kill()
                    child.wait(timeout=5)
            with exclusive_watch_directory(Path(folder)):
                self.assertTrue((Path(folder) / ".bellledger.lock").exists())
