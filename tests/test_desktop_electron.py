"""Desktop shell (Electron, TypeScript) and packaging contracts."""
import _isolation  # noqa: F401  (must precede app imports; see tests/_isolation.py)

import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class DesktopShellTests(unittest.TestCase):
    def test_installer_ships_the_engine_and_notices_and_keeps_user_data(self):
        build = json.loads(read("electron", "package.json"))["build"]
        shipped = {item["to"] for item in build["extraResources"]}
        self.assertTrue({"sidecar", "THIRD_PARTY_NOTICES.txt", "LICENSE"} <= shipped)
        self.assertFalse(build["nsis"]["deleteAppDataOnUninstall"])
        self.assertFalse(build["nsis"]["perMachine"])  # installs for the user, no administrator rights

    def test_window_is_locked_down(self):
        main = read("electron", "src", "main.ts")
        for setting in ("contextIsolation: true", "sandbox: true", "nodeIntegration: false"):
            self.assertIn(setting, main)
        self.assertIn("setPermissionRequestHandler", main)
        self.assertIn("will-navigate", main)

    def test_engine_gets_its_token_from_the_environment_and_ends_with_the_app(self):
        engine = read("electron", "src", "engine.ts")
        self.assertIn("INTERVIEWIQ_TOKEN: token", engine)
        self.assertIn("--parent-pid", engine)
        self.assertIn("windowsHide: true", engine)
        self.assertNotIn("--token", engine)

    def test_packaging_script_bundles_what_the_sidecar_reads(self):
        script = read("scripts", "build_sidecar.py")
        for resource in ("frontend", "keyword_synonyms.json", "rubrics"):
            self.assertIn(resource, script)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "scripts", "sidecar_entry.py")))

    def test_direct_launch_batch_file(self):
        bat = read("launch.bat")
        self.assertIn("sidecar.server", bat)
        self.assertIn("http://127.0.0.1:8000", bat)

    def test_the_go_shell_is_gone(self):
        for name in ("main.go", "app.go", "go.mod", "wails.json"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, name)), name)

    def test_react_port_scaffold_has_its_pages(self):
        for page in ("Step1Upload", "Step2FitReport", "Step3QuestionBank", "Step4OnlineTest", "Step5Results", "Step6Curriculum"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, "frontend", "src", "pages", page + ".tsx")), page)


if __name__ == "__main__":
    unittest.main()
