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
