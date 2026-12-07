"""Select the trusted native agreement source for disposable SOVEREIGN TEST work."""

from hashlib import sha256
from importlib import import_module, metadata
from importlib.machinery import ModuleSpec, NamespaceLoader, PathFinder, SourceFileLoader
from importlib.util import cache_from_source, spec_from_file_location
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
_wallet_finder = None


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


class _WalletSourceLoader(SourceFileLoader):
    def __init__(self, name, path, expected_digest):
        super().__init__(name, str(path))
        self.expected_digest = expected_digest

    def get_code(self, fullname):
        raw = self.get_data(self.path)
        if fullname != self.name or sha256(raw).digest() != self.expected_digest:
            raise ImportError("wallet source at import differs from its authenticated release member")
        # Compile exactly the bytes whose hash was checked, regardless of any local bytecode cache.
        return self.source_to_code(raw, self.path)


class _WalletFinder:
    def __init__(self, root, digests):
        self.root = root
        self.digests = digests
        self.directories = {p.as_posix() for name in digests for p in Path(name).parents}

    def find_spec(self, fullname, path=None, target=None):
        if fullname.partition(".")[0] not in WALLET_PACKAGES:
            return None
        member = fullname.replace(".", "/")
        for filename, package in ((member + "/__init__.py", True), (member + ".py", False)):
            if filename in self.digests:
                source = self.root / filename
                loader = _WalletSourceLoader(fullname, source, self.digests[filename])
                locations = [str(source.parent)] if package else None
                return spec_from_file_location(fullname, source, loader=loader, submodule_search_locations=locations)
        if member in self.directories:
            spec = ModuleSpec(fullname, None, is_package=True)
            locations = [str(self.root / member)]
            spec.submodule_search_locations = locations
            # Keep the standard namespace resource reader on the authenticated directory as sys.path changes.
            spec.loader = NamespaceLoader(fullname, locations, lambda _name, _parent: None)
            return spec
        raise ModuleNotFoundError(f"module is outside the authenticated wallet inventory: {fullname}", name=fullname)


def _check_package_resolution(root, members):
    for name in WALLET_PACKAGES:
        directory = root / name
        spec = PathFinder.find_spec(name)
        locations = [] if spec is None else list(map(Path, spec.submodule_search_locations or ()))
        init = name + "/__init__.py"
        if locations != [directory]:
            raise ValueError("wallet package search path differs from the authenticated installation")
        if init in members:
            if type(spec.loader) is not SourceFileLoader or spec.origin != str(root / init):
                raise ValueError("wallet package import source differs from the authenticated installation")
        elif spec.origin is not None:
            raise ValueError("wallet namespace differs from the authenticated installation")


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
            if not isinstance(getattr(getattr(module, "__spec__", None), "loader", None), NamespaceLoader):
                raise ValueError("loaded wallet namespace has a foreign loader")
            continue  # qualification and some subpackages use PEP 420 namespace packages.
        source = expected.with_suffix(".py") if paths is None else expected / "__init__.py"
        if origin is None or Path(origin) != source or source.relative_to(root).as_posix() not in members:
            raise ValueError("loaded wallet module differs from the authenticated installation")
        spec = getattr(module, "__spec__", None)
        expected_cache = cache_from_source(str(source))
        if _wallet_finder is not None and (type(getattr(spec, "loader", None)) is not _WalletSourceLoader
                or spec.loader.expected_digest != _wallet_finder.digests[source.relative_to(root).as_posix()]):
            raise ValueError("loaded wallet module was not compiled by the authenticated wallet finder")
        if (type(getattr(spec, "loader", None)) not in (SourceFileLoader, _WalletSourceLoader)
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


def _bind_wallet_imports(root, digests):
    global _wallet_finder
    if _wallet_finder is None:
        if any(name.partition(".")[0] in WALLET_PACKAGES for name in sys.modules):
            raise ValueError("RC.13 wallet was already loaded before authenticated package binding; initialize before imports")
        _wallet_finder = _WalletFinder(root, digests)
        sys.meta_path.insert(0, _wallet_finder)
    elif not sys.meta_path or sys.meta_path[0] is not _wallet_finder or _wallet_finder.root != root:
        raise ValueError("authenticated wallet import lookup changed during this process")


def prepare_wallet_imports():
    """Authenticate the wallet and select source loading before embedding any native modules."""
    try:
        distribution = metadata.distribution("cryptogenesis-omega")
    except metadata.PackageNotFoundError as error:
        raise ValueError("install the official RC.13 wallet distribution") from error
    root = Path(distribution.locate_file("")).resolve(strict=True)
    members = _wallet_members(root)
    closure = sha256()
    digests = {}
    for name in members:
        digests[name] = sha256((root / name).read_bytes()).digest()
        closure.update(name.encode("utf-8") + b"\0" + digests[name])
    # In the published wheel this covers every member below the three wallet package roots.
    if distribution.version != "0.1.0" or len(members) != 810 or closure.hexdigest() != RC13_WALLET_SHA256:
        raise ValueError("installed wallet payload differs from the official RC.13 release")
    _check_package_resolution(root, digests)
    _select_source_loader()
    _verify_loaded_wallet(root, digests)
    _bind_wallet_imports(root, digests)
    return root, members


def prepare_cli_wallet_imports(arguments):
    # argparse accepts unambiguous long-option prefixes, including the option=value form.
    selected = None
    for index, arg in enumerate(arguments):
        if arg == "--":
            break
        option, equals, value = arg.partition("=")
        if len(option) > 2 and "--foundation-release".startswith(option):
            if equals:
                selected = value
            else:
                selected = arguments[index + 1] if index + 1 < len(arguments) else None
    if selected == "rc13":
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
