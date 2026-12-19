# Troubleshooting

| What you see | What to do |
| --- | --- |
| `py` is not recognized, or Python cannot load Tkinter | Run Python 3.14 with its full executable path if needed. Verify Tkinter opens with `py -3.14 -m tkinter` before trying the app again. |
| The shortcut opens and immediately closes | Run `py -3.14 agent.py --live` from Command Prompt in the source folder so you can read the error. Verify the shortcut's quoted paths. |
| Ollama is missing or the model cannot be found | Check `ollama list` for `qwen3:1.7b`. Pass the installed executable with `--ollama` if it is not on PATH. The app does not download models. |
| Google denies consent | Confirm the Gmail API is enabled, the OAuth client is a Desktop app, the correct account is a test user when required, and your administrator allows access. Never broaden the scope to fix this. |
| Consent worked before, but authorization now fails | Testing-mode refresh credentials can expire or access can be revoked. Close the app and run the setup command again with your own private client JSON. Do not delete the database. |
| Isolation or port ownership fails | Keep any other Ollama service alone. Close only Local Mail Brief and try opening it once more. If it fails again, report the error type and versions, not mail text. |
| Some messages are pending | The app only accepts complete, valid model responses. Pending messages retry on the next opening, and the checkpoint remains unchanged until they succeed. Do not delete the database to clear a failure. |
| Zero new messages, even though mail is visible in Gmail | Check the interval on the dashboard. Older processed messages are stored but are not shown as newly arrived. Gmail indexing delays, drafts, outgoing-only mail, and unusual sender/recipient headers can also affect the result. |
| A summary is marked incomplete | The model saw a shortened excerpt, or the message had no supported body or had unsupported attachments. Check the original Gmail message. |
| The laptop feels slow | Use a short first-run range, close other heavy apps if convenient, and let one window process the batch. The local model is the expensive step. Close the window normally to cancel. |

## Collect a useful bug report

Include the app version or Git commit, Windows and Python versions, Ollama version, category of error, and whether the same behavior happens with fictional mail. You can share processed and pending **counts**. Keep real addresses, subjects, message bodies, screenshots of your inbox, OAuth JSON, tokens, and SQLite files out of public issues.

For a no-Gmail check see [Testing](TESTING.md). For the setup commands see [Setup](SETUP.md).
