# SOVEREIGN TEST work orders

Use this path for a bounded Alpha catalog reconciliation. AGI Jobs v0 selects a
sealed parent evidence order, Alpha runs its installed catalog worker, Fleet
recomputes the output on the review machine, and Manager prepares native Job
intents. Each participant approves their own action in the SOVEREIGN wallet.
The ledger certifies funding, delivery, review, acceptance, settlement or refund.

This application uses the immutable
[RC.12 native Frontier Capture interface](https://github.com/MontrealAI/CRYPTOGENESIS/releases/tag/sovereign-testnet-v0.1.0-rc.12).
Choose a Compute-enabled valueless network and enroll distinct sponsor, worker,
reviewer and arbiter accounts. Use the native wallet and an authenticated
observer history with `genesis.json` and certified `seals/`. Obtain the current
head pin through the observer channel independently of each imported work
package. Refresh it after every certified action. The adapter chooses the
funding route from the verified genesis, including the sponsor-bound profile.

## One complete Job

1. **Plan.** From the reviewed Alpha checkout, use
   `native-cli.mjs sovereign-order handoff.json`. In AGI Jobs v0, run
   `integrations/alpha-agent/sovereign-work-order.mjs alpha-order.json EVIDENCE-JOB-ID`.
   Save the resulting `work-order.json`. The parent order and any original
   Ethereum allowance retain their existing meaning.
2. **Fund.** Freeze the exact work-order SHA-256, native chain ID, four role
   accounts, positive `amount` in raw TEST units, and `expires` in native
   block heights as `terms.json`. The amount and deadline are decimal strings.
   Include the full native Frontier Capture `policy` and `rights` documents
   covering the agreed delivery and disclosures. Set the keys
   `workOrderSha256`, `chainId`, `sponsor`, `worker`, `reviewer`,
   `arbiter`, `amount`, `expires`, `policy` and `rights`. The installed
   Manager bridge creates the Job file and prepares the commission intent.
3. **Deliver.** After funding is certified, run the existing Alpha
   `native-cli.mjs handoff.json return.json`, then
   `native-cli.mjs sovereign-evidence handoff.json return.json`.
   Save the exact stdout as `alpha-manifest.json`. Use Manager's `open`
   once to save the private delivery opening. Reuse that file on retries.
4. **Review.** On the reviewer’s machine, use Fleet’s
   `engineering/sovereign/review.mjs ALPHA-CLI WORK-ORDER HANDOFF RETURN MANIFEST`.
   The reviewer checks the full evidence and supplies an explicit decision to
   `verdict`. Use the same private opening and verdict to prepare review and
   sponsor acceptance.
5. **Resolve and verify.** Prepare settlement or an eligible cancellation or
   refund. Keep each certified transaction reference with its native block
   height and transaction ID. Replay with `prove` against the latest observer
   pin. Only a verified terminal receipt reports paid or refunded principal.

From the Manager checkout, in the verified RC.12 Python environment:

```sh
umask 077
manager() {
  python scripts/integrations/sovereign_work.py --history ./observer-history \
    --head ./observer-head.json --order ./work-order.json "$@"
}

manager --out job.json create terms.json
manager --out commission.json prepare job.json commission
manager --out delivery.json open job.json alpha-manifest.json
manager --out submit.json prepare job.json submit --packet delivery.json
manager --out verdict.json verdict job.json delivery.json fleet-review.json approve
manager --out review.json prepare job.json review --packet delivery.json --verdict verdict.json
manager --out accept.json prepare job.json accept --packet delivery.json --verdict verdict.json
manager --out settle.json prepare job.json settle
manager --out paid.json prove job.json transaction-references.json \
  --packet delivery.json --verdict verdict.json
```

Run the applicable command one at a time and sign the resulting **unsigned
proposal** with the designated wallet. Check the certified transition before
continuing. For settlement, the reference keys are `commission`, `submit`,
`review`, `accept` and `settle`. Each value has `height` and `transaction`.
For a certified refund or worker cancellation, use `commission` and
`resolution`, and pass neither the private opening nor verdict to `prove`.
For disputes, carry the challenge commitment and any prior certified review
reference used by the native Frontier Capture verifier.
[Native roles, deadlines and refund rules](https://github.com/MontrealAI/CRYPTOGENESIS/blob/86b5dbd2a4f0d455a1c33411423fd4a91e31b2aa/docs/PROOF-OF-FRONTIER-CAPTURE.md)

## Reproduce with disposable TEST keys

```sh
python scripts/integrations/qualify_sovereign_work.py \
  --alpha ../AGI-Alpha-Agent-v0 --jobs ../AGIJobsv0 --fleet ../AGI-Fleet-Linux
```

Use the corresponding reviewed checkouts and Fleet’s existing locked runtime.
The rehearsal creates isolated local histories, exercises both funding profiles,
and checks settlement and cancellation by keyless replay. Its synthetic
catalog and validator keys are under one administration. Shared deployment
requires the commissioned site and enrolled actors. Existing USDC deployment
procedures remain in the Manager operator documentation.

## Parcours français

L’export Alpha relie les résultats aux octets d’origine. AGI Jobs v0 sélectionne
le mandat scellé, puis le commanditaire fixe les conditions TEST et approuve le
séquestre dans le portefeuille. Fleet recalcule la livraison. Chaque acteur
signe uniquement sa propre action. Le relevé terminal s’obtient par relecture
sur le point de contrôle certifié que l’observateur a transmis séparément.
