# Homebrew cask template, filled at release: the Release workflow sets `version`
# and `sha256` (the SHA-256 of kARA AI-macOS.dmg as listed in SHA256SUMS) and
# attaches the filled kARA AI.rb to the release. The zero placeholder below
# never matches a real download, so an unfilled cask fails closed.
cask "kARA AI" do
  version "0.0.0"
  sha256 "0000000000000000000000000000000000000000000000000000000000000000"

  url "https://github.com/walidboulanouar/kARA AI/releases/download/v#{version}/kARA AI-macOS.dmg",
      verified: "github.com/walidboulanouar/kARA AI/"
  name "kARA AI"
  desc "Open-source voice and screen agent that clicks and types in your apps"
  homepage "https://kARA AI.run/"

  livecheck do
    url :url
    strategy :github_latest
  end

  depends_on arch: :arm64
  depends_on macos: ">= :sonoma"

  app "kARA AI.app"

  zap trash: [
    "~/.config/kARA AI",
    "~/.kARA AI",
    "~/Library/Application Support/kARA AI",
    "~/Library/Logs/kARA AI",
    "~/Library/Preferences/ai.kARA AI.app.plist",
  ]

  caveats <<~EOS
    kARA AI is not notarized yet. The first time you open it, macOS blocks it:
    open System Settings > Privacy & Security and click Open Anyway.
  EOS
end

