# SOVEREIGN integration dependency candidate

The Manager browser test uses a locked Playwright version. The hosted job selected Ubuntu 26.04 and stopped while installing Chromium. The CI and UI jobs now select Ubuntu 24.04. The simulation, Solidity lint, UI lint and UI type checking passed locally with clean installs of the updated lockfiles.

The root and UI registry audits returned zero findings against the updated lockfiles. The updates cover the installed WebSocket, redirect, glob, matching, Next.js and supporting dependency paths identified in the registry reports. The application contracts, integration sources and account configurations are identical to the parent revision.

| Lockfile | SHA-256 |
| --- | --- |
| `package-lock.json` | `1d9f49e2cfb8104bca8b87f8249097a85d7d8eb8606c4edf7dcd8f8672063247` |
| `ui/package-lock.json` | `43c103f551b7768e3143b2b0b1a61668e81d6e20a2c92361bbe8ea349c7de623` |

The existing Discovery release profile authenticates a frozen inventory. These maintenance changes and the native integration files require a qualified successor inventory. The existing historical checks remain active. Hosted browser qualification and authenticated integration publication remain open. [Hosted runner failure](https://github.com/MontrealAI/AGIJobManager/actions/runs/47666159413) · [Native integration](https://github.com/MontrealAI/AGIJobManager/pull/1628) · [Receipt integration](https://github.com/MontrealAI/AGIJobManager/pull/1629)
