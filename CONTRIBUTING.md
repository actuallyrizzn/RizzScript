# Contributing

## Set up

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```sh
git clone https://github.com/actuallyrizzn/RizzScript.git
cd RizzScript
uv run rizzscript
```

## Check your change

CI runs these on Linux, Windows and macOS:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov
```

The tests need no API keys, network or display. They use the real AssemblyAI and OpenAI SDKs against a fake HTTP server. Coverage must stay at 90% or above.

Don't open a real dialog in a test: it waits for an answer forever. Put the question in its own method and replace that, as the tests do with `MainWindow._ask_to_save`.

### Changes people can see

Render the main screens in light and dark, then look at every image:

```sh
uv run python tools/ui-smoke/capture.py
```

The images go to `tools/ui-smoke/out/`. If the main screen changed, update the copies in `docs/images/`.

Things to keep:

- **Colour means a speaker.** Buttons, focus and headings use ink. Red is only for problems.
- **Never invent progress.** Show the stage and the time elapsed, not a made-up percentage or message.
- **Say what happened and what to do next.** Failures raise `UserFacingError`, whose message is shown as written.
- **Never lose the user's work.** Don't overwrite a name or an edit they typed.

## Never commit API keys

`config.json` and `.env` are ignored by git. If a key does get committed, revoke it straight away: deleting the file leaves it in the history.

## Release

1. Update the version in `pyproject.toml` and `src/rizzscript/__init__.py`, and add an entry to `CHANGELOG.md`.
2. Push a tag such as `v3.0.0`.
3. The Release workflow builds the Windows and Linux executables, checks that they start, and publishes them with that changelog entry as the notes.

To build one yourself: `uv run --group build pyinstaller packaging/rizzscript.spec`. It ends up in `dist/`, which git ignores. Run it with `--check` to open the window and quit, which proves that it starts.
