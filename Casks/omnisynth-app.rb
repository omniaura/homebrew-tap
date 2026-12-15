cask "omnisynth-app" do
  arch arm: "arm64"

  version "0.5.0"
  sha256 "b3b9e9f339d826eb6534cc52355b5474e8e34ae0e656efa7379dbf9141b95e0b"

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
