"""Exercise Manager's independent agreement-source selection and wallet identity controls."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
import unittest
from unittest.mock import patch

import sovereign_foundation_release as profiles


class ReleaseProfileTests(unittest.TestCase):
    def test_historical_default_never_claims_an_authenticated_runtime(self):
        expected = {"release": "rc12", "source": profiles.RC12_SOURCE, "wheelSha256": None,
                    "installedWalletMembers": 0}
        self.assertEqual(profiles.verify_foundation_release(), expected)
        self.assertEqual(profiles.verify_foundation_release("rc12", profiles.RC12_SOURCE), expected)

    def test_explicit_independent_source(self):
        for release, source in (("rc13", None), ("rc13", profiles.RC12_SOURCE),
                                ("rc12", profiles.RC13_SOURCE), ("rc13", "0" * 40),
                                ("rc13", profiles.RC13_SOURCE.upper()), ("other", None)):
            with self.subTest(release=release, source=source), self.assertRaisesRegex(ValueError, "source"):
                profiles.verify_foundation_release(release, source)

    def test_wrong_payload_and_linked_member_refused(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in profiles.WALLET_PACKAGES:
                (root / name).mkdir()
                (root / name / "__init__.py").write_text("# fixture\n", encoding="utf-8")
            with patch.object(profiles.metadata, "distribution") as distribution:
                distribution.return_value.version = "0.1.0"
                distribution.return_value.locate_file.return_value = root
                with self.assertRaisesRegex(ValueError, "payload differs"):
                    profiles.verify_foundation_release("rc13", profiles.RC13_SOURCE)
                (root / "cryptogenesis/linked.py").symlink_to(root / "cryptogenesis/__init__.py")
                with self.assertRaisesRegex(ValueError, "linked member"):
                    profiles.verify_foundation_release("rc13", profiles.RC13_SOURCE)

    def test_shadowed_wallet_module_refused(self):
        root = Path(profiles.metadata.distribution("cryptogenesis-omega").locate_file("")).resolve()
        name = "cryptogenesis.shadow_fixture"
        other = ModuleType(name)
        other.__file__ = str(root.parent / "shadow_fixture.py")
        with patch.dict(sys.modules, {name: other}):
            with self.assertRaisesRegex(ValueError, "loaded wallet module differs"):
                profiles._verify_loaded_wallet(root, set(profiles._wallet_members(root)))


if __name__ == "__main__":
    unittest.main()
