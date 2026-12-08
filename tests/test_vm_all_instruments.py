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


_DICHROIC_PROBE = r"""
const rt = require('./scripts/templates/virtual_microscope_runtime.js');
const { ops, probes } = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const grid = rt.wavelengthGrid({ min_nm: 350, max_nm: 900, step_nm: 1 });
const out = {};
for (const [phase, wavelengths] of Object.entries(probes)) {
  const mask = rt.executeSpectralOps(ops[phase], grid);
  out[phase] = wavelengths.map((nm) => mask[grid.indexOf(nm)]);
}
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipIf(shutil.which("node") is None, "node is required to run the browser runtime")
class DichroicBandTests(unittest.TestCase):
    """Multiband dichroics are simulated from recorded bands, never from bare edges."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.payloads = _published_payloads()

    def _cube_position(self, instrument_id: str, element_id: str, position_id: str) -> dict:
        projection = self.payloads[instrument_id]["projections"]["virtual_microscope"]
        for cube in projection["stages"]["cube"]:
            for position in cube["positions"] if cube["id"] == element_id else []:
                if position["position_id"] == position_id:
                    return position
        raise AssertionError(f"{instrument_id} {element_id}/{position_id} not found")

    def _cube_dichroic_ops(self, instrument_id: str, element_id: str, position_id: str) -> dict:
        projection = self.payloads[instrument_id]["projections"]["virtual_microscope"]
        for cube in projection["stages"]["cube"]:
            if cube["id"] != element_id:
                continue
            for position in cube["positions"]:
                if position["position_id"] == position_id:
                    ops = position["spectral_ops"]
                    return {
                        phase: [op for op in ops[phase] if op.get("sub_role") == "dichroic"]
                        for phase in ("illumination", "detection")
                    }
        raise AssertionError(f"{instrument_id} {element_id}/{position_id} not found")

    def _probe(self, ops: dict, probes: dict) -> dict:
        proc = subprocess.run(
            ["node", "-e", _DICHROIC_PROBE],
            input=json.dumps({"ops": ops, "probes": probes}),
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)

    def test_quad_led_cube_reflects_excitation_and_transmits_emission(self) -> None:
        # Ti2-E MXR00753: excitation 378/474/554.5/635, emission windows 432/514.5/595.5.
        ops = self._cube_dichroic_ops("scope-nikon-eclipse-ti2-e", "upper_turret", "Pos_3")
        self.assertEqual([op["op"] for op in ops["illumination"]], ["dichroic_reflect"])
        passed = self._probe(ops, {"illumination": [474, 554, 635], "detection": [432, 515, 596]})
        blocked = self._probe(ops, {"illumination": [432, 515, 596], "detection": [474, 554, 635]})
        for value in passed["illumination"] + passed["detection"]:
            self.assertGreater(value, 0.9)
        for value in blocked["illumination"] + blocked["detection"]:
            self.assertLess(value, 0.1)

    def test_tirf_cube_reflects_laser_lines(self) -> None:
        # Ti2-E TRF89901-EMv2 dichroic reflects 482-493 and 556-566 nm. The cube
        # records no exciter or emitter, so the dichroic is checked on its own.
        ops = self._cube_position("scope-nikon-eclipse-ti2-e", "upper_turret", "Pos_1")["dichroic"]["spectral_ops"]
        self.assertEqual([op["op"] for op in ops["illumination"]], ["dichroic_reflect"])
        passed = self._probe(ops, {"illumination": [488, 561], "detection": [525, 600]})
        blocked = self._probe(ops, {"illumination": [525, 600], "detection": [488, 561]})
        for value in passed["illumination"] + passed["detection"]:
            self.assertGreater(value, 0.9)
        for value in blocked["illumination"] + blocked["detection"]:
            self.assertLess(value, 0.1)

    def test_bare_edges_are_flagged_not_simulated(self) -> None:
        from scripts.lightpath.spectral_ops import _spectral_ops_for_component

        ops = _spectral_ops_for_component({"component_type": "multiband_dichroic", "cutoffs_nm": [485, 560, 645]})
        for phase in ("illumination", "detection"):
            self.assertEqual(ops[phase][0]["op"], "passthrough")
            self.assertIn("cutoffs_nm", ops[phase][0]["unsupported_reason"])

    def test_unlabelled_bands_on_a_dichroic_are_flagged_not_simulated(self) -> None:
        # A plain `bands` list on a dichroic does not say whether the bands are
        # transmitted or reflected, and the two readings are opposites.
        from scripts.lightpath.spectral_ops import _spectral_ops_for_component

        ops = _spectral_ops_for_component(
            {"component_type": "multiband_dichroic", "bands": [{"center_nm": 520, "width_nm": 40}]})
        for phase in ("illumination", "detection"):
            self.assertEqual(ops[phase][0]["op"], "passthrough")
            self.assertIn("transmitted or reflected", ops[phase][0]["unsupported_reason"])

    def test_widefield_quad_dichroic_transmits_its_recorded_windows(self) -> None:
        # 3i CSU-W1 FF410/504/582/669-Di01: transmits 420-460, 510-531 nm.
        projection = self.payloads["scope-3i-csu-w1-spinning-disk"]["projections"]["virtual_microscope"]
        positions = [
            position
            for stage in projection["stages"].values()
            for element in stage
            if element["id"] == "widefield_dichroic"
            for position in element["positions"]
            if position["position_id"] == "Pos_1"
        ]
        self.assertEqual(len(positions), 1)
        ops = positions[0]["spectral_ops"]
        self.assertEqual([op["op"] for op in ops["detection"]], ["dichroic_transmit"])
        passed = self._probe(ops, {"detection": [440, 520], "illumination": [405, 488]})
        blocked = self._probe(ops, {"detection": [405, 488], "illumination": [440, 520]})
        for value in passed["illumination"] + passed["detection"]:
            self.assertGreater(value, 0.9)
        for value in blocked["illumination"] + blocked["detection"]:
            self.assertLess(value, 0.1)
