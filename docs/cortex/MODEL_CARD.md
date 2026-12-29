# OCTO-CORTEX model and runtime card · 4.1

**Disposition** Experimental. The deterministic Cortex order was the
strongest simple baseline in all four panels. Native PICO lost to that
method on both independently written article panels. All learned choices
require an explicit action. No adjustment and Original ordering are the
defaults. See the [full measurements](TABLES.md), [study](RESULTS.md)
and [source and licensing audit](SOURCES.md).

## Browser relevance policy

| Property | Frozen value |
| --- | --- |
| Name and ABI | `octo-passage-1`, PICO v1 GRU, feature schema `octo-rank-55-v1` |
| Input | 55 finite numbers per passage in [0, 1], batch 1–64 |
| Output | Four logits in order unrelated, topic, supporting, direct |
| Capacity | 12 hidden units, a single step from zero for each candidate |
| Deployment payload | [browser.pico](../../octobrowse/cortex/data/browser.pico), 3,756 bytes including 808-byte prefix and 32-byte checksum |
| Payload SHA-256 | `408e1f3543e19c7bc63032b99e14f199a62106a8264a4beb9c4487eeed4c7d46` |
| Reference vectors | [golden.json](../../octobrowse/cortex/data/golden.json), 3 controls and 9 lesson passages |
| Vector SHA-256 | `84169e5d77d2adc7fb883743fb5f1d6859bf4cd27522af713915c403ce05fbb0` |
| Native library | `octo_pico.dll`, 107,520 bytes for Windows x64 |
| Library SHA-256 | `81bb539f27f53a4481e8bda3c63f44ec50df4d2a55c5863a1cb236316118846c` |
| Working buffers | 1,344-byte C structure per call plus 15,104 bytes for 64 float input and output rows. Python allocations, the OS loader and stack have separate costs |

The model scores the relevance of a passage to a question. It cannot
generate language, verify facts, infer a publisher's reliability, handle
browser actions or recommend whether a site is safe. The adapter reuses
the licensed upstream PICO runtime. **All browser policy weights are new.**
There are no maze weights or action mappings. PICO Studio, OUTBOUND,
LANTERN and PageForge supplied design references. The local experiments
have their own training and evidence.

### Features and baselines

[features.py](../../octobrowse/cortex/features.py) is the ordered schema.
The [fit receipt](../../research/cortex/weights/fit.json) lists every
position. Only the following bounded signals enter the adapter.

* Positions 0–14 cover the original lexical score, BM25, coverage, title
  match, quoted phrase, proximity, bigrams, term weights, density,
  first occurrence, length and a short opening-line heading proxy.
* 15–32 cover numbers, dates, units, negation, attribution, correction,
  query intent, definitions, title phrases, concentration and position.
* 33–42 encode relative recency, user-supplied primary and secondary
  labels, source kind, duplicate and same-site counts, prior revisions
  and clipping. The masked control zeroes this group. No host identifier
  or publisher quality is fed to the model. Capture and saved timestamps
  can differ substantially from the publication date.
* 43–54 encode query length and specificity, missing terms, concentration,
  repeated phrases, number and date matches, quotations, a negation change,
  a question mark and a constant.

B0 sorts up to 320 round-robin passage spans using the existing
`lexical_relevance_score`, retaining source order on ties. All methods
see the same first 64. On the frozen panels each pool already fits.
Library FTS5 and LIKE are separate, unchanged interfaces. B1 combines
0.42 × normalized BM25, 0.28 × weighted coverage, 0.16 × coverage,
0.06 × adjacent query-pair overlap, 0.05 × proximity × coverage,
0.09 × exact phrase and 0.03 × coverage for a count or date match.
Scores saturate at one.

C0 takes the softmax expected grade divided by three, then combines 68%
of B1 with 32% of this utility multiplied by `min(1, 2 × coverage)`.
With no matched passage covering half the terms or matching the phrase,
PICO abstains and B1 remains visible with an insufficient-evidence message.
The study still records prediction parity for these cases.

### Training and export

[Training](../../research/cortex/train.py) uses seed 4017 and 16,384
fictional training rows across 128 source families. Target counts are
10,496 unrelated, 3,840 topical, 512 supporting and 1,536 direct.
The fit uses Adam, step size 0.006, 36 epochs, shuffled batches of 128,
inverse-square-root class weighting and a 0.0001 penalty gradient on
weight matrices. There is no resampling. Recurrent and reset weights
are zero by construction. The 1,396 free parameters occupy 5,584 bytes
as float32. The model uses symmetric signed 8-bit weights with one
float16 scale per row, float32 biases and a fixed tensor map. See
[float parameters](../../research/cortex/weights/float.json) for offline
comparison and [model validation](../../octobrowse/cortex/model.py).

In development the float reference classified 3,002 of 3,072 rows
correctly and the packed version 3,006. Four decisions changed. All
12 golden decisions matched. Across all held-out and confirmation pools,
118 of 53,992 float versus packed decisions changed, including seven
first-result changes. The C99 and packed Python implementations had zero
class mismatches. Their maximum observed absolute logit deviation was
under 0.000005. Native equivalence to packed weights says nothing about
the retrieval advantage of those weights.

### Runtime boundary

The app has no model importer, user-specified native path, network
fallback or pickle loader. It reads at most the model limit plus one byte,
validates the exact header, dimensions, schema and tensor offsets, signed
quantization, finite bounded values, zero recurrent state, internal checksum
and full file pin. The Windows adapter checks the same model digest a
second time before invoking the static ROM loader. The outer wrapper
checks platform, canonical path, size, SHA-256, file identity and ABI.
It holds the source open against writes or replacement while loading.
Dependencies use the Windows system directory. Native calls take bounded
feature arrays and return four finite logits per item. Scratch state is
reset for each row. No page or Qt handle enters C.

Desktop inference and the optional diagnostic run on the window's worker.
A missing library, unavailable architecture, failed checksum or rejected
operation keeps the deterministic order usable. The separate packed Python
oracle supports offline diagnosis and research. It does not silently run
as a replacement learned browser model. A malformed distribution blocks
the Windows build checks. The x64 process ran under Windows ARM64 emulation.
No native ARM64, Linux or macOS binary is pinned.

The [integrity probe](../../research/cortex/check_payload.py) checks
the bundled policy in memory. It changes each bit individually, then
tries every shorter prefix and all 256 possible single-byte additions.
The [three Python versions](validation/policy-integrity.json) each
rejected all 34,060 changes in the Python validator and separately
in the pinned C99 adapter. The direct adapter check passed one valid
feature row with the actual buffer length. No rejected call changed
its output. The 12 valid vectors passed before and after, with the same
decision and logit tolerances as Model lab. The probe accepts no user
file. The results cover these specific file changes and interfaces.
They do not establish universal safety for arbitrary input.

## Next-inspection policy

[C1](../../research/cortex/selector.py) is a 26-coefficient logistic
predictor of useful unseen evidence trained on 46,848 offers, including
5,888 positives, from training families only. It uses 20 epochs and
batches of 256 with seed 4017. The coefficients represent 104 float32
bytes. Their [JSON container](../../research/cortex/weights/selector.json)
also includes schema, signal names and training metadata. Its SHA-256 is
`afbc0d47956a1b38c3e916c7aa7bc3554ee797b49ed643bb5779f0eef653136d`.

Each method receives the same candidate features and four choices.
New terms, wording, conflicts, ranks, document novelty, corrections,
dates and numeric cues are available. A reference ablation freezes the
initial offer features. Desktop [advice](../../octobrowse_ui/cortex/advisor.py)
runs separately on the worker and exposes a positive cue when available.
A product guard yields to **Coverage first** on repeats or unrelated
material. A user click is necessary to inspect any suggestion. Evaluation
of four forced choices does not measure the guarded interface.

## Preference update

[Feedback](../../octobrowse/cortex/feedback.py) has eight key-specific
records. Each holds simple, adaptive and slow signed integers within
−127 to 127 and a saturating 0–65,535 vote count. The simple and slow
mix rates are 16/128 and 8/128. [The experimental rates](../../octobrowse/cortex/rates.py)
are 19, 29, 35, 16, 16, 4, 23, 26, 25, 20, 16 and 4 over 128. Agreement,
magnitude and accepted-vote lag choose a cell. Rates were fitted offline
using 96 independent calibration streams per regime. No browser learning
can alter weights or the table.

A receipt binds the exact passage and source generation to the analysis,
scope and sequence. Only an explicit, eligible, single-use reward updates
the state. Adjustments are at most 0.025 in absolute value, require at least
half term coverage and reorder only contiguous candidates matching the
same query terms. No change to identity, wording, provenance or Original
order is permitted. Stronger recovery in one simulated regime cannot be
generalized to user preferences.

## Intended limits

The synthetic families share writing templates. SQuAD has incomplete
positive labels, largely English encyclopedic passages and no natural
browser relevance judgments. Date and negation cues have limited lexical
coverage. Unicode support does not imply equally good multilingual ranking.
No personal data was used for training, no product behavior was tuned
against a newly selected seed, and no human study was performed.
