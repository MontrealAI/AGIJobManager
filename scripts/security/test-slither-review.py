#!/usr/bin/env python3
"""Exercise the release gate with malformed or tampered analyzer evidence."""

import contextlib
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location("review", Path(__file__).with_name("verify-slither-review.py"))
REVIEW = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REVIEW)


class ReviewGateTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="slither-gate-test-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.out = self.root / "reports"
        self.out.mkdir()
        names = ["contracts/Manager.sol", "foundry.toml", "package-lock.json", "hardhat/package-lock.json", "hardhat/hardhat.config.js", "hardhat/compiler-optimizer.cjs", "config/compiler-optimizer-transition-v1.json", "scripts/security/slither-extended.config.json", "scripts/security/slither-reentrancy.config.json", "scripts/security/slither-all.config.json", "slither.config.json", "scripts/security/patch-openzeppelin-compiler.cjs", "scripts/security/openzeppelin-compiler-patches.json", "scripts/security/run-slither.sh", "scripts/security/run-slither-extended.sh", "scripts/security/run-slither-deterministic.py", "scripts/security/test-slither-deterministic.py"]
        for name in names:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("isolated gate test fixture\n")
        self.finding = {"id": "a" * 64, "check": "reentrancy-no-eth", "impact": "Medium", "confidence": "Medium"}
        self.baseline = {
            "schema": 1, "slither_version": "0.11.6",
            "source_sha256": {name: hashlib.sha256((self.root / name).read_bytes()).hexdigest() for name in names},
            "reports": {name: [dict(self.finding, rationale="Fixture rationale", evidence="Fixture evidence")] for name in ["slither-extended.json", "slither-reentrancy.json", "slither-all.json"]},
        }
        REVIEW.ROOT = self.root
        REVIEW.BASELINE = self.root / "baseline.json"
        self.write_baseline()
        for name in self.baseline["reports"]:
            (self.out / name).write_text(json.dumps({"success": True, "error": None, "results": {"detectors": [self.finding]}}))

    def write_baseline(self):
        REVIEW.BASELINE.write_text(json.dumps(self.baseline))

    def verify(self):
        with contextlib.redirect_stdout(io.StringIO()):
            REVIEW.verify(self.out)

    def rejects(self):
        with self.assertRaises((ValueError, KeyError, OSError, TypeError)):
            self.verify()

    def test_accepts_exact_reviewed_evidence(self):
        self.verify()

    def test_rejects_report_shape_errors(self):
        path = self.out / "slither-extended.json"
        valid = path.read_text()
        for payload in [[], None, {"success": False}, {"success": 1}, {"success": True, "error": "failed"}, {"success": True, "error": []}, {"success": True, "results": []}, {"success": True, "results": {"detectors": None}}]:
            with self.subTest(payload=payload):
                path.write_text(json.dumps(payload))
                self.rejects()
                path.write_text(valid)

    def test_rejects_ambiguous_json_and_nonstandard_numbers(self):
        path = self.out / "slither-extended.json"
        valid = path.read_text()
        for payload in [valid.replace('"success": true', '"success": false, "success": true'), valid.replace('"error": null', '"error": "failed", "error": null'), valid.replace('"error": null', '"error": NaN')]:
            with self.subTest(payload=payload):
                path.write_text(payload)
                self.rejects()
                path.write_text(valid)

    def test_rejects_changed_findings(self):
        path = self.out / "slither-extended.json"
        report = json.loads(path.read_text())
        cases = [[], [self.finding, self.finding], [dict(self.finding, id="b" * 64)], [dict(self.finding, impact="Low")], [dict(self.finding, confidence="High")], [dict(self.finding, id=None)], [None]]
        for findings in cases:
            with self.subTest(findings=findings):
                report["results"]["detectors"] = findings
                path.write_text(json.dumps(report))
                self.rejects()

    def test_rejects_source_and_dependency_drift(self):
        for name in ["contracts/Manager.sol", "package-lock.json", "foundry.toml", "hardhat/package-lock.json", "hardhat/hardhat.config.js", "hardhat/compiler-optimizer.cjs", "config/compiler-optimizer-transition-v1.json"]:
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_text()
                path.write_text(original + "changed")
                self.rejects()
                path.write_text(original)

    def test_successor_requires_exact_lock_pair_baseline_and_scan_rows(self):
        self.finding["description"] = "Reviewed description"
        for report_name in self.baseline["reports"]:
            self.baseline["reports"][report_name][0]["description"] = self.finding["description"]
            path = self.out / report_name
            data = json.loads(path.read_text())
            data["results"]["detectors"] = [self.finding]
            path.write_text(json.dumps(data))
        self.write_baseline()
        row = [[self.finding[k] for k in ("id", "check", "impact", "confidence", "description")]]
        row_hash = hashlib.sha256(json.dumps(row, separators=(",", ":")).encode()).hexdigest()
        for name in REVIEW.TOOLCHAIN_LOCKS:
            (self.root / name).write_text("reviewed successor lock")
        profile = {
            "predecessorReviewSha256": REVIEW.sha256(REVIEW.BASELINE),
            "selectedLockSha256": {name: REVIEW.sha256(self.root / name) for name in REVIEW.TOOLCHAIN_LOCKS},
            "qualification": {"reports": {name: {"entries": 1, "findingRowsSha256": row_hash}
                                          for name in self.baseline["reports"]}},
        }
        record = self.root / "successor.json"
        record.write_text(json.dumps(profile))
        with patch.object(REVIEW, "TOOLCHAIN_REVIEW", record), patch.object(REVIEW, "TOOLCHAIN_REVIEW_SHA256", REVIEW.sha256(record)):
            self.verify()
            report = self.out / "slither-all.json"
            original = report.read_text()
            report.write_text(original.replace("Reviewed description", "Unreviewed description"))
            self.rejects()
            report.write_text(original)
            lock = self.root / "package-lock.json"
            lock.write_text("isolated gate test fixture\n")
            self.rejects()
            lock.write_text("reviewed successor lock")
            REVIEW.BASELINE.write_text(REVIEW.BASELINE.read_text() + "\n")
            self.rejects()
            self.write_baseline()
            record.write_text(record.read_text() + "\n")
            self.rejects()

    def test_rejects_added_production_source(self):
        (self.root / "contracts/latest.sol").write_text("new production source")
        self.rejects()

    def test_rejects_unreviewed_baseline_structure(self):
        for key, value in [("schema", True), ("slither_version", "0.10.4"), ("reports", {})]:
            with self.subTest(key=key):
                original = self.baseline[key]
                self.baseline[key] = value
                self.write_baseline()
                self.rejects()
                self.baseline[key] = original
        self.write_baseline()

    def test_rejects_nontext_review_rationale(self):
        self.baseline["reports"]["slither-extended.json"][0]["rationale"] = ["not a documented rationale"]
        self.write_baseline()
        self.rejects()

    def test_rejects_missing_report(self):
        (self.out / "slither-reentrancy.json").unlink()
        self.rejects()

    def test_rejects_all_detector_drift_with_primary_reports_unchanged(self):
        path = self.out / "slither-all.json"
        valid = path.read_text()
        report = json.loads(valid)
        for findings in [[], [dict(self.finding, id="b" * 64)], [dict(self.finding, impact="Informational")]]:
            with self.subTest(findings=findings):
                report["results"]["detectors"] = findings
                path.write_text(json.dumps(report))
                self.rejects()
        path.write_text(valid)

    def test_rejects_all_detector_configuration_and_dependency_patch_drift(self):
        for name in ["scripts/security/slither-all.config.json", "scripts/security/patch-openzeppelin-compiler.cjs", "scripts/security/openzeppelin-compiler-patches.json", "scripts/security/run-slither-extended.sh", "scripts/security/run-slither-deterministic.py", "scripts/security/test-slither-deterministic.py"]:
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_text()
                path.write_text(original + "changed")
                self.rejects()
                path.write_text(original)


if __name__ == "__main__":
    unittest.main()
