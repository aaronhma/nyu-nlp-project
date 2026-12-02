# nyu-nlp-project
Final project for NYU NLP class

> [!CAUTION]
> We are switching to uv rather than using conda.

## How to run

1. Install [uv](https://docs.astral.sh/uv/). On macOS, I recommend using Homebrew:

```zsh
$ brew install uv
```

2. Get the latest code and set up your local environment:

```zsh
$ git pull
$ uv sync
```

3. Save your labeled MAE files in `annotations/<your name>/` as `<id>_annotated_<initials>.xml`.

4. See label counts, pairwise kappa, and gold labels per split:

```zsh
$ uv run citefunc stats
```
5. Write one record per sampled citation to `data/records/records.jsonl`:

```zsh
$ uv run citefunc export
```

`citefunc` reads only the MAE files in `annotations/`. You need the Web of Law submodule (`git submodule update --init`) only to re-run `scripts/sample_citations.py`.

Each record has the occurrence ID, citing case, opinion part, span, cited text, citing sentence, context (the citing sentence plus two on each side; change it with `--window`), every annotator's label, `status`, `gold`, `label`, the partition, the Bluebook `signal` (for the signal baseline), and the MaxEnt `features`.

6. Write the MaxEnt training files (same format as HW5: tab-separated features, label last):

```zsh
$ uv run citefunc features
```

This writes `data/features/train.feature` and `dev.feature`, plus `train.ids` and `dev.ids` (the occurrence ID of each line). The test split is written only with `--test`, which is for the one final evaluation. `--gold-only` leaves out single-annotator labels. To check that the files train, run the HW5 trainer on them:

```zsh
$ uv run --no-project --with numpy --with scipy python ~/Developer/nlp-hw/hw5/metrain_lbfgs.py data/features/train.feature model.txt --cutoff 2 --sigma 1
```

## Data cleanup

`citefunc` cleans the MAE data as it loads it:

- A case name and the reporter right after it ("Willner v. Committee on Character, 373 U.S. 96") are one citation, even where the sampler split them into two occurrences. If both halves were sampled, the second is a `duplicate` and is left out of the kappa and the models.
- A period inside a citation ("41 Wash. 2d 22") no longer ends the citing sentence.
- A Web of Law name tag that starts inside the citation before it ("...J., dissenting); Hanson v. Denckla") is cut at the semicolon.
- Sentences and contexts drop star paging ("*465"), footnote marks ("[1]"), and soft hyphens.

Each record gets one `status`:

| status | meaning | used for modeling |
| --- | --- | --- |
| `gold` | two or more annotators chose the same label | yes |
| `single` | one annotator labeled it so far | yes, until a second annotator labels it |
| `disagree` | annotators chose different labels | after adjudication |
| `unclear` | someone flagged it unclear | after adjudication |
| `extraction_error` | flagged unclear with "extraction error" in the comment | no (it goes to the extraction audit) |
| `duplicate` | the same citation as an earlier sampled occurrence | no |
| `unlabeled` | nobody has labeled it yet | no |

`label` is the agreed label of a `gold` or `single` record; `gold` is set only for `gold` records. Every other labeled item waits for adjudication by me. `stats` shows the count for each status, the labels per split, and how each signal maps to labels on the training split only (so the signal baseline is fixed before anyone sees the dev data).

## Features

`citefunc/features.py` turns a record into `group=value` strings, one group per feature in the proposal (`signal`, `cue`/`ctxcue`, `w`, `neg`, `part`, `string`, `quote`, `alone`), so an ablation can drop one group at a time. The docstring at the top of that file says what each group holds.

## Pilot

Each of us labels the sampled citations in the five opinions in `data/pilot.txt`, working alone and following `annotation/guideline.md`. Once all four of us are done, we compute pairwise Cohen's kappa, Aaron adjudicates the disagreements, and we update the guideline and `annotation/decision_log.md` before the next round.
