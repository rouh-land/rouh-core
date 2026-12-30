# The instruments of the orb's own music

`samples.bin` holds a few recorded notes of each instrument the open orb's own piece plays (`rouh/static/app/orb_score.js`), cut short, looped, mixed to one channel and compressed to MP3; `samples.json` says where each note is.
`tools/orb_score/build_samples.py` makes both again from the source.

All of them come from the **Versilian Community Sample Library, VSCO 2 Community Edition**, by Versilian Studios LLC, <https://github.com/sgossner/VSCO-2-CE>, at commit `440300901dfe9275fd84e0b7763af1f8443ae62e`.
It is released under **CC0 1.0 Universal** (public domain dedication): <https://creativecommons.org/publicdomain/zero/1.0/>.
Nothing is owed for using, changing or passing them on; the credit is given because the library asks for it kindly.

| Instrument here | From the library |
|---|---|
| `piano` | Keys/Upright Piano, dynamic 2, sampled by Simon Dalzell of Ivy Audio |
| `harp` | Strings/Harp |
| `violins`, `violas`, `cellos` | Strings, the sections, sustained with vibrato, the quiet takes |
| `basses` | Strings/Solo Contrabass/SusVib |
| `horn` | Brass/F Horn/sus |

The piece itself is original, written for Rouh in `orb_score.js`, and is under Rouh's own licence like the rest of the code.
