# Local Mail Brief

A Windows desktop app that turns recent Gmail into a local reading list: a short summary, a category, and a priority score for each message. It checks once when you open the app, not on a schedule. You can try the demo without connecting Gmail or installing a model.

| Start here | What it covers |
| --- | --- |
| [Setup](SETUP.md) | Windows prerequisites, offline demo, Gmail authorization, desktop shortcut |
| [Troubleshooting](TROUBLESHOOTING.md) | Authorization, missing messages, pending items, Ollama, and slow runs |
| [Privacy and security](SECURITY.md) | What stays local, what Gmail receives, and what never belongs in the repository |
| [Testing](TESTING.md) | Windows regression checks, dashboard smoke, and fictional-email evaluation |

## What it does

- Shows the current check interval and separates saved results from pending work.
- Summarizes supplied text, groups messages into five categories, and scores importance from 1 to 5.
- Keeps work pending if a response is incomplete or cannot be validated. It does not move the last successful checkpoint past unresolved work.
- Runs the worker in the background so the dashboard stays usable. The app closes its own model process, not your other Ollama sessions.

## How it is built

| Component | Technology |
| --- | --- |
| Desktop dashboard | Python 3.14 and Tkinter |
| Gmail | Gmail API, OAuth 2.0 desktop consent, read-only scope |
| AI | Qwen3 1.7B through an isolated local Ollama server |
| Storage | SQLite for results and checkpoint; Windows DPAPI for stored authorization |
| Process ownership | Windows Job Object and verified loopback peer |
| Testing | Python unittest, Windows process and TCP checks, and synthetic mail |

This is a **Windows source release**, not a packaged installer or a hosted service. Live use requires an internet connection to Gmail. Model inference runs locally. No paid AI API, extra Python packages or background polling are required.

## What it does not do

It cannot send, archive, delete, label or reply to Gmail. It does not read attachments or load remote content from HTML mail. Long messages may be shortened with a notice. AI rankings can be wrong; read the original before acting on a consequential alert.

Gmail access uses your own account and your own OAuth client. This repository does not contain anyone's mailbox, tokens, or local database.
