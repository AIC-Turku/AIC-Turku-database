"""Every active instrument's real payload must load in the Virtual Microscope runtime.

Synthetic fixtures elsewhere test the runtime's logic; this test runs the
payloads the site actually publishes, so a record shape the runtime cannot
handle fails here instead of in a user's browser.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from scripts.dashboard.loaders import load_instruments, validated_instrument_selection
from scripts.lightpath.vm_payload import generate_virtual_microscope_payload
from scripts.validation.vocabulary import build_repository_vocabulary

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "tests" / "fixtures" / "vm_all_instruments.js"


def _published_payloads() -> dict[str, dict]:
    vocabulary = build_repository_vocabulary(REPO_ROOT)
    instrument_ids, _, _ = validated_instrument_selection(str(REPO_ROOT / "instruments"))
    instruments = load_instruments(str(REPO_ROOT / "instruments"))
    payloads = {}
    for instrument in instruments:
        if instrument.get("id") not in instrument_ids:
            continue
        # Same call as scripts/build_context.py, which feeds the published site.
        payloads[instrument["id"]] = generate_virtual_microscope_payload(
            instrument["canonical"], include_inferred_terminals=False, vocab=vocabulary
        )
    return payloads


@unittest.skipIf(shutil.which("node") is None, "node is required to run the browser runtime")
class VirtualMicroscopeAllInstrumentsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payloads = _published_payloads()
        proc = subprocess.run(
            ["node", str(SCRIPT)],
            input=json.dumps(cls.payloads),
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise AssertionError(f"runtime harness crashed:\n{proc.stderr}")
        cls.failures = json.loads(proc.stdout)

    def test_payloads_cover_active_instruments(self) -> None:
        self.assertGreater(len(self.payloads), 10)

    def test_every_instrument_loads(self) -> None:
        load_failures = [f"{f['id']}: {f['message']}" for f in self.failures if f["check"] == "load"]
        self.assertEqual(load_failures, [])

    def test_every_filter_cube_is_selectable_on_its_route(self) -> None:
        cube_failures = [
            f"{f['id']} {f['cube']}/{f['position']} on {f['route']}: {f['message']}"
            for f in self.failures
            if f["check"] == "cube_route"
        ]
        self.assertEqual(cube_failures, [])


if __name__ == "__main__":
    unittest.main()
