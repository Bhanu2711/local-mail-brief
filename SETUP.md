# Set up Local Mail Brief on Windows

## 1. Try the offline demo first

1. Download the source ZIP or clone the repository, then open the extracted folder.
2. Have Windows and Python 3.14 with Tkinter installed. Check both in Command Prompt:

   ```bat
   py -3.14 --version
   py -3.14 -m tkinter
   ```

   Close the small Tkinter test window after it opens. If the Python launcher is not installed, use the full path to your Python 3.14 executable instead.
3. In File Explorer, open the source folder, click its address bar, type `cmd`, and press Enter. Then run:

   ```bat
   py -3.14 agent.py
   ```

4. Choose a first-run lookback and check that the dashboard displays fictional mail. This does not connect to Gmail or invoke Ollama.

## 2. Prepare the local model

Install Ollama for Windows from its [official download page](https://ollama.com/download/windows) if you do not already have it. In Command Prompt, run:

```bat
ollama list
```

If `qwen3:1.7b` is not listed, download it once yourself. This needs internet and disk space; the app never pulls it automatically:

```bat
ollama pull qwen3:1.7b
```

Wait for the download to finish. Do not start a second copy of Local Mail Brief; the app launches and owns its own local Ollama server.

## 3. Create your own Gmail authorization

Use Google's [Gmail setup guide](https://developers.google.com/workspace/gmail/api/quickstart/python) for its project, consent-screen and desktop OAuth steps. Skip its Python SDK and example app: Local Mail Brief does not need those.

1. Create or select a Google Cloud project and enable the **Gmail API**.
2. Configure Google Auth Platform and the consent screen. If the app is in **Testing** and uses an external audience, add the Google account you intend to use as a **test user**. A work or school administrator may restrict Gmail API access.
3. Create an **OAuth client ID** with application type **Desktop app**. Download its client JSON somewhere private, outside this source folder. Do not use a Web application client or share that JSON.
4. Close any existing Local Mail Brief window. From the source folder, run:

   ```bat
   py -3.14 agent.py --setup "C:\path\to\your-private-client.json"
   ```

5. Enter `AUTHORIZE` when prompted. In the browser, verify the account and check the permission before approving it. The app requests the Gmail read-only scope, `https://www.googleapis.com/auth/gmail.readonly`. It does not request permission to send or modify email.
6. Start a live check:

   ```bat
   py -3.14 agent.py --live
   ```

   If Ollama is not on PATH, supply the installed executable:

   ```bat
   py -3.14 agent.py --live --ollama "C:\path\to\ollama.exe"
   ```

On the first live check, choose a short lookback such as two days. Later opens use your last successful checkpoint. Close the app normally when finished. Nothing checks your mailbox while the app is closed.

## 4. Optional desktop shortcut

After the live command works, create a Windows shortcut. Use this pattern in **Location** and replace each example path with the actual path:

```text
"C:\path\to\pythonw.exe" "C:\path\to\project\agent.py" --live --ollama "C:\path\to\ollama.exe"
```

The shortcut starts a read-only Gmail check on each opening. Use the Command Prompt command instead when diagnosing a startup issue. For data location, see [Privacy and security](SECURITY.md); for errors, see [Troubleshooting](TROUBLESHOOTING.md).
