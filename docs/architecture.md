# Architecture

RizzScript is one Python package with two layers. The top-level modules hold the logic and don't import Qt. `ui/` holds the Qt (PySide6) interface.

| Module | Job |
| --- | --- |
| `transcript.py` | The `Turn` model, statistics and the saved text format |
| `transcription.py` | Upload to AssemblyAI, wait, return a list of `Turn` |
| `naming.py` | Ask OpenAI for speaker names, check the reply |
| `config.py` | Load and save settings |
| `errors.py` | `UserFacingError` and `Cancelled` |
| `ui/main_window.py` | Owns the state and connects everything |
| `ui/transcript_view.py` | The editor, with names and times in the margin |
| `ui/voice_strip.py` | The timeline of who spoke when |
| `ui/speaker_panel.py` | Naming speakers |
| `ui/find_bar.py`, `ui/settings_dialog.py`, `ui/start_page.py` | The other screens |
| `ui/tasks.py` | Runs blocking work on a thread |
| `ui/theme.py` | Colours, fonts and the style sheet |

## Names and times are not in the text

The editor's document holds only what people said. Each paragraph carries two hidden properties: the index of its original turn and the speaker's label. The margin is painted from those, plus a separate label-to-name mapping.

This matters because version 2 kept everything in one string. Applying names replaced "Speaker A" even inside someone's speech, and turning timestamps on or off threw away every edit.

Paragraph properties also behave well while editing:

- Pressing Enter copies them, so both halves stay in the same turn.
- Undo restores them after a merge.
- Changing a turn's speaker is an ordinary undo step.

`TranscriptView.turns()` reads the document back into `Turn` objects, and `render_text()` turns those into the saved file.

## Background work

`Task` runs a function on a daemon thread and reports back with Qt signals, which arrive on the UI thread. Cancelling sets an event and silences the task at once, even if a network call is still finishing.

`transcribe()` checks that event after the upload, before starting the job. A cancel during the upload therefore never starts a paid transcription. A cancel after that stops the waiting, but AssemblyAI still finishes the job and may charge for it.

## External services

- **AssemblyAI:** the models are listed in priority order in `SPEECH_MODELS`.
- **OpenAI:** one request per click, with a JSON schema for the reply. The default model is `DEFAULT_NAMING_MODEL`, and users can change it in Settings. Providers retire models, so check the [deprecations page](https://developers.openai.com/api/docs/deprecations) if suggestions stop working.

Both modules turn SDK errors into a `UserFacingError`, so the UI never needs to know about either SDK.

## Settings

Settings are JSON in the user's config directory, written to a temporary file and then moved into place. If that file doesn't exist, the app reads the `config.json` that versions 1 and 2 kept in the working directory.
