# Homebrew Tap for OmniAura

## Install

```bash
brew tap omniaura/tap
```

### Formulae (CLI tools)

```bash
brew install omniaura/tap/omnisynth
```

### Casks (macOS apps)

Install OmniSynth on an Apple silicon Mac. The cask also provides the `omnisynth-app-cli` command.

```bash
brew install --cask omniaura/tap/omnisynth-app
```

```bash
brew install --cask mac-runner
```

## Available

| Name | Type | Description |
|------|------|-------------|
| omnisynth | Formula | OmniSynth CLI: render, check and analyze Strudel code and OmniSynth songs (needs Node; fetches headless Chromium on first render) |
| omnisynth-app | Cask | Signed and notarized OmniSynth desktop app and bundled CLI for Apple silicon |
| mac-runner | Cask | Mac menu bar app for managing GitHub Actions self-hosted runners |

## OmniSynth release updates

The [sync workflow](https://github.com/omniaura/homebrew-tap/actions/workflows/omnisynth-release.yml)
runs after publication and on a schedule that GitHub can delay for hours. It reads the latest signed OmniSynth release, verifies provenance and
checksums, and opens one PR per version. The workflow merges its own PR after
Ditto approves that commit, all checks pass, and review threads are resolved.
Each run waits up to 15 minutes for that review. A later run picks up the rest.
Leave Ditto Review's automatic trigger and verdicts enabled on this repository.

To check the release or retry a missed update, run **Sync OmniSynth release**
from `main` in Actions. Dry run validates the release without writing. A PR
with requested changes stays open for review, and a closed PR stays closed.
