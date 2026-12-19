# Contributing

Use fictional fixtures and keep Gmail authorization out of development and CI. Run the tests in [TESTING.md](TESTING.md) before sending changes. For changes affecting Gmail intake, include a boundary or pending-retry case. For changes affecting model ownership, include a Windows isolation regression test. Do not add unnecessary dependencies.

Issues should include OS, Python and Ollama versions, the sanitized error and synthetic repro steps. Never post real mail, tokens or database files. See [SECURITY.md](SECURITY.md).
