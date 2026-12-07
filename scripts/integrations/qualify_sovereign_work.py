"""Exercise four product entry points against disposable SOVEREIGN TEST histories."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
from subprocess import run
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from sovereign_foundation_release import RC12_SOURCE, RC13_SOURCE, prepare_cli_wallet_imports

if __name__ == "__main__":
    prepare_cli_wallet_imports(sys.argv[1:])

from cryptogenesis.ledger import LedgerError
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


def check_certificate_source(trial, agreement, refs, source, *, packet=None, verdict=None):
    head = state_head(trial.chain)
    history = capture._load_history(trial.directory, head)
    try:
        if packet is None:
            certificate = capture.refund_certificate(history, head, source, agreement, refs)
        else:
            certificate = capture.certificate(history, agreement, packet["evidence"], packet["salt"], verdict, refs)
        capture.verify(history, head, source, certificate)
        other = RC12_SOURCE if source == RC13_SOURCE else RC13_SOURCE
        try:
            capture.verify(history, head, other, certificate)
        except LedgerError as error:
            if "certificate differs from the independently selected chain or source" not in str(error):
                raise
        else:
            raise RuntimeError("the same signed history authenticated an agreement under the opposite source")
        return certificate
    finally:
        history.close()


def scenario(folder, work_order, handoff, alpha, fleet, *, sponsor_bound, refund=False,
             foundation_release="rc12", trusted_source=None, check_sources=False):
    folder.mkdir()
    trial = Trial(folder / "history", sponsor_bound=sponsor_bound)
    pin = folder / "observer-head.json"
    manager = Path(sovereign_work.__file__).resolve()
    alpha_cli = alpha / "examples/successor-alpha/native-cli.mjs"
    write_json(folder / "terms.json", sponsor_terms(trial, work_order))

    options = ["--foundation-release", foundation_release]
    if trusted_source is not None:
        options.extend(["--trusted-source", trusted_source])

    def call(name, *args, refused=False, profile_options=None):
        write_json(pin, state_head(trial.chain), replace=True)
        output = folder / (name + ".json")
        invoke([sys.executable, str(manager), "--history", str(trial.directory), "--head", str(pin),
                "--order", str(work_order), "--out", str(output), *(options if profile_options is None else profile_options), *map(str, args)], cwd=folder, refused=refused)
        return None if refused else output

    def certify(phase, *options):
        proposal = call(phase, "prepare", job, phase, *options)
        return trial.certify(read_json(proposal))

    job = call("job", "create", folder / "terms.json")
    agreement = read_json(job)["agreement"]
    route = capture.BOUND_ROUTE if sponsor_bound else capture.ROUTE
    assert agreement["route"] == route
    checked = {}
    if check_sources:
        expected = RC13_SOURCE if foundation_release == "rc13" else RC12_SOURCE
        if agreement["source"] != expected:
            raise RuntimeError("commissioned agreement has the wrong release source")
        if foundation_release == "rc13":
            call("mixed-profile", "prepare", job, "commission", profile_options=[],
                 refused="job differs from the sealed work order or TEST profile")
            if (folder / "mixed-profile.json").exists():
                raise RuntimeError("mixed-source commission wrote an envelope")
        checked["agreementSource"] = expected
    commission = certify("commission")
    call("duplicate", "prepare", job, "commission", refused="Job requires a new ID")
    assert not (folder / "duplicate.json").exists()
    if refund:
        refs = {"commission": commission, "resolution": certify("cancel")}
        write_json(folder / "references.json", refs)
        record = read_json(call("proof", "prove", job, folder / "references.json"))
        assert record["status"] == "refunded" and record["accounting"]["refunded"] == 11
        if check_sources:
            certificate = check_certificate_source(trial, agreement, refs, checked["agreementSource"])
            write_json(folder / "refund-certificate.json", certificate)
            checked["oppositeProfileRefused"] = True
        return {"route": route, "result": "refunded", "blocks": trial.chain.height, "refund": 11, **checked}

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
    if check_sources:
        check_certificate_source(trial, agreement, refs, checked["agreementSource"],
                                 packet=read_json(packet), verdict=read_json(verdict))
        checked["oppositeProfileRefused"] = True
    return {"route": route, "result": "settled", "blocks": trial.chain.height, "paid": 11, **checked,
            "negative_controls": ["duplicate commission", "changed artifact manifest", "unreviewed settlement",
                                  "swapped Fleet report", "duplicate settlement"]}


def export_public_evidence(root, output, report):
    # The allowlist excludes private signing keys, unrevealed settlement packets and evidence salts.
    with NamedTemporaryFile(dir=output.parent) as temporary:
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED) as archive:
            archive.write(root / "work-order.json", "work-order.json")
            for name, result in zip(("legacy", "bound", "cancellation"), report["results"], strict=True):
                paths = ["history/genesis.json", "job.json", "references.json", "proof.json"]
                paths.extend(f"history/seals/{height:08}.json" for height in range(1, result["blocks"] + 1))
                if name == "cancellation":
                    paths.append("refund-certificate.json")
                for relative in paths:
                    archive.write(root / name / relative, f"{name}/{relative}")
            archive.writestr("replay-report.json", json.dumps(report) + "\n")
        temporary.flush()
        os.link(temporary.name, output)


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("alpha", "jobs", "fleet"):
        parser.add_argument("--" + name, required=True, type=Path)
    sovereign_work.add_profile_options(parser)
    parser.add_argument("--public-evidence", type=Path, help="create a new ZIP of public TEST history and receipts")
    args = parser.parse_args()
    try:
        foundation = sovereign_work.verify_foundation_release(args.foundation_release, args.trusted_source)
    except ValueError as error:
        parser.error(str(error))
    if args.public_evidence is not None and args.public_evidence.exists():
        parser.error("choose a new file for public TEST evidence")
    check_sources = args.foundation_release == "rc13" or args.public_evidence is not None or args.trusted_source is not None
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
            results = [scenario(folder / name, order, handoff, alpha, fleet, sponsor_bound=bound, refund=refund,
                                foundation_release=args.foundation_release, trusted_source=args.trusted_source,
                                check_sources=check_sources)
                       for name, bound, refund in (("legacy", False, False), ("bound", True, False),
                                                   ("cancellation", True, True))]
            report = {"scope": "disposable TEST; one administrator; no external provider", "results": results}
            if check_sources:
                report["foundation"] = foundation
            if args.public_evidence is not None:
                export_public_evidence(folder, args.public_evidence, report)
            print(json.dumps(report))
    finally:
        os.umask(old_mask)


if __name__ == "__main__":
    main()
