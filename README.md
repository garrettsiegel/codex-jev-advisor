# Codex Jev Advisor

Checks your model and reasoning effort on each Codex message, including follow-ups. It stays quiet unless a change looks worthwhile, then explains why. A large sorting job might use less of your plan on a smaller model. A tricky fix might deserve more reasoning. **You choose whether to switch.**

![Offline demo showing why Luna at Medium effort may be enough for a batch of 250 receipts and how to continue](docs/demo.png)

## Set up on a Mac

For local chats in Codex desktop with [hooks](https://learn.chatgpt.com/docs/hooks) enabled. Supports GPT-6 Luna, Terra, Sol and Astra. Regular ChatGPT chats and cloud tasks aren't supported.

1. [Download the ZIP](https://github.com/garrettsiegel/codex-jev-advisor/releases/latest/download/codex-jev-advisor.zip) and double-click it in Finder.
2. Open Terminal. Type `cd` followed by a space, drag the unzipped folder into the window, then press Return. Run the commands below there.
3. Run `python3 --version`. If Python is missing or older than 3.9, [install Python for macOS](https://www.python.org/downloads/macos/) and repeat step 2.
4. **Optional preview** — Run `python3 jev_advisor.py --demo` offline without a key.
5. Sign in to the [TypeSafe console](https://console.typesafe.ai/), set up billing and create your own API key. Jev checks [cost extra](https://typesafe.ai/pricing). For work, confirm your team allows TypeSafe.
6. Run `python3 install.py`. Paste the key when prompted and press Return. Your input stays hidden. If you use `TYPESAFE_API_KEY` instead, Codex must also have access to it.
7. Quit and reopen Codex. Go to **Settings → Hooks** or **Review hooks**. Review and trust the `UserPromptSubmit` command ending in `jev_advisor.py`. This lets it run when you send a message.
8. **Verify** — Ask Codex “What is a CSV file?” Then run `python3 jev_advisor.py --status` in Terminal. A recent `last_check` with `quiet` means it worked.

## When Jev pauses

- Keep your settings or change them in the picker or with [`/model` and `/reasoning`](https://learn.chatgpt.com/docs/app/slash-commands).
- **Short text** — Send **`Jev continue`** as your next message in that chat within 30 minutes. Codex gets the paused text once. A different message cancels the shortcut.
- **Long text or attachments** — Resend the full request with files. An immediate repeat skips the pause. Include `skip Jev` to bypass a check.

## Privacy and limits

TypeSafe receives standard questions and fixed labels such as “large batch.” These reveal the kind of work. Your prompt text, files, paths and history stay out of the Jev request.

Setup updates `~/.codex/hooks.json`. The advisor keeps counters, any entered key and resumable text in owner-only files under `~/.codex/hooks/` or your custom `CODEX_HOME`. The key and paused text are plain text. The next checked message in that chat clears the text. Expired entries clear on the next check. **Share only the original ZIP.**

Checks can add a short delay. If Jev or your settings are unavailable, work continues. Savings and identical results aren't guaranteed.

## Help

- **No checks?** Review hook trust. For `unavailable`, run `python3 install.py --check` for one paid test. Replace a saved key with `python3 install.py --new-key`.
- **Remove** — Run `python3 install.py --uninstall` from the original folder and restart Codex. This removes the advisor and its local data and keeps other hooks intact.

Built by [Garrett Siegel](https://garrettsiegel.com/).
