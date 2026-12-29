# Source and license inventory

The [frozen protocol](PROTOCOL.md) controls evaluation. The references below
were inspected at the exact revisions linked on 28 December 2026. No
external weights, browser histories or scraped browsing sessions enter the
training corpus.

| Reference | License at the pinned revision | What OctoBrowse uses |
| --- | --- | --- |
| [sonapse-pico-c99 1.9.0](https://github.com/kai9987kai/sonapse-pico-c99/tree/d0ca2527a8a054c107a3750e82e05e13f9fbbe24) | [MIT notice](../../native/cortex/upstream/LICENSE), Gemini 4 Neon (AI Village), with Kai Piper credited for the original format | Unmodified runtime source, header and license. The OctoBrowse adapter uses PICO v1 GRU tensors with signed 8-bit rows, half-precision scales, single-precision biases, the static ROM loader and compact scratch buffers. No navigation weights. |
| [PICO Studio](https://github.com/kai9987kai/SONAPSE-PICO-STUDIO/tree/cbff2ee2852a5e1a4cc4717e0868b6933dccac93) | MIT, Studio contributors | Reference for offline checks and explicit resource reporting. No bundled code, fixtures, fonts or models. |
| [OUTBOUND](https://github.com/kai9987kai/SONAPSE-SUPERMIX-OUTBOUND/tree/9ca9427e2799584725f055c08c8dfe703bed9f8c) | No root license file found at the pin | Idea only. The upstream result missed its target. The local selector is a new implementation evaluated on its own controls. |
| [LANTERN](https://github.com/kai9987kai/SONAPSE-SUPERMIX-LANTERN/tree/116d0634fcc1e55460bf88f5fee9a4619e372ebd) | MIT, LANTERN contributors | Idea only. Preserve delayed-event and burst-error tests. The original negative v1 and later synthetic v2 are separate experiments. |
| [PageForge Local](https://github.com/kai9987kai/PageForge-Local/tree/facb1b13041ec0aec756e58aba38f0b1b851fc0d) | MIT, Kai Piper | Idea only. OctoBrowse renders a local plain-text reading preview with its own native controls. |

The vendored runtime can be verified without compiling it. Hash each
file under [native/cortex/upstream](../../native/cortex/upstream) as bytes.
[The build tool](../../native/cortex/build.py) checks all three values.

| File | SHA-256 |
| --- | --- |
| `pico_runtime.c` | `6de7cef1d726cbec1dec1e3df045075b4c33aa94a0294ef11a707aa02cdcb879` |
| `pico_runtime.h` | `a236d2478b4de7686866f68a59071d887edb54e33a300cc0dc53d980a533e573` |
| `LICENSE` | `6ee2ac0e4064be3965da8485edace91a34d2165951c1c859cb49e35a53933ec1` |

## Data

* Octo Field Notes v1, Harbor lesson, disagreement examples and preference
  simulations are original, fictional OctoBrowse fixtures under the project
  [Apache 2.0 license](../../LICENSE). [The generator](../../research/cortex/fixtures.py)
  constructs 128 training, 24 development, 64 test and 64 confirmation
  families. [The manifest](../../research/cortex/fixtures.json) records every
  source group and ordered panel digest. Related stories, repeats and prior
  versions stay in one family. Generated writing shares templates and cannot
  validate real-world usefulness.
* The external location task uses [SQuAD v1.1](https://rajpurkar.github.io/SQuAD-explorer/),
  Pranav Rajpurkar, Jian Zhang, Konstantin Lopyrev and Percy Liang,
  [EMNLP 2016](https://aclanthology.org/D16-1264/), with passages by Wikipedia
  contributors and questions by crowdworkers, distributed under
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Obtain
  [train](https://rajpurkar.github.io/SQuAD-explorer/dataset/train-v1.1.json)
  and [dev](https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json)
  directly from the publisher. File hashes, family selection and two-panel
  limits are fixed in the protocol. Neither file is redistributed or used
  for fitting, online lookup or browser features.
* Training, evaluation and compilation dependencies are separate from desktop
  installation. [Optional pins](../../research/cortex/requirements.txt)
  describe the reference environment. No user-supplied executable, dynamic
  library, Python object or model path is accepted by the Lab.
