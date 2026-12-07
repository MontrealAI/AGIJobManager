#!/usr/bin/env python3
"""Build and verify the separately versioned SOVEREIGN TEST receipt reader."""

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import runpy
import subprocess
from zipfile import BadZipFile, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[2]
PROFILE = "manager-sovereign-receipts-v1"
VERSION = "1.0.0"
BASE = "d6acab622698e44254f78a5e0b7e1023c223457e"
BASE_TREE = "d076fbe81b6b042cd2f6098bdc709d8096361d08"
REPOSITORY = "MontrealAI/AGIJobManager"
MANIFEST = "config/manager-sovereign-receipts-v1.json"
WORKFLOW = ".github/workflows/sovereign-receipts-release.yml"
BUILDER = "scripts/release/sovereign-receipts-profile.py"
ARTIFACT_INPUTS = (
    "LICENSE",
    "docs/OPERATIONS/SOVEREIGN_TESTNET.md",
    "scripts/integrations/sovereign-testnet-receipt.mjs",
    "scripts/integrations/sovereign-testnet-receipt.test.mjs",
)
HISTORICAL = {
    "config/manager-discovery-release-v1.json": "d01d2a95d9422388775b36bf781cb73b661bcad7b65ac6066566a20b779b52db",
    "scripts/release/discovery-release-profile.py": "263bf2baea438518ed674bafbe99e2164b65c107c74f5732274d6580ee85f563",
}
MAX_ARCHIVE = 2_000_000

common = runpy.run_path(str(Path(__file__).with_name("release_common.py")))
require, sha, strict_json = (common[name] for name in ("require", "sha", "strict_json"))
read_bounded = common["read_bounded"]


def git(*arguments):
    return subprocess.check_output(
        ["git", *arguments], cwd=ROOT, env={**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"},
    )


def source_archive(source, expected_manifest_sha):
    require(common["valid_sha"](source) and git("rev-parse", "HEAD").decode().strip() == source,
            "Check out the selected full source commit")
    require(git("rev-parse", BASE + "^{tree}").decode().strip() == BASE_TREE, "Historical Manager tree differs")
    allowed = {MANIFEST, WORKFLOW, BUILDER, *ARTIFACT_INPUTS} - {"LICENSE"}
    observed = git("diff", "--name-status", "--no-renames", "-z", BASE, source).decode("utf-8").split("\0")
    expected = {("A", name) for name in allowed}
    require(observed[-1] == "" and len(observed) == len(expected) * 2 + 1
            and set(zip(observed[::2], observed[1::2])) == expected,
            "Candidate must add only the reviewed receipt profile and package files")

    def regular(path):
        entry = git("ls-tree", source, "--", path).decode("utf-8")
        require(entry.startswith("100644 blob ") and entry.endswith("\t" + path + "\n"),
                "Release input must be an ordinary Git file: " + path)
        return git("show", f"{source}:{path}")

    for path, expected_sha in HISTORICAL.items():
        require(sha(regular(path)) == expected_sha, "Historical release policy differs: " + path)
    require(read_bounded(ROOT / BUILDER, maximum=MAX_ARCHIVE) == regular(BUILDER),
            "Running profile differs from the pinned source")
    manifest = regular(MANIFEST)
    require(sha(manifest) == expected_manifest_sha, "Release profile SHA-256 differs from the selected pin")
    files = {path: regular(path) for path in ARTIFACT_INPUTS}
    require(strict_json(manifest) == {
        "schema": "agijobmanager/sovereign-receipts/v1", "repository": REPOSITORY,
        "profile": PROFILE, "version": VERSION, "baseCommit": BASE, "baseTree": BASE_TREE,
        "historicalProfileSha256": HISTORICAL, "files": {name: sha(data) for name, data in files.items()},
    }, "Versioned receipt profile does not match its exact package inputs")
    receipt = {"profile": PROFILE, "version": VERSION, "scope": "offline valueless receipt inspection",
               "repository": REPOSITORY, "sourceCommit": source,
               "sourceTree": git("rev-parse", "HEAD^{tree}").decode().strip(),
               "manifestSha256": expected_manifest_sha, "verifierSha256": sha(regular(BUILDER))}
    return receipt, {**files, MANIFEST: manifest,
                     "SOURCE.json": (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode("ascii")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    actions = parser.add_subparsers(dest="action", required=True)
    build = actions.add_parser("build")
    build.add_argument("archive", type=Path)
    verify = actions.add_parser("verify")
    verify.add_argument("archive", type=Path)
    verify.add_argument("--archive-sha256", required=True)
    args = parser.parse_args()
    try:
        receipt, files = source_archive(args.source, args.manifest_sha256)
        if args.action == "build":
            with ZipFile(args.archive, "x") as archive:
                # The default ZIP epoch makes repeated builds byte-identical.
                for name, data in sorted(files.items()):
                    archive.writestr(ZipInfo(name), data)
        received = read_bounded(args.archive, maximum=MAX_ARCHIVE)
        digest = sha(received)
        if args.action == "verify":
            require(digest == args.archive_sha256, "Package SHA-256 differs from the selected pin")
        with ZipFile(BytesIO(received)) as archive:
            require(sorted(archive.namelist()) == sorted(files), "Receipt package inventory differs")
            for name, data in files.items():
                require(archive.getinfo(name).file_size == len(data) and archive.read(name) == data,
                        "Receipt package bytes differ: " + name)
        print(json.dumps({**receipt, "archiveSha256": digest, "archiveBytes": len(received)}, sort_keys=True))
    except (BadZipFile, OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
