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

## Commission and verify a new TEST job

The signed offline reader above authenticates its historical RC.12 receipt package. The native Manager accepts a separately selected foundation release for **new** TEST work. The default agreement source is RC.12, `86b5dbd2a4f0d455a1c33411423fd4a91e31b2aa`. To commission or verify RC.13 agreements, install the official RC.13 wheel with SHA-256 `546d503338fc85fbc708fac860fb5c3200ec84e320d9cd40a20f8e56439eb5de`. Keep the trusted source and checkpoint independently. The RC.13 check compares all 810 installed wallet package members with the published payload and checks the origins of loaded wallet modules. [Official RC.13 release and checksums](https://github.com/MontrealAI/CRYPTOGENESIS/releases/tag/sovereign-testnet-v0.1.0-rc.13)

The RC.13 CLI authenticates the installed files and selects source-only imports before loading the wallet. It rejects competing package or namespace locations and binds subsequent wallet modules to the authenticated distribution. Each Python member is hashed again immediately before its verified bytes are compiled. The command below also selects this policy at CPython startup. For an embedding Python program, call `sovereign_foundation_release.prepare_wallet_imports()` before importing any wallet modules or `sovereign_work`. The initializer selects the source-only policy and installs the authenticated module finder. A process that has already imported the wallet without this initialization must start a new interpreter, including when it used source-only cache flags.

Pass both global options to each `sovereign_work.py` command, before `create`, `open`, `verdict`, `prepare` or `prove`. Use the same release and source throughout an agreement. Existing paid or cancelled jobs retain their original signatures and source. The scenarios below use fresh, valueless, single-administrator TEST histories. The example requires installed Alpha, Jobs and Fleet counterparts and the verified wheel's Python executable.

```sh
"$WALLET_PYTHON" -B -X pycache_prefix=/dev/null scripts/integrations/qualify_sovereign_work.py \
  --alpha "$ALPHA" --jobs "$JOBS" --fleet "$FLEET" \
  --foundation-release rc13 --trusted-source 8aa36391db8cadd0fc80e74527261f6de66e31f9 \
  --public-evidence manager-rc13-test.zip
```

The new ZIP contains both five-block settlements, the two-block refund, the public job agreements, certified histories and the disclosure-free refund certificate. Each scenario checks that the same signed certificate is refused under the opposite trusted source. A new output filename is required. For an explicit historical replay, select `rc12` and the RC.12 source above. The historical route checks the agreement source and reports the installed-wallet identity as unspecified.

## Commander et vérifier une nouvelle tâche TEST

Le lecteur signé distribué ci-dessus authentifie les reçus historiques RC.12. Pour une nouvelle tâche RC.13, installez la roue Python officielle, vérifiez sa somme SHA-256 indiquée ci-dessus, puis choisissez la source indépendante `8aa36391db8cadd0fc80e74527261f6de66e31f9` et conservez le point de contrôle approuvé. Manager vérifie les 810 fichiers des paquets installés et l’origine des modules chargés. Les tâches historiques conservent leurs signatures et leur source RC.12.

Le profil RC.13 impose le chargement des sources vérifiées avant tout import du portefeuille. Il refuse les emplacements concurrents pour les paquets et espaces de noms, puis charge chaque module depuis la distribution vérifiée. Son empreinte est recalculée avant de compiler les octets effectivement utilisés. Pour une application Python intégrée, appelez `sovereign_foundation_release.prepare_wallet_imports()` avant tout import du portefeuille ou de `sovereign_work`. Cette initialisation impose la lecture des sources et installe le mécanisme de résolution authentifié. Si le processus a déjà chargé le portefeuille sans cette étape, relancez l’interpréteur, même si son cache d’octets était désactivé.

Exécutez la commande ci-dessus avec les chemins de vos applications et de l’interpréteur vérifié. Chaque commande de gestion de tâche reçoit les mêmes options globales `--foundation-release` et `--trusted-source`, avant la sous-commande. Le ZIP public contient deux règlements de cinq blocs, un remboursement de deux blocs, les contrats de tâche, les historiques certifiés et le certificat public de remboursement. Chaque scénario vérifie le refus du même certificat sous l’autre source. Ces résultats proviennent d’historiques TEST neufs, sans valeur, sous une seule administration. La procédure historique reste accessible avec la sélection `rc12` et la révision RC.12 ci-dessus.
