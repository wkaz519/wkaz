# Kioku Duo

An Anki add-on that gives [Kioku](https://github.com/krmanik/kioku) (Anki on
iOS) a touch interface for iPhone Duo. In progress: only the probe exists.

| Folder | What it is |
| --- | --- |
| `probe/` | Kioku Duo Probe: shows and logs the window, safe area and app details on the phone. Changes nothing in the collection. |
| `tools/build.py` | `python tools/build.py probe` writes `dist/kioku_duo_probe.ankiaddon` |
| `tests/` | `python -m pytest tests` (needs only pytest; UIKit is replaced by a stand-in) |

The probe's lines in `kioku.log` start with `[duo]`.
