"""Qualify the exact Manager source and optional native companions against the accepted Manager baseline."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess

from release_common import require, sha, strict_json, valid_sha

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = 'config/manager-successor-source-v1.json'
BASE = 'd6acab622698e44254f78a5e0b7e1023c223457e'
BASE_TREE = 'd076fbe81b6b042cd2f6098bdc709d8096361d08'
TAG_SOURCE = '5d5670df9dbbc79da115e0a44b71989f34df58c1'
TAG_TREE = 'c880b32db076bd7a1d41bf344a1cd7cf8ecef5bc'
PROJECTS = {'nativeWork', 'nativeReceipts'}
PRESERVATION = 'scripts/release/run-discovery-preservation.py'
PROTECTED = {PRESERVATION, 'config/manager-discovery-release-v1.json', 'scripts/release/discovery-release-profile.py',
             '.github/workflows/publish-discovery-v1.yml', 'scripts/release/release_common.py'}


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null', GIT_NO_REPLACE_OBJECTS='1',
               GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0')
    return subprocess.check_output(['git', '-C', str(root), '-c', 'core.fsmonitor=false',
                                   '-c', 'core.hooksPath=/dev/null', '-c', 'protocol.allow=never',
                                   *args], env=env)


def tree(root, source):
    result = {}
    for row in git(root, 'ls-tree', '-rz', source).split(b'\0'):
        if not row:
            continue
        metadata, name = row.split(b'\t', 1)
        mode, kind, oid = metadata.decode('ascii').split()
        require(kind == 'blob', 'Unsupported source object')
        result[name.decode('utf-8')] = [mode, oid]
    return result


def qualify(root, source, pin):
    require(valid_sha(source), 'Expected a full source commit')
    for revision, expected in [(BASE, BASE_TREE), (TAG_SOURCE, TAG_TREE)]:
        require(git(root, 'rev-parse', revision + '^{tree}').decode().strip() == expected,
                'Historical Manager commit and tree differ')
    git(root, 'merge-base', '--is-ancestor', TAG_SOURCE, BASE)
    git(root, 'merge-base', '--is-ancestor', BASE, source)
    raw_manifest = git(root, 'show', source + ':' + MANIFEST)
    require(sha(raw_manifest) == pin, 'Successor source manifest digest differs')
    spec = strict_json(raw_manifest)
    require(set(spec) == {'schema', 'base', 'required', 'companions'} and
            spec['schema'] == 'manager.successor-source.v1' and spec['base'] == BASE and
            set(spec['companions']) == PROJECTS, 'Unexpected successor profile')
    baseline, selected = tree(root, BASE), tree(root, source)
    changes = {path: selected.get(path) for path in baseline.keys() | selected.keys()
               if baseline.get(path) != selected.get(path)}
    require(not PROTECTED.intersection(changes), 'Historical Manager integrity or publication policy changed')
    expected = dict(spec['required'])
    manifest_entry = changes.get(MANIFEST)
    require(manifest_entry and manifest_entry[0] == '100644' and MANIFEST not in expected,
            'Expected the separate versioned source manifest')
    expected[MANIFEST] = manifest_entry
    seen, present = set(expected), []
    for project, files in sorted(spec['companions'].items()):
        require(files and not seen.intersection(files) and not baseline.keys() & files.keys(),
                'Companion profiles must define disjoint additions')
        seen.update(files)
        if changes.keys() & files.keys():
            expected.update(files)
            present.append(project)
    require(changes == expected, 'Successor source differs from the complete versioned inventory')
    return {'sourceCommit': source, 'sourceTree': git(root, 'rev-parse', source + '^{tree}').decode().strip(),
            'versionedSourceManifestSha256': pin, 'acceptedManagerBaseline': BASE, 'historicalV1202': TAG_SOURCE,
            'changedFiles': len(expected), 'includedCompanions': present}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--pages', type=Path, help='also verify the generated website and preserved historical routes')
    args = parser.parse_args()
    require(git(ROOT, 'rev-parse', 'HEAD').decode().strip() == args.source, 'Wrong qualification checkout')
    historic = runpy.run_path(str(ROOT / 'scripts/release/discovery-release-profile.py'))
    historic['git_checkout'](ROOT, args.source, git(ROOT, 'rev-parse', args.source + '^{tree}').decode().strip(),
                             ancestor=(BASE, BASE_TREE))
    receipt = qualify(ROOT, args.source, args.manifest_sha256)
    if args.pages:
        legacy = runpy.run_path(str(ROOT / PRESERVATION))
        legacy['validate_pages'](ROOT, args.pages, args.source)
        legacy['historical_pages'](ROOT, args.pages, args.source)
        receipt['verifiedPages'] = True
    print(json.dumps(receipt, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from exc
