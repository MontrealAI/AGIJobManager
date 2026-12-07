# SOVEREIGN TEST receipt reader publication

The companion publisher distributes the offline TEST reader, two signed reports, detached Sigstore provenance and SHA-256 checksums. Its dedicated prerelease tag selects the original signed source `bd57283213a352bcdd0108356afbb3752d2e78a5`. The [original signed assembly](https://github.com/MontrealAI/AGIJobManager/actions/runs/47749695432) identifies all three signed subjects.

Download all five release files into one directory and verify them there.

```sh
sha256sum -c SHA256SUMS
gh attestation verify AGIJobManager-SOVEREIGN-Receipts-1.0.0.zip \
  --bundle provenance.sigstore.json --repo MontrealAI/AGIJobManager \
  --signer-workflow MontrealAI/AGIJobManager/.github/workflows/sovereign-receipts-release.yml \
  --source-digest bd57283213a352bcdd0108356afbb3752d2e78a5 \
  --source-ref refs/heads/main --deny-self-hosted-runners
```

Repeat the attestation check for `qualification.json` and `integrated-source.json`. The [English and French installation guide](SOVEREIGN_TESTNET.md) describes the data accepted by this offline reader.

## Maintainer publication

After the reviewed publisher PR passes all required workflows and merges with identical contents, dispatch **Publish the SOVEREIGN TEST receipt reader** on `main`. Enter the full reviewed publisher merge commit and `PUBLISH_sovereign-receipts-v1.0.0`. The publisher reproduces the original assembly from its merged historical sources and validates the signed bytes before creating a separate prerelease. It checks the published downloads, the immutable tag and the identity of the existing latest software release. To resume an interrupted run, use the same inputs and inspect the original draft.

## Publication et vérification

Le [lecteur de reçus TEST](SOVEREIGN_TESTNET.md) permet de vérifier hors ligne les résultats de tâches sans valeur. Téléchargez les cinq fichiers de la préversion dédiée. Exécutez les commandes ci-dessus, puis répétez la vérification de l’attestation pour les deux rapports JSON. Le paquet et les rapports doivent correspondre à la même source signée.

Après qualification et fusion, le responsable lance le flux de publication depuis `main`, avec la révision complète approuvée et la confirmation indiquée ci-dessus. Le flux reproduit les fichiers, vérifie leur signature et contrôle les téléchargements publiés. La version principale du logiciel Ethereum conserve sa propre identité.
