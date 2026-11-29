# Languages

Supported: **English** (`en`) and **Dutch** (`nl`).

## What is translated where

| Text | Follows | Source files |
|---|---|---|
| Setup screens, options, errors, repair notices | Each user's Home Assistant profile language | `translations/<lang>.json` |
| Entity states (e.g. *Half time* / *Rust*) | Each user's profile language | `translations/<lang>.json` |
| Entity names and entity IDs | The Home Assistant server language, when the entity is created | `translations/<lang>.json` |
| Calendar event titles and descriptions | The integration's **Language** option | `messages/<lang>.json` |
| The `message` field of events | The integration's **Language** option | `messages/<lang>.json` |

The Language option exists because Home Assistant has no user language for texts
generated in the background, such as a goal message spoken on a speaker.

Team, player and competition names come from the data source and are not translated.

## Adding a language

Example: German (`de`).

1. Copy `custom_components/soccer_tracker/translations/en.json` to
   `translations/de.json` and translate the values. Keep the keys and the
   placeholders in curly braces (such as `{competition}`) unchanged.
2. Copy `messages/en.json` to `messages/de.json` and translate it the same way.
   Placeholders such as `{home}`, `{score_home}` and `{player}` are filled in
   by the integration.
3. Add `"de"` to `SUPPORTED_LANGUAGES` in `const.py`.
4. Add `"de": "Deutsch"` to `selector.language.options` in `strings.json` and in
   every `translations/*.json`.
5. Run the tests (`./run-tests.sh`). `tests/test_i18n.py` fails if a key is
   missing or extra in any language.

If a key is missing in `messages/<lang>.json` at runtime, the English text is used.
Home Assistant does the same for `translations/`.

## Translation guidelines

- Use the football terms that are normal in that language (Dutch: *aftrap*, *rust*,
  *strafschop*, *gele kaart*).
- Keep messages short; they are meant for notifications and text-to-speech.
- `strings.json` is the English source; `translations/en.json` must be identical
  (a test checks this).
