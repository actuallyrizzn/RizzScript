# RizzScript

RizzScript is a desktop app that turns a recording into a transcript you can edit. It separates the speakers, helps you put names to them, and saves the result as plain text.

![The main window: a timeline of who spoke when, the transcript, and a panel for naming the speakers](docs/images/transcript-light.png)

It runs on Windows, macOS and Linux. Transcription uses your own [AssemblyAI](https://www.assemblyai.com/) account. Name suggestions are optional and use your own [OpenAI](https://platform.openai.com/) account.

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which also fetches Python if you don't have it.

```sh
uv tool install git+https://github.com/actuallyrizzn/RizzScript
rizzscript
```

If you prefer pip, use Python 3.10 or newer: `pip install git+https://github.com/actuallyrizzn/RizzScript`.

On Windows or Linux you can instead download a ready-made executable from the [latest release](https://github.com/actuallyrizzn/RizzScript/releases/latest). It isn't code-signed, so Windows may warn you the first time: choose **More info**, then **Run anyway**.

## Use it

1. **Add your key.** On first run, choose **Add API key…** and paste in your [AssemblyAI key](https://www.assemblyai.com/dashboard).
2. **Open a recording.** Drop an audio or video file on the window, or press Ctrl+O. You can cancel while it works.
3. **Name the speakers.** Type names in the side panel. The transcript updates as you type.
4. **Correct the text.** Edit it like any document. Names and times sit in the margin, so editing can't break them.
5. **Save.** Ctrl+S writes a `.txt` file with one line per turn:

   ```text
   [00:00:11] Lewis: Thanks, Dana. I sent the revised budget round last night.
   ```

   Untick **Timestamps** to leave the times out.

### Suggest names

**Suggest names** asks an OpenAI model to work out who is who from the conversation, and shows its reason for each name. If you know who was there, list them first. It only fills in names you have left empty, and it can be wrong, so check its answers.

This needs an [OpenAI key](https://platform.openai.com/api-keys) in Settings.

### Fix a turn given to the wrong speaker

Right-click the turn and choose **Change speaker to**. Select several turns first to change them together.

### Get around quickly

The timeline shows who spoke when. Click a mark to go to that turn.

| Shortcut | Action |
| --- | --- |
| Ctrl+O | Open a recording |
| Ctrl+S, Ctrl+Shift+S | Save, save as |
| Ctrl+F, Ctrl+H | Find, find and replace |
| Ctrl+T | Show or hide timestamps |
| Ctrl+Shift+N | Show or hide the speaker panel |
| Ctrl++, Ctrl+- | Larger or smaller text |
| Ctrl+, | Settings |

On macOS, use Cmd instead of Ctrl.

## Your data and keys

- The recording is uploaded to AssemblyAI. **Suggest names** sends the transcript's text to OpenAI, and nothing is sent there otherwise. Each company's own terms and prices apply.
- Your keys are saved **unencrypted** in a file on your computer. On Linux and macOS only your user account can read it. Settings shows where it is.
- To keep keys out of that file, set the `ASSEMBLYAI_API_KEY` and `OPENAI_API_KEY` environment variables. They take priority over Settings.

## If something goes wrong

| Message | What to do |
| --- | --- |
| AssemblyAI (or OpenAI) rejected the API key | Copy the key again from your account page and paste it into Settings. |
| OpenAI doesn't offer the model to your account | Enter another model name in Settings. |
| OpenAI is limiting requests, or the account is out of credit | Check your [OpenAI billing](https://platform.openai.com/settings/organization/billing). |
| No speech was found | Check that the file plays and that people can be heard. |

For anything else, [open an issue](https://github.com/actuallyrizzn/RizzScript/issues).

## Develop

See [CONTRIBUTING.md](CONTRIBUTING.md) to set up and test, and [docs/architecture.md](docs/architecture.md) for how the code fits together.

## License

[Creative Commons Attribution-ShareAlike 4.0](LICENSE). The bundled Courier Prime font is under the [SIL Open Font License](src/rizzscript/assets/fonts/CourierPrime-OFL.txt).

Made by Mark Rizzn Hopkins ([@actuallyrizzn](https://github.com/actuallyrizzn)).
