# Helping with the kit

1. Fork the repository, clone your fork and turn on the leak check once:
   `git config core.hooksPath .githooks`
2. Make your change on a branch, then open a pull request that says what it does and how you tried it.

## Never include
- Course files, or guides, questions and apps made from them, even as an example or in a screenshot.
- Your progress export, exam dates, API keys or `_hub/`.

To show a bug, use the sample course in `_system/example/`, or make up a small one. Your commits show the name and email
set in Git. GitHub can give you a private address: Settings → Emails → "Keep my email addresses private".

## The leak check
`python _system/share/check.py` runs before each commit and push, and on every pull request. It lets a file in only if
`_system/share/allowed-files.txt` lists it and it holds no email address, personal folder path or key. If you add a file,
add its line there. PDFs, slides, databases and programs are always refused.
Pictures are allowed only as PNG files in `docs/images/`, and only of a made-up course, never of a real one.
You can list words of your own, such as your name, in `.private-words.txt`; Git ignores that file.

A check on GitHub runs after the upload, so it can't take a leak back. Turn on the local one.

## Where things are
- `.agents/`: the instructions agents follow. After editing, run `python _system/tools/guide.py sync-agents`.
- `_system/tools/guide.py`: everything mechanical. Standard library only.
- `_system/tools/video.py`: reads recordings and video links. It installs its packages in `_system/_video/`, which Git ignores.
- `_system/app/app.js`: the practice app. `_system/ui/`: its interface components; see the README there to rebuild.

Test with `python _system/tools/guide.py export "_system/example/Corporate Finance (sample)"`.

By contributing you agree that your work is published under the MIT licence, and that it is yours to give. Only bring in
code whose licence allows republishing, and add it to `THIRD_PARTY.md`.
