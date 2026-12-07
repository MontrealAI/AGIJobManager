"""Verify and permanently distribute the originally attested TEST receipt reader."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen

REPO = 'MontrealAI/AGIJobManager'
TAG = 'sovereign-receipts-v1.0.0'
MAIN = 'bd57283213a352bcdd0108356afbb3752d2e78a5'
PACKAGE = '81d9490a2da3cf59f8634ab247c158ffbe26fda3'
MANIFEST = '843e10d971722e5ca81fc8f904748f8de6eea5402f4687351462da39295fae7d'
MAIN_MANIFEST = 'db75ca674993b753174f94502690c4122cdf16a91584f0f384c7e5ee544a771f'
WORKFLOW = '.github/workflows/publish-sovereign-receipts-v1.yml'
SIGNER = REPO + '/.github/workflows/sovereign-receipts-release.yml'
ZIP = 'AGIJobManager-SOVEREIGN-Receipts-1.0.0.zip'
BUNDLE = 'provenance.sigstore.json'
DIGESTS = {ZIP: '98d283a6ae7a878015c5d222899e30cf7237846cf287f73072ddbe192d9a462f',
           'integrated-source.json': '5b9e1a66da1baf3da24015220d8173f616ac2936c89b32b38fb8fbcad5a26100',
           'qualification.json': '934897429dc50c06dec103cb6fa62c1bccf2eaf6855f30cac913a0f53ea1dde9',
           BUNDLE: 'd0297af987379fac06a4645ead3bee70913c068c11c13a4c39f7f6e43970e115'}
CHECKS = {'alpha-project-handoff', 'ci', 'current-state-release', 'discovery-lab-receiver', 'docs',
          'enterprise-receiver', 'mainnet-fork', 'manager-successor-source', 'pages', 'security-verification',
          'ui', 'publish-sovereign-receipts-v1'}
TITLE = 'SOVEREIGN TEST receipt reader 1.0.0'
NOTES = ('An offline reader for valueless SOVEREIGN TEST Job evidence. Lecteur hors ligne de reçus de tâches TEST sans valeur.\n\n'
         f'Original signed Manager source: {MAIN}. Reproducible package source: {PACKAGE}. '
         f'[Signed assembly](https://github.com/{REPO}/actions/runs/47749695432).\n\n'
         'Verify all downloads with SHA256SUMS. Verify each original subject with the detached provenance:\n\n'
         f'    gh attestation verify {ZIP} --bundle {BUNDLE} --repo {REPO} --signer-workflow {SIGNER} '
         f'--source-digest {MAIN} --source-ref refs/heads/main --deny-self-hosted-runners\n')
ROOT = Path(__file__).resolve().parents[2]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(*command, cwd=ROOT):
    return subprocess.check_output(command, cwd=cwd, timeout=240)


def prepare(output):
    output.mkdir()
    with tempfile.TemporaryDirectory() as temporary:
        source = Path(temporary) / 'original'
        run('git', 'clone', '--quiet', '--no-local', '--no-checkout', str(ROOT), str(source))
        run('git', 'config', 'gc.auto', '0', cwd=source)
        run('git', 'checkout', '--quiet', '--detach', MAIN, cwd=source)
        integrated = run(sys.executable, '-B', 'scripts/release/manager-successor-source.py', '--source', MAIN,
                         '--manifest-sha256', MAIN_MANIFEST, cwd=source)
        (output / 'integrated-source.json').write_bytes(integrated)
        run('git', 'checkout', '--quiet', '--detach', PACKAGE, cwd=source)
        report = run(sys.executable, '-I', 'scripts/release/sovereign-receipts-profile.py', '--source', PACKAGE,
                     '--manifest-sha256', MANIFEST, 'build', str(output / ZIP), cwd=source)
        (output / 'qualification.json').write_bytes(report)
    headers = {'Accept': 'application/vnd.github+json'}
    if os.environ.get('GH_TOKEN'):
        headers['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    request = Request(f'https://api.github.com/repos/{REPO}/attestations/sha256:{DIGESTS[ZIP]}', headers=headers)
    with urlopen(request, timeout=30) as response:
        records = json.load(response)['attestations']
    for record in records:
        encoded = (json.dumps(record['bundle'], sort_keys=True, separators=(',', ':')) + '\n').encode()
        if record['repository_id'] == 1142965004 and digest(encoded) == DIGESTS[BUNDLE]:
            (output / BUNDLE).write_bytes(encoded)
            break
    for name, expected in DIGESTS.items():
        require((output/name).is_file() and digest((output/name).read_bytes()) == expected, 'Original bytes differ: '+name)
        if name != BUNDLE:
            run('gh', 'attestation', 'verify', str(output/name), '--bundle', str(output/BUNDLE), '--repo', REPO,
                '--signer-workflow', SIGNER, '--source-digest', MAIN, '--source-ref', 'refs/heads/main',
                '--deny-self-hosted-runners')
    (output/'SHA256SUMS').write_text(''.join(f'{DIGESTS[n]}  {n}\n' for n in sorted(DIGESTS)), encoding='ascii')


def api(endpoint, method='GET', body=None, optional=False):
    args = ['gh', 'api', f'repos/{REPO}/{endpoint}', '--method', method]
    data = None
    if body is not None:
        args.extend(['--input', '-'])
        data = json.dumps(body).encode()
    result = subprocess.run(args, input=data, capture_output=True, timeout=60)
    if optional and result.returncode and b'HTTP 404' in result.stderr:
        return None
    if result.returncode:
        raise RuntimeError(f'GitHub {method} {endpoint} failed: {result.stderr.decode()[:250]}')
    return json.loads(result.stdout)


def validate_runs(runs, head):
    latest = {}
    for row in runs:
        path = row['path']
        if row['event'] == 'pull_request' and row['head_sha'] == head and path.startswith('.github/workflows/'):
            key = Path(path).stem
            if key not in latest or row['id'] > latest[key]['id']:
                latest[key] = row
    require(all(k in latest and latest[k]['conclusion'] == 'success' for k in CHECKS),
            'Required checks did not pass on the exact reviewed publisher')


def authorize():
    env = os.environ
    source = env.get('REVIEWED_PUBLISHER_SOURCE')
    require(env.get('GITHUB_REPOSITORY') == REPO and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and env.get('GITHUB_REF') == 'refs/heads/main' and env.get('GITHUB_WORKFLOW_REF') == REPO+'/'+WORKFLOW+'@refs/heads/main'
            and env.get('PUBLISH_CONFIRMATION') == 'PUBLISH_'+TAG, 'Requires the named manual main publisher')
    require(source == env.get('GITHUB_SHA') == run('git', 'rev-parse', 'HEAD').decode().strip()
            == api('git/ref/heads/main')['object']['sha'], 'Publisher must be the selected current main')
    pulls = api(f'commits/{source}/pulls?per_page=100')
    reviewed = [p for p in pulls if p['merged_at'] and p['merge_commit_sha'] == source and p['base']['ref'] == 'main'
                and p['head']['repo']['full_name'] == REPO]
    require(len(reviewed) == 1, 'Expected one merged publisher PR')
    head = reviewed[0]['head']['sha']
    require(run('git', 'rev-parse', head+'^{tree}') == run('git', 'rev-parse', source+'^{tree}'),
            'Merged publisher differs from the qualified PR')
    validate_runs(api(f'actions/runs?head_sha={head}&event=pull_request&per_page=100')['workflow_runs'], head)
    return source


def release_identity(record):
    require(record['tag_name'] == TAG and record['target_commitish'] == MAIN and record['name'] == TITLE
            and record['body'] == NOTES and record['prerelease'], 'Unexpected companion release identity')


def inspect_assets(assets, expected, complete=True):
    observed = {}
    for item in assets:
        name = item['name']
        require(name in expected and name not in observed and item['state'] == 'uploaded'
                and (item['size'], item['digest']) == expected[name], 'Unexpected release asset: '+name)
        observed[name] = item
    require(not complete or observed.keys() == expected.keys(), 'Incomplete release inventory')
    return observed


def publish(output):
    source = authorize()
    latest = api('releases/latest')['id']
    require(api('releases/tags/v1.20.2')['immutable'], 'Historical release identity is not protected')
    expected = {p.name: (p.stat().st_size, 'sha256:'+digest(p.read_bytes())) for p in output.iterdir()}
    require(set(expected) == set(DIGESTS) | {'SHA256SUMS'}, 'Unexpected prepared inventory')
    refpath = 'git/ref/tags/' + TAG
    if api(refpath, optional=True) is None:
        api('git/refs', 'POST', {'ref': 'refs/tags/'+TAG, 'sha': MAIN})
    ref = api(refpath)['object']
    require(ref['sha'] == MAIN and ref['type'] == 'commit', 'Companion tag must identify the originally attested main')
    metadata = {'tag_name': TAG, 'target_commitish': MAIN, 'name': TITLE, 'body': NOTES, 'draft': True,
                'prerelease': True, 'make_latest': 'false'}
    release = api('releases/tags/'+TAG, optional=True)
    if release is None:
        drafts = [r for r in api('releases?per_page=100') if r['tag_name'] == TAG]
        require(len(drafts) <= 1, 'Ambiguous companion drafts')
        release = drafts[0] if drafts else api('releases', 'POST', metadata)
    endpoint = 'releases/' + str(release['id'])
    release_identity(release)
    assets = endpoint + '/assets?per_page=100'
    if release['draft']:
        present = inspect_assets(api(assets), expected, complete=False)
        for name in sorted(expected.keys() - present.keys()):
            fresh = api(endpoint)
            release_identity(fresh)
            require(fresh['draft'], 'Refusing to upload to a published release')
            run('gh', 'release', 'upload', TAG, str(output/name), '--repo', REPO)
        inspect_assets(api(assets), expected)
        require(api('git/ref/heads/main')['object']['sha'] == source and api(refpath)['object']['sha'] == MAIN
                and api('releases/latest')['id'] == latest, 'Publication source or primary release changed')
        fresh = api(endpoint)
        release_identity(fresh)
        require(fresh['draft'], 'Expected the same verified draft')
        api(endpoint, 'PATCH', {'draft': False, 'prerelease': True, 'make_latest': 'false'})
    final = api(endpoint)
    release_identity(final)
    require(not final['draft'] and final['immutable'] and api('releases/latest')['id'] == latest
            and api(refpath)['object']['sha'] == MAIN, 'Published release identity or immutability differs')
    for name, item in inspect_assets(api(assets), expected).items():
        payload = run('gh', 'api', '-H', 'Accept: application/octet-stream', f'repos/{REPO}/releases/assets/{item["id"]}')
        require(payload == (output/name).read_bytes(), 'Published download differs: '+name)
    print(final['html_url'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('qualify', 'publish'))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / 'assets'
        prepare(folder)
        if args.mode == 'publish':
            publish(folder)
        else:
            print((folder/'SHA256SUMS').read_text(), end='')
