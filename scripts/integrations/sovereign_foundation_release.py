"""Select the trusted native agreement source for disposable SOVEREIGN TEST work."""

from hashlib import sha256
from importlib import import_module, metadata
from importlib.machinery import SourceFileLoader
from importlib.util import cache_from_source
import os
from pathlib import Path
import stat
import sys


RC12_SOURCE = "86b5dbd2a4f0d455a1c33411423fd4a91e31b2aa"
RC13_SOURCE = "8aa36391db8cadd0fc80e74527261f6de66e31f9"
RC13_WHEEL_SHA256 = "546d503338fc85fbc708fac860fb5c3200ec84e320d9cd40a20f8e56439eb5de"
RC13_WALLET_SHA256 = "eedb61c5e092a52982521503f2a60adc4254c73fd8984e403607f05f76ec7605"
WALLET_PACKAGES = ("cryptogenesis", "qualification", "sovereign_compute")
_prepared_before_import = False


def _wallet_members(root):
    members = []
    for package in WALLET_PACKAGES:
        directory = root / package
        if not directory.is_dir() or directory.is_symlink():
            raise ValueError("RC.13 wallet package directory differs from the official installation")
        for path in directory.rglob("*"):
            relative = path.relative_to(root)
            if "__pycache__" in relative.parts:
                continue
            if path.is_symlink():
                raise ValueError("RC.13 wallet installation contains a linked member")
            if path.is_dir():
                continue
            if not path.is_file():
                raise ValueError("RC.13 wallet installation contains a non-regular member")
            members.append(relative.as_posix())
    return sorted(members)


def _verify_loaded_wallet(root, members):
    for name, module in sys.modules.copy().items():
        parts = name.split(".")
        if parts[0] not in WALLET_PACKAGES or module is None:
            continue
        expected = root.joinpath(*parts)
        paths = getattr(module, "__path__", None)
        if paths is not None and list(map(Path, paths)) != [expected]:
            raise ValueError("loaded wallet package is outside the authenticated installation")
        origin = getattr(module, "__file__", None)
        if origin is None and paths is not None and not (expected / "__init__.py").exists():
            continue  # qualification and some subpackages use PEP 420 namespace packages.
        source = expected.with_suffix(".py") if paths is None else expected / "__init__.py"
        if origin is None or Path(origin) != source or source.relative_to(root).as_posix() not in members:
            raise ValueError("loaded wallet module differs from the authenticated installation")
        spec = getattr(module, "__spec__", None)
        expected_cache = cache_from_source(str(source))
        if (not isinstance(getattr(spec, "loader", None), SourceFileLoader)
                or getattr(module, "__cached__", None) != expected_cache or spec.cached != expected_cache
                or not Path(expected_cache).is_relative_to(Path(os.devnull))):
            raise ValueError("wallet module was loaded outside the authenticated source-only cache policy")


def _select_source_loader():
    global _prepared_before_import
    # A character device cannot have children. CPython cannot read or create bytecode at this prefix.
    if sys.implementation.name != "cpython" or not stat.S_ISCHR(os.stat(os.devnull).st_mode):
        raise ValueError("RC.13 requires CPython with a verified source-only bytecode cache policy")
    already_loaded = any(name.partition(".")[0] in WALLET_PACKAGES for name in sys.modules)
    early_start = sys._xoptions.get("pycache_prefix") == os.devnull
    if already_loaded and (sys.pycache_prefix != os.devnull or not (_prepared_before_import or early_start)):
        raise ValueError("unverified wallet bytecode cache policy; start Python with -B -X pycache_prefix=/dev/null")
    sys.pycache_prefix = os.devnull
    sys.dont_write_bytecode = True
    if not already_loaded:
        _prepared_before_import = True


def prepare_wallet_imports():
    """Authenticate the wallet and select source loading before embedding any native modules."""
    try:
        distribution = metadata.distribution("cryptogenesis-omega")
    except metadata.PackageNotFoundError as error:
        raise ValueError("install the official RC.13 wallet distribution") from error
    root = Path(distribution.locate_file("")).resolve(strict=True)
    members = _wallet_members(root)
    closure = sha256()
    for name in members:
        closure.update(name.encode("utf-8") + b"\0" + sha256((root / name).read_bytes()).digest())
    # In the published wheel this covers every member below the three wallet package roots.
    if distribution.version != "0.1.0" or len(members) != 810 or closure.hexdigest() != RC13_WALLET_SHA256:
        raise ValueError("installed wallet payload differs from the official RC.13 release")
    _select_source_loader()
    _verify_loaded_wallet(root, set(members))
    return root, members


def prepare_cli_wallet_imports(arguments):
    explicit = "--foundation-release=rc13" in arguments or any(
        flag == "--foundation-release" and value == "rc13" for flag, value in zip(arguments, arguments[1:]))
    if explicit:
        try:
            prepare_wallet_imports()
        except (OSError, ValueError) as error:
            raise SystemExit(f"SOVEREIGN TEST operation refused: {error}") from error


def verify_foundation_release(foundation_release="rc12", trusted_source=None):
    """RC.12 preserves historical verification. RC.13 requires an independent source and installed wallet."""
    if foundation_release == "rc12":
        if trusted_source not in (None, RC12_SOURCE):
            raise ValueError("trusted source differs from the selected RC.12 agreement profile")
        return {"release": "rc12", "source": RC12_SOURCE, "wheelSha256": None, "installedWalletMembers": 0}
    if foundation_release != "rc13" or trusted_source != RC13_SOURCE:
        raise ValueError("select the released RC.13 agreement profile and its exact independent trusted source")
    root, members = prepare_wallet_imports()
    for package in WALLET_PACKAGES:
        import_module(package)
    _verify_loaded_wallet(root, set(members))
    return {"release": "rc13", "source": RC13_SOURCE, "wheelSha256": RC13_WHEEL_SHA256,
            "installedWalletMembers": len(members)}
