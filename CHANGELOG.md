# Changelog

This project follows [Semantic Versioning](https://semver.org/).

## 3.0.0 - 2026-12-30

A rewrite of the app around the same workflow.

### Added

- A timeline of who spoke when. Click it to move through the transcript.
- Drag and drop, and more file types, including M4A, FLAC and MP4.
- Cancel for transcription and for name suggestions.
- A reason beside each suggested name.
- Change the speaker of a turn from the right-click menu.
- Find with next, previous and match case. Replace all can be undone.
- A warning before closing or replacing an unsaved transcript.
- Dark mode, following the system.
- Automated tests, CI on three systems, and a release build.

### Changed

- Names and timestamps are shown in the margin instead of being part of the text.
- Suggestions fill in empty names only.
- Suggestions use OpenAI's Responses API, and the model can be changed in Settings.
- Errors appear in the window with a way to fix them, instead of in pop-ups.
- Settings moved to the user's config directory. An existing `config.json` in the working directory is still read.
- Moved from PyQt5 to PySide6. Python 3.10 or newer is required.

### Fixed

- Suggesting names failed every time with the required version of the OpenAI library, and the model it asked for has since been retired.
- Turning timestamps on or off discarded edits and speaker names.
- Applying names also replaced matching words inside people's speech.
- Saving could fail on Windows when the text had characters outside the system's code page.

### Removed

- The analysis log, which showed scripted messages that had nothing to do with the recording.
- Build output, executables and the version 1 source from the repository.

### Security

- Removed API keys and old builds from the repository and its history. The keys have been replaced. Clones made before 3.0.0 should be deleted and cloned again.

## 2.0.0 - 2025-02-08

- Moved from tkinter to PyQt5.
- Added speaker name suggestions, timestamps, and search and replace.

## 1.0.0 - 2024-12-20

- First version: transcription with separated speakers, in tkinter.
