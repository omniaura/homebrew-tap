cask "omnisynth-app" do
  arch arm: "arm64"

  version "0.9.1"
  sha256 "2dd686e2691fc2fa28ff689a64921a6b6bd5fa1b7823c4bd0e267946d2e82d9c"

  url "https://github.com/omniaura/omnisynth/releases/download/v#{version}/OmniSynth-#{version}-mac-#{arch}.zip"
  name "OmniSynth"
  desc "LLM-native DAW for electronic music"
  homepage "https://github.com/omniaura/omnisynth"

  depends_on arch: :arm64
  depends_on macos: :monterey

  app "OmniSynth.app"
  binary "#{appdir}/OmniSynth.app/Contents/Resources/bin/omnisynth", target: "omnisynth-app-cli"

  zap trash: [
    "~/.cache/omnisynth",
    "~/Library/Application Support/OmniSynth",
    "~/Library/Caches/com.omniaura.omnisynth",
    "~/Library/Caches/com.omniaura.omnisynth.ShipIt",
    "~/Library/HTTPStorages/com.omniaura.omnisynth",
    "~/Library/Logs/OmniSynth",
    "~/Library/Preferences/com.omniaura.omnisynth.plist",
    "~/Library/Saved Application State/com.omniaura.omnisynth.savedState",
  ]

  caveats <<~EOS
    Run `omnisynth-app-cli` to use the app's bundled CLI with Electron's Chromium.
    The separate `omnisynth` formula provides the Node-based CLI.
  EOS
end
