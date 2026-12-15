cask "omnisynth-app" do
  arch arm: "arm64"

  version "0.4.0"
  sha256 "aca3c7315f4df6186261e8c2e5c3ef9a5494af8971f0cad1cd48ff9528d7f103"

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
