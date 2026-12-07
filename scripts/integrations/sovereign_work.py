"""Prepare SOVEREIGN TEST Job decisions for explicit native wallet approval."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import sys

from sovereign_foundation_release import RC12_SOURCE, prepare_cli_wallet_imports, verify_foundation_release

if __name__ == "__main__":
    prepare_cli_wallet_imports(sys.argv[1:])

from cryptogenesis.codec import MAX_INT, digest, loads
from cryptogenesis.wallet import read_json, write_json
from cryptogenesis.wallet_storage import regular_fd
from sovereign_compute import frontier_capture as capture, native_jobs


ORDER_SCHEMA = "agijobsv0.sovereign-work-order.v1"
JOB_SCHEMA = "agijobmanager.sovereign-test-job.v1"
PACKET_SCHEMA = "agijobmanager.sovereign-private-delivery.v1"
SHA256 = re.compile(r"[0-9a-f]{64}")
ROLES = ("sponsor", "worker", "reviewer", "arbiter")
LIMIT = 32_000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(document, *expected):
    require(type(document) is dict and set(document) == set(expected), "unexpected integration fields")


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def commitment(name, value):
    return digest("agijobs-sovereign-" + name + "-v1", value)


def integration_document(raw):
    require(type(raw) is bytes and len(raw) <= LIMIT, "integration input exceeds its size limit")
    return loads(raw)


def order_details(raw):
    order = integration_document(raw)
    fields(order, "schema", "target", "deliverable", "sourceSha256", "handoffSha256", "order")
    require(
        (order["schema"], order["target"], order["deliverable"])
        == (ORDER_SCHEMA, "sovereign-test", "alpha-catalog-reconciliation"), "wrong work-order route",
    )
    fields(order["order"], "jobId", "missionId", "digest")
    for key in ("sourceSha256", "handoffSha256"):
        require(type(order[key]) is str and SHA256.fullmatch(order[key]), "invalid work-order input hash")
    identity = order["order"]
    require(type(identity["digest"]) is str and re.fullmatch(r"sha256:[0-9a-f]{64}", identity["digest"]),
            "the reviewed Jobs compiler seal is required")
    for key in ("jobId", "missionId"):
        require(type(identity[key]) is str and 1 <= len(identity[key]) <= 256, "invalid work-order identity")
    return order


def test_ledger(ledger):
    require("financial_authority" not in ledger.genesis, "choose an independently pinned valueless TEST ledger")
    return ledger


def agreement_route(ledger):
    config = test_ledger(ledger).compute_config()
    return capture.BOUND_ROUTE if config.get(native_jobs.BOUND_FIELD) == native_jobs.BOUND_PROFILE else capture.ROUTE


def exact_integer(value):
    require(type(value) is str and re.fullmatch(r"[1-9][0-9]{0,18}", value), "use exact positive TEST units or height")
    integer = int(value)
    require(integer <= MAX_INT, "native integer exceeds the supported range")
    return integer


def opportunity_revision(order_raw, order):
    identity = order["order"]
    origin = commitment("mission", identity["missionId"])
    name = sha256(identity["jobId"].encode("ascii"))
    opportunity = capture.opportunity_id("agijobsv0", name, origin)
    revision = capture.revision_id(opportunity, None, commitment("order", sha256(order_raw)))
    return opportunity, revision


def create_job(ledger, order_raw, terms, *, foundation_release="rc12", trusted_source=None):
    source = verify_foundation_release(foundation_release, trusted_source)["source"]
    return _create_job(ledger, order_raw, terms, source)


def _create_job(ledger, order_raw, terms, source):
    fields(terms, "workOrderSha256", "chainId", *ROLES, "amount", "expires", "policy", "rights")
    order = order_details(order_raw)
    require(terms["workOrderSha256"] == sha256(order_raw) and terms["chainId"] == ledger.chain_id,
            "reviewed work order or TEST chain differs from sponsor terms")
    opportunity, revision = opportunity_revision(order_raw, order)
    agreement = {
        "schema": capture.AGREEMENT, "route": agreement_route(ledger), "source": source,
        "chain_id": ledger.chain_id, "opportunity": opportunity, "revision": revision,
        "reward_class": "FC-I", "milestone": "work-order-v1", **{role: terms[role] for role in ROLES},
        "amount": exact_integer(terms["amount"]), "expires": exact_integer(terms["expires"]),
        "policy": capture.policy_id(terms["policy"]), "rights": capture.rights_id(terms["rights"]),
        "dependencies": [],
    }
    capture.agreement_id(agreement)
    return {"schema": JOB_SCHEMA, "workOrderSha256": sha256(order_raw), "agreement": agreement,
            "policy": terms["policy"], "rights": terms["rights"]}


def checked_job(ledger, order_raw, job, *, foundation_release="rc12", trusted_source=None):
    source = verify_foundation_release(foundation_release, trusted_source)["source"]
    return _checked_job(ledger, order_raw, job, source)


def _checked_job(ledger, order_raw, job, source):
    fields(job, "schema", "workOrderSha256", "agreement", "policy", "rights")
    order = order_details(order_raw)
    agreement = job["agreement"]
    capture.agreement_id(agreement)
    terms = {
        "workOrderSha256": job["workOrderSha256"], "chainId": agreement["chain_id"],
        **{role: agreement[role] for role in ROLES},
        "amount": str(agreement["amount"]), "expires": str(agreement["expires"]),
        "policy": job["policy"], "rights": job["rights"],
    }
    require(_create_job(ledger, order_raw, terms, source) == job, "job differs from the sealed work order or TEST profile")
    return order, agreement


def delivery_evidence(agreement, order_raw, order, manifest_raw):
    manifest = integration_document(manifest_raw)
    fields(manifest, "schema", "handoffSha256", "returnSha256", "sourceSha256", "orders", "artifactSha256", "scope")
    require((manifest["schema"], manifest["scope"]) == ("alpha.sovereign-evidence.v1", "recomputed-catalog-output")
            and manifest["handoffSha256"] == order["handoffSha256"]
            and manifest["sourceSha256"] == order["sourceSha256"]
            and type(manifest["orders"]) is list and order["order"] in manifest["orders"],
            "delivery is from another work order or Alpha revision")
    artifacts = manifest["artifactSha256"]
    require(type(artifacts) is dict and artifacts and all(
        type(value) is str and SHA256.fullmatch(value) for value in [*artifacts.values(), manifest["returnSha256"]]
    ), "delivery needs exact return and artifact hashes")
    return {
        "schema": capture.EVIDENCE, "agreement": capture.agreement_id(agreement),
        "artifact": commitment("artifacts", artifacts),
        "inputs": commitment("inputs", [sha256(order_raw), order["handoffSha256"]]),
        "outputs": commitment("return", manifest["returnSha256"]),
        "measurements": commitment("manifest", sha256(manifest_raw)),
        "costs": commitment("costs", "complete cost unmeasured"),
        "adverse": commitment("scope", manifest["scope"]),
        "attribution": commitment("worker", agreement["worker"]),
        "availability": commitment("availability", "controlled off-chain evidence"),
        "retention": None,
    }


def open_delivery(ledger, order_raw, job, manifest_raw, *, foundation_release="rc12", trusted_source=None):
    order, agreement = checked_job(ledger, order_raw, job, foundation_release=foundation_release, trusted_source=trusted_source)
    evidence = delivery_evidence(agreement, order_raw, order, manifest_raw)
    salt = capture.new_salt()
    # The native transition checks both the funded state and the exact submission before a packet is written.
    capture.prepare(ledger, agreement, "submit", evidence=evidence, salt=salt)
    return {"schema": PACKET_SCHEMA, "manifest": manifest_raw.decode("ascii"),
            "evidence": evidence, "salt": salt}


def disclosure(agreement, order_raw, order, packet):
    fields(packet, "schema", "manifest", "evidence", "salt")
    require(packet["schema"] == PACKET_SCHEMA and type(packet["manifest"]) is str, "wrong private delivery version")
    raw = packet["manifest"].encode("ascii")
    require(packet["evidence"] == delivery_evidence(agreement, order_raw, order, raw), "private delivery changed")
    capture.evidence_id(agreement, packet["evidence"], packet["salt"])
    return {"evidence": packet["evidence"], "salt": packet["salt"]}


def review_verdict(ledger, order_raw, job, packet, review_raw, approve, *, foundation_release="rc12", trusted_source=None):
    order, agreement = checked_job(ledger, order_raw, job, foundation_release=foundation_release, trusted_source=trusted_source)
    evidence = disclosure(agreement, order_raw, order, packet)
    review = integration_document(review_raw)
    manifest_raw = packet["manifest"].encode("ascii")
    manifest = integration_document(manifest_raw)
    expected = {
        "schema": "agi-fleet.sovereign-evidence-review.v1", "target": "sovereign-test",
        "workOrderSha256": sha256(order_raw), "manifestSha256": sha256(manifest_raw),
        **{key: manifest[key] for key in ("handoffSha256", "returnSha256", "sourceSha256")},
        "scope": "recomputed-catalog-and-byte-integrity",
    }
    require(review == expected, "Fleet's report does not match the exact work order and delivery")
    current = capture._job(ledger, agreement)
    verdict = {
        "schema": capture.VERDICT, "agreement": capture.agreement_id(agreement),
        "evidence": capture.evidence_id(agreement, evidence["evidence"], evidence["salt"]),
        "policy": agreement["policy"],
        "review": commitment("fleet-review", sha256(review_raw)),
        "reviewer": agreement["arbiter" if current["status"] == "disputed" else "reviewer"], "approve": approve,
    }
    capture.prepare(ledger, agreement, "review", **evidence, verdict=verdict)
    return verdict


def prepare_phase(ledger, order_raw, job, phase, *, packet=None, verdict=None, challenge=None, actor=None,
                  foundation_release="rc12", trusted_source=None):
    order, agreement = checked_job(ledger, order_raw, job, foundation_release=foundation_release, trusted_source=trusted_source)
    require((packet is not None) == (phase in ("submit", "review", "accept")), "use the saved packet for delivery phases")
    require((verdict is not None) == (phase in ("review", "accept")), "use the saved explicit verdict for review or acceptance")
    evidence = {} if packet is None else disclosure(agreement, order_raw, order, packet)
    return capture.prepare(ledger, agreement, phase, **evidence, verdict=verdict, challenge=challenge, actor=actor)


def prove_resolution(history, head, order_raw, job, references, *, packet=None, verdict=None, challenge=None,
                     foundation_release="rc12", trusted_source=None):
    source = verify_foundation_release(foundation_release, trusted_source)["source"]
    order, agreement = _checked_job(history.ledger, order_raw, job, source)
    if packet is None:
        require(verdict is None and challenge is None, "a refund opening requires transaction references only")
        certificate = capture.refund_certificate(history, head, source, agreement, references)
    else:
        require(verdict is not None, "settlement verification requires the exact accepted verdict")
        evidence = disclosure(agreement, order_raw, order, packet)
        certificate = capture.certificate(history, agreement, **evidence, verdict=verdict,
                                          transactions=references, challenge=challenge)
    return capture.verify(history, head, source, certificate, policy=job["policy"], rights=job["rights"])


def read_bytes(path):
    # Check the opened descriptor to refuse symlinks, devices, and files that grow while being read.
    with os.fdopen(regular_fd(path), "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "choose a regular local JSON file")
        raw = stream.read(LIMIT + 1)
    integration_document(raw)
    return raw


def add_profile_options(parser):
    parser.add_argument("--foundation-release", choices=("rc12", "rc13"), default="rc12")
    parser.add_argument("--trusted-source", help="independently selected native agreement source (required for RC.13)")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", required=True, type=Path)
    parser.add_argument("--head", required=True, type=Path, help="independently retained native checkpoint")
    parser.add_argument("--order", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="new mode-0600 JSON file")
    add_profile_options(parser)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("terms", type=Path)
    open_packet = commands.add_parser("open")
    open_packet.add_argument("job", type=Path)
    open_packet.add_argument("manifest", type=Path)
    review = commands.add_parser("verdict")
    review.add_argument("job", type=Path)
    review.add_argument("packet", type=Path)
    review.add_argument("report", type=Path)
    review.add_argument("decision", choices=("approve", "reject"))
    prepare = commands.add_parser("prepare")
    prepare.add_argument("job", type=Path)
    prepare.add_argument("phase", choices=capture.PHASES)
    prepare.add_argument("--actor")
    proof = commands.add_parser("prove")
    proof.add_argument("job", type=Path)
    proof.add_argument("references", type=Path)
    for action in (prepare, proof):
        action.add_argument("--packet", type=Path)
        action.add_argument("--verdict", type=Path)
        action.add_argument("--challenge")
    args = parser.parse_args(argv)
    profile = {"foundation_release": args.foundation_release, "trusted_source": args.trusted_source}
    try:
        require("financial_authority" not in read_json(args.history / "genesis.json"), "valueless TEST only")
        head = read_json(args.head)
        history = capture._load_history(args.history, head)
        try:
            order = read_bytes(args.order)
            ledger = test_ledger(history.ledger)
            job = read_json(args.job) if args.command != "create" else None
            if args.command == "create":
                result = create_job(ledger, order, read_json(args.terms), **profile)
            elif args.command == "open":
                result = open_delivery(ledger, order, job, read_bytes(args.manifest), **profile)
            elif args.command == "verdict":
                result = review_verdict(ledger, order, job, read_json(args.packet),
                                        read_bytes(args.report), args.decision == "approve", **profile)
            else:
                packet = read_json(args.packet) if args.packet else None
                verdict = read_json(args.verdict) if args.verdict else None
                if args.command == "prepare":
                    result = prepare_phase(ledger, order, job, args.phase, packet=packet, verdict=verdict,
                                           challenge=args.challenge, actor=args.actor, **profile)
                else:
                    result = prove_resolution(history, head, order, job, read_json(args.references),
                                              packet=packet, verdict=verdict, challenge=args.challenge, **profile)
            write_json(args.out, result)
        finally:
            history.close()
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(2, f"SOVEREIGN TEST operation refused: {error}\n")


if __name__ == "__main__":
    main()
