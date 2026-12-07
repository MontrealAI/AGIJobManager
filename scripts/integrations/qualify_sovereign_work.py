"""Exercise four product entry points against disposable RC.12 TEST histories."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory

from cryptogenesis.wallet import read_json, write_json
from qualification.checkpoint_sync import state_head
from qualification.frontier_capture_campaign import Trial, commit
from sovereign_compute import frontier_capture as capture

import sovereign_work


def invoke(args, *, cwd, refused=False):
    result = run(args, check=False, cwd=cwd, capture_output=True, timeout=120)
    details = result.stderr.decode("utf-8", errors="replace")
    if (result.returncode != 0) != bool(refused) or (refused and refused not in details):
        raise RuntimeError(f"unexpected exit {result.returncode}: {details}")
    return result.stdout


def save(path, data):
    with path.open("xb") as out:
        out.write(data)
    return path


def alpha_fixture(alpha, root):
    raw = invoke(["node", "--input-type=module", "-e", r"""
import { createJoinMission, runJoinExperiment } from './examples/successor-alpha/engine.mjs';
import { createProject, appendCycle } from './examples/successor-alpha/project.mjs';
import { createNativeHandoff } from './examples/successor-alpha/continuity.mjs';
import { computeInstalledSourceHash } from './examples/successor-alpha/native-cli.mjs';
const sourceHash = await computeInstalledSourceHash();
const mission = createJoinMission({
    leftCsv: 'sku,name\nA,left\nA,same\nB,missing\n',
    rightCsv: 'key,name\nA,same\nA,right\nC,missing\n',
    leftKey: 'sku', rightKey: 'key',
});
const project = appendCycle(createProject({ name: 'Test catalog reconciliation' }),
    { mission, result: await runJoinExperiment(mission), sourceHash });
process.stdout.write(await createNativeHandoff(project, {
    route: 'AGIALPHA', sourceHash, rights: {
        dataClass: 'synthetic', source: 'Disposable TEST catalog', license: 'Apache-2.0',
    }, owner: 'test-owner', reviewMinutes: 10,
}));
"""], cwd=alpha)
    return save(root / "alpha-handoff.json", raw)


def sponsor_terms(trial, work_order):
    return {
        "chainId": trial.chain.chain_id, "workOrderSha256": sha256(work_order.read_bytes()).hexdigest(),
        "sponsor": "sponsor-0", "worker": "worker-0", "reviewer": "reviewer-0", "arbiter": "arbiter",
        "amount": "11", "expires": "40",
        "policy": {
            "schema": capture.POLICY, "classes": ["A", "B"],
            **{field: commit(field, "exact catalog fixture; independently recompute reviewed bytes")
               for field in ("criterion", "baseline", "method", "trust", "disputes")},
            "limits": {"evidence_bytes": 262_144, "verification_cpu_ms": 60_000},
        },
        "rights": {
            "schema": capture.RIGHTS, "mode": "controlled", "asset": None,
            **{field: commit(field, "disposable local TEST run; synthetic input")
               for field in ("attribution", "licence", "operations", "ownership", "revenue")},
        },
    }


def scenario(folder, work_order, handoff, alpha, fleet, *, sponsor_bound, refund=False):
    folder.mkdir()
    trial = Trial(folder / "history", sponsor_bound=sponsor_bound)
    pin = folder / "observer-head.json"
    manager = Path(sovereign_work.__file__).resolve()
    alpha_cli = alpha / "examples/successor-alpha/native-cli.mjs"
    write_json(folder / "terms.json", sponsor_terms(trial, work_order))

    def call(name, *args, refused=False):
        write_json(pin, state_head(trial.chain), replace=True)
        output = folder / (name + ".json")
        invoke([sys.executable, str(manager), "--history", str(trial.directory), "--head", str(pin),
                "--order", str(work_order), "--out", str(output), *map(str, args)], cwd=folder, refused=refused)
        return None if refused else output

    def certify(phase, *options):
        proposal = call(phase, "prepare", job, phase, *options)
        return trial.certify(read_json(proposal))

    job = call("job", "create", folder / "terms.json")
    agreement = read_json(job)["agreement"]
    route = capture.BOUND_ROUTE if sponsor_bound else capture.ROUTE
    assert agreement["route"] == route
    commission = certify("commission")
    call("duplicate", "prepare", job, "commission", refused="Job requires a new ID")
    assert not (folder / "duplicate.json").exists()
    if refund:
        refs = {"commission": commission, "resolution": certify("cancel")}
        write_json(folder / "references.json", refs)
        record = read_json(call("proof", "prove", job, folder / "references.json"))
        assert record["status"] == "refunded" and record["accounting"]["refunded"] == 11
        return {"route": route, "result": "refunded", "blocks": trial.chain.height, "refund": 11}

    returned = folder / "alpha-return.json"
    invoke(["node", str(alpha_cli), str(handoff), str(returned)], cwd=folder)
    manifest = save(folder / "manifest.json", invoke(
        ["node", str(alpha_cli), "sovereign-evidence", str(handoff), str(returned)], cwd=folder))
    fleet_cmd = ["node", str(fleet / "engineering/sovereign/review.mjs"), str(alpha_cli),
                 str(work_order), str(handoff), str(returned)]
    review = save(folder / "fleet-review.json", invoke([*fleet_cmd, str(manifest)], cwd=folder))
    altered = json.loads(manifest.read_bytes())
    altered["artifactSha256"]["exact-result.json"] = "0" * 64
    forged = save(folder / "altered.json", json.dumps(altered).encode())
    invoke([*fleet_cmd, str(forged)], cwd=folder, refused="SOVEREIGN_RECOMPUTATION_MISMATCH")
    packet = call("delivery", "open", job, manifest)
    submitted = certify("submit", "--packet", packet)
    call("unreviewed", "prepare", job, "settle", refused="Job escrow is not eligible")
    report = json.loads(review.read_bytes())
    report["workOrderSha256"] = "0" * 64
    forged_review = save(folder / "altered-review.json", json.dumps(report).encode())
    call("swapped-review", "verdict", job, packet, forged_review, "approve", refused="does not match the exact work order")
    verdict = call("decision", "verdict", job, packet, review, "approve")
    proof_options = ("--packet", packet, "--verdict", verdict)
    refs = {"commission": commission, "submit": submitted,
            "review": certify("review", *proof_options), "accept": certify("accept", *proof_options),
            "settle": certify("settle")}
    write_json(folder / "references.json", refs)
    record = read_json(call("proof", "prove", job, folder / "references.json", *proof_options))
    assert record["status"] == "settled" and record["accounting"]["paid"] == 11
    assert record["accounting"]["reserved"] == 0
    call("repeat-payment", "prepare", job, "settle", refused="Job escrow already resolved")
    return {"route": route, "result": "settled", "blocks": trial.chain.height, "paid": 11,
            "negative_controls": ["duplicate commission", "changed artifact manifest", "unreviewed settlement",
                                  "swapped Fleet report", "duplicate settlement"]}


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("alpha", "jobs", "fleet"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    alpha, jobs, fleet = (path.resolve(strict=True) for path in (args.alpha, args.jobs, args.fleet))
    old_mask = os.umask(0o077)
    try:
        with TemporaryDirectory(prefix="sovereign-four-repo-test-") as temporary:
            folder = Path(temporary)
            handoff = alpha_fixture(alpha, folder)
            exported = save(folder / "alpha-order.json", invoke(
                ["node", str(alpha / "examples/successor-alpha/native-cli.mjs"), "sovereign-order", str(handoff)],
                cwd=folder))
            job_id = next(item["jobId"] for item in json.loads(exported.read_bytes())["jobs"]
                          if item["family"] == "evidence")
            order = save(folder / "work-order.json", invoke(
                ["node", str(jobs / "integrations/alpha-agent/sovereign-work-order.mjs"), str(exported), job_id],
                cwd=folder))
            results = [scenario(folder / name, order, handoff, alpha, fleet, sponsor_bound=bound, refund=refund)
                       for name, bound, refund in (("legacy", False, False), ("bound", True, False),
                                                   ("cancellation", True, True))]
            print(json.dumps({"scope": "disposable TEST; one administrator; no external provider", "results": results}))
    finally:
        os.umask(old_mask)


if __name__ == "__main__":
    main()
