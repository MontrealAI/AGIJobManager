# Inspect SOVEREIGN Ω valueless Job outcomes

Use the AGIJobManager receipt command to read the outcome of an isolated SOVEREIGN Ω V5 Job campaign. It reports
the exact native chain and block, funded obligations, reconciled settlements and cancellations, and remaining
mock-token liabilities. Ethereum deployment, wallet and USDC operations continue through the
[existing operator guide](COMMISSIONING.md). This SOVEREIGN integration provides offline evidence inspection.

1. Follow the [SOVEREIGN campaign qualification guide](https://github.com/MontrealAI/CRYPTOGENESIS/blob/cd35d02795336feaafe75baa2445f6898b967ef9/qualification/agijobmanager_transcendence/README.md)
   for the exact v1.20.2 application fixture and its valueless constructor scope.
2. Replay the signed public archive with the native stock verifier against the independently retained plan and
   terminal evidence. It writes `native-stock-replay.json`. Obtain the SHA-256 from that verified output or
   an authenticated publication of the replay.
3. From the AGIJobManager checkout, inspect the output:

```sh
node scripts/integrations/sovereign-testnet-receipt.mjs \
  /absolute/path/to/native-stock-replay.json "$trusted_sha256"
```

The command checks the selected exact file and its accounting. The native replay verifies the certificates.
A result of `terminal-reconciled` includes settled and cancelled counts and zero remaining liabilities.
A result of `funded-checkpoint` leaves both terminal counts unknown. All amounts are exact valueless test
micro-units with six decimal places. Inspection requires no wallet, operator credential, RPC or payment.

## Consulter les résultats des tâches sans valeur

La commande AGIJobManager affiche l’état d’une campagne isolée sur SOVEREIGN Ω V5. Elle présente la chaîne
et le bloc certifiés, les tâches financées, les règlements et annulations vérifiés ainsi que le passif restant.
Consultez le [guide de campagne](https://github.com/MontrealAI/CRYPTOGENESIS/blob/cd35d02795336feaafe75baa2445f6898b967ef9/qualification/agijobmanager_transcendence/README.md)
pour le scénario v1.20.2 et le constructeur adapté à cet environnement sans valeur.

Rejouez l’archive signée avec le vérificateur natif de référence. Utilisez l’empreinte SHA-256 obtenue du
rejeu vérifié ou d’une publication authentifiée. Lancez ensuite la commande ci-dessus. Les champs de
règlement et d’annulation sont indéterminés au stade du financement seul. Les montants sont exprimés
exactement en micro-unités d’essai à six décimales. Aucun portefeuille, identifiant d’opérateur, service RPC
ou paiement n’est requis. Pour les opérations Ethereum et USDC, suivez le [guide d’exploitation](COMMISSIONING.md).
