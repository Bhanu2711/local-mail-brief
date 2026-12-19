# Privacy and security

**Gmail is read-only; model processing is local.** The app uses Google APIs to read mail from the account you authorize. It sends selected message text only to the app's own Ollama server on the loopback interface. It does not send mail or modify Gmail. Email text is treated as untrusted data, not instructions.

- Saved summaries and pending text live in SQLite under `%LOCALAPPDATA%\LocalEmailAgent`. That is the compatibility folder name. **The database is not encrypted by the app.**
- Stored Gmail authorization is protected with Windows DPAPI for the current Windows user. That does not protect it from all software running as that same user.
- The app checks the exact server process owning its loopback connection before sending data. Its Windows Job Object cleans up owned processes. This is process ownership, not a general-purpose security sandbox.
- The app never reads attachment contents or loads remote HTML resources. It can still miss details or produce incorrect summaries. Treat urgency scores as suggestions.
- To revoke authorization, use your Google account's application-access settings. Revoking access does not remove already saved results from your laptop.

Do not commit OAuth client JSON, tokens, SQLite files, mail exports, backups, or screenshots of real mail. For a security concern, do not include sensitive details in a public issue. Use a private reporting channel if the repository offers one, or ask the maintainer for one without disclosing the details publicly.
