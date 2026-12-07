"""Exercise Manager's independent agreement-source selection and wallet identity controls."""

from hashlib import sha256
from pathlib import Path
from subprocess import run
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

    def test_clean_start_and_ordinary_preimport_cache_policy(self):
        prefix = f"import sys; sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n"
        imports = "import os, pathlib, sovereign_foundation_release as profiles\n"
        correct = ("profiles._select_source_loader()\nfrom cryptogenesis import codec\n"
                   "assert sys.pycache_prefix == os.devnull and sys.dont_write_bytecode\n"
                   "cache = pathlib.Path(codec.__cached__)\n"
                   "assert cache.is_relative_to(pathlib.Path(os.devnull)) and not cache.exists()\n"
                   "root = pathlib.Path(profiles.metadata.distribution('cryptogenesis-omega').locate_file('')).resolve()\n"
                   "profiles._verify_loaded_wallet(root, set(profiles._wallet_members(root)))\n")
        refused = ("from cryptogenesis import codec\n"
                   "try: profiles._select_source_loader()\n"
                   "except ValueError as e: assert 'bytecode cache policy' in str(e)\n"
                   "else: raise SystemExit('a conventional preimport unexpectedly qualified')\n")
        for options, body in (([], correct), (["-X", "pycache_prefix=/dev/null"], "from cryptogenesis import codec\n" + correct),
                              ([], refused)):
            with self.subTest(options=options, code=body):
                child = run([sys.executable, "-B", "-I", *options, "-c", prefix + imports + body],
                            capture_output=True, text=True, timeout=30)
                self.assertEqual(child.returncode, 0, child.stderr)

    def test_verified_cache_flags_alone_cannot_authenticate_prior_wallet_imports(self):
        helper = str(Path(__file__).resolve().parent)
        script = (f"import sys; sys.path.insert(0, {helper!r})\n"
                  "from pathlib import Path\nimport sovereign_foundation_release as profiles\n"
                  "from cryptogenesis import codec\n"
                  "profiles._select_source_loader()\n"
                  "try: profiles._bind_wallet_imports(Path(codec.__file__).parent.parent, {})\n"
                  "except ValueError as e: assert 'already loaded before authenticated package binding' in str(e)\n"
                  "else: raise SystemExit('a late source-only wallet import unexpectedly qualified')\n")
        child = run([sys.executable, "-B", "-I", "-X", "pycache_prefix=/dev/null", "-c", script],
                    capture_output=True, text=True, timeout=30)
        self.assertEqual(child.returncode, 0, child.stderr)

    def test_pending_packages_and_namespaces_checked_without_import(self):
        root = Path(profiles.metadata.distribution("cryptogenesis-omega").locate_file("")).resolve()
        members = set(profiles._wallet_members(root))
        profiles._check_package_resolution(root, members)
        for name in profiles.WALLET_PACKAGES:
            with self.subTest(name=name), TemporaryDirectory() as temporary:
                other = Path(temporary) / name
                other.mkdir()
                if f"{name}/__init__.py" in members:
                    (other / "__init__.py").touch()
                before = sys.modules.get(name)
                with patch.object(sys, "path", [temporary, *sys.path]):
                    with self.assertRaisesRegex(ValueError, "wallet package search path"):
                        profiles._check_package_resolution(root, members)
                self.assertIs(sys.modules.get(name), before)

    def test_qualified_submodules_compile_the_verified_source(self):
        root = Path(profiles.metadata.distribution("cryptogenesis-omega").locate_file("")).resolve()
        files = ("cryptogenesis/__init__.py", "cryptogenesis/codec.py", "qualification/checkpoint_sync.py")
        digests = {name: sha256((root / name).read_bytes()).digest() for name in files}
        finder = profiles._WalletFinder(root, digests)
        spec = finder.find_spec("cryptogenesis.codec", ["/unrelated/search/directory"])
        self.assertEqual(spec.origin, str(root / "cryptogenesis/codec.py"))
        self.assertIsNotNone(spec.loader.get_code("cryptogenesis.codec"))
        with self.assertRaisesRegex(ImportError, "authenticated release member"):
            # Use the unchanged published source with a mismatching expected digest. Do not execute it.
            profiles._WalletSourceLoader("cryptogenesis.codec", spec.origin, bytes(32)).get_code("cryptogenesis.codec")
        self.assertEqual(finder.find_spec("qualification").submodule_search_locations, [str(root / "qualification")])
        with self.assertRaisesRegex(ModuleNotFoundError, "authenticated wallet inventory"):
            finder.find_spec("cryptogenesis.unlisted_qualification_fixture")
        self.assertIsNone(finder.find_spec("json"))

    def test_official_native_namespace_resources_and_evm_readers(self):
        helper = str(Path(__file__).resolve().parent)
        script = f"import sys; sys.path.insert(0, {helper!r})\n" + """
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
import sovereign_foundation_release as profiles
root = Path(profiles.metadata.distribution("cryptogenesis-omega").locate_file("")).resolve()
rc13 = len(profiles._wallet_members(root)) == 810
if rc13:
    profiles.prepare_wallet_imports()
from sovereign_compute import evm_review, omega_evm
with TemporaryDirectory() as folder:
    if rc13:
        (Path(folder) / "qualification").mkdir()
        sys.path.insert(0, folder)
    paths = (files("qualification").joinpath("prague", "contracts.json"),
             files("qualification.prague").joinpath("contracts.json"))
    for path in paths:
        raw = path.read_bytes()
        assert path.is_file() and len(raw) == 5653
        assert sha256(raw).hexdigest() == "9a809b4d331bd710af5210158a0c696f52b21d8f3a6c15cbf3cf5d5ae42cc20b"
    assert evm_review._enrolled() and omega_evm._escrow()[1]
"""
        child = run([sys.executable, "-B", "-I", "-X", "pycache_prefix=/dev/null", "-c", script],
                    capture_output=True, text=True, timeout=30)
        self.assertEqual(child.returncode, 0, child.stderr)

    def test_every_accepted_release_option_spelling_prepares_before_import(self):
        for args in (["--foundation-release", "rc13"], ["--foundation-release=rc13"],
                     ["--found", "rc13"], ["--found=rc13"]):
            with self.subTest(args=args), patch.object(profiles, "prepare_wallet_imports") as prepare:
                profiles.prepare_cli_wallet_imports(args)
                prepare.assert_called_once_with()
        with patch.object(profiles, "prepare_wallet_imports") as prepare:
            profiles.prepare_cli_wallet_imports(["--foundation-release=rc13", "--foundation-release", "rc12"])
            profiles.prepare_cli_wallet_imports(["--", "--foundation-release=rc13"])
            prepare.assert_not_called()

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
