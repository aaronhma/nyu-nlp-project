# Citation Function in Supreme Court Opinions

![nyu torch](https://raw.githubusercontent.com/aaronhma/aaronhma/refs/heads/master/nyu.svg)

## NYU Fall 2026 CSCI-UA.0469 Natural Language Processing Final Project

## 📝 Research paper (coming soon) | [🎞️ Slides](slides.pdf)

> Our research question is *“Can a MaxEnt classifier using citation signals and surrounding text identify how Supreme Court opinions use cited cases more accurately than a majority-class baseline or citation-signal rules alone?”*

## Project members

- [Aaron Ma](https://github.com/aaronhma)
- Alexander Flores
- Eric Kim
- Paul Kim

## About

Court opinions cite earlier cases constantly, for different reasons. A court may rely on a case, distinguish its facts, criticize it, or overrule it. We’d build a system that finds each citation in an opinion and classifies how it’s being used. There are people (lawyers) who pay for this through Shepard’s and KeyCite, which are built almost entirely by hand, so there is a practical reason to automate it.

We will build a system that takes each citation in an opinion and classifies how the court is using it. Legal writing gives us precedence that scientific writing does not: Bluebook signals (viz. See, Cf., But see, Contra, See generally) often state a citation’s function outright. A signal is not always present, though, and it does not capture criticism stated elsewhere in the passage. Our question is whether the surrounding text adds enough meaningful context to measurably beat the signal-only rule.

## How to run

> [!NOTE]
> macOS is the only OS we have tested the code on.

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

   Extra labeled files from outside the random sample go in `annotations/additional_annotations/` as `<id>_annotated_<initials>_add.xml` (the initials name the annotator). A new opinion there needs a row in `data/assignments.csv` with set `additional` and split `train`: those opinions only ever train, and cross-validation never scores them (the proposal puts added examples in training only). In an opinion that is already sampled, each label goes to the citation with the same tag, never to a reused occurrence ID.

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
$ uv run python ~/Developer/nlp-hw/hw5/metrain_lbfgs.py data/features/train.feature data/features/hw5.model --cutoff 2 --sigma 1
```

7. Train on the train split and score the majority baseline, the signal baseline, and MaxEnt on dev:

```zsh
$ uv run citefunc dev
```

This prints accuracy, macro F1, and per-label F1 for each system, MaxEnt's precision and recall per label, its confusion matrix, and its largest weights per label. It writes every system's label for each dev citation to `data/predictions/dev.tsv`.

8. Run 5-fold cross-validation over the train and dev opinions (model selection):

```zsh
$ uv run citefunc cv            # every system, pooled over the folds -> data/predictions/cv.tsv
$ uv run citefunc cv --ablate   # MaxEnt with one feature group left out at a time
$ uv run citefunc cv --tune     # best settings on the grid of sigma, cutoff, class weight, window
```

`dev` and `cv` take the same options: `--sigma` (Gaussian prior, default 1), `--cutoff` (minimum number of training records a feature needs, default 1), `--class-weight none|balanced`, `--window` (default 2), `--drop <group> ...`, and `--gold-only`.

9. Score the test split, **once**, after every setting is frozen:

```zsh
$ uv run citefunc test
```

This trains all three systems on every labeled train and dev record with the default settings (sigma 1, cutoff 1, no class weights, window 2; it takes no options) and scores them on the test split. It writes:

- `data/test/results.md`: the same tables as `dev`;
- `data/test/predictions.tsv`: same columns as the dev predictions;
- `data/test/lock.json`: the date, commit, settings, scores, and a hash of the test labels.

While `lock.json` exists, `citefunc test` refuses to run again and says whether the test labels have changed since. Commit `data/test/` so everyone sees the run. Don't delete the lock to score again; if you have to, say so in the paper.

## Data cleanup

`citefunc` cleans the MAE data as it loads it:

- A case name and the reporter right after it ("Willner v. Committee on Character, 373 U.S. 96") are one citation, even where the sampler split them into two occurrences. If both halves were sampled, the second is a `duplicate` and is left out of the kappa and the models.
- A period inside a citation ("41 Wash. 2d 22") no longer ends the citing sentence.
- A Web of Law name tag that starts inside the citation before it ("...J., dissenting); Hanson v. Denckla") is cut at the semicolon.
- Sentences and contexts drop star paging ("*465"), footnote marks ("[1]"), and soft hyphens.
- Each citation's opinion part (main, concurring, dissenting) is recomputed from the text. The sampler's `opinion_part` missed some separate-writing headers (*MR. CHIEF JUSTICE*, star paging, "It is so ordered." on the same line, the slip-opinion layout) and gave the majority's footnotes printed after a dissent to that dissent. To list the sampled citations whose part changed, run:

```zsh
$ uv run citefunc parts
```

  The MAE files still show the old `opinion_part`, so annotators should label these from the writing named in the `part` column (guideline: perspective rule). Labeled ones need a second look.

Each record gets one `status`:

| status | meaning | used for modeling |
| --- | --- | --- |
| `gold` | two or more annotators chose the same label | yes |
| `adjudicated` | the adjudicator ruled a label in `annotation/adjudication.csv` | yes |
| `single` | one annotator labeled it so far | yes, until a second annotator labels it |
| `disagree` | annotators chose different labels | after adjudication |
| `unclear` | someone flagged it unclear | after adjudication |
| `extraction_error` | flagged unclear with "extraction error" in the comment | no (it goes to the extraction audit) |
| `duplicate` | the same citation as an earlier sampled occurrence | no |
| `unlabeled` | nobody has labeled it yet | no |

`label` is the label of a `gold`, `adjudicated`, or `single` record; `gold` is set for `gold` and `adjudicated` records. Adjudication rulings live in `annotation/adjudication.csv`, one row per occurrence:

- **Rulings:** a label, `extraction_error`, `valid` (overrules an extraction-error flag on a real case citation), or `duplicate`.
- **Reasons:** `annotation/decision_log.md` explains each ruling.
- **Duplicates:** `--gold-only` keeps `gold` and `adjudicated` records. `stats` shows the count for each status, the labels per split, and how each signal maps to labels on the training split only (so the signal baseline is fixed before anyone sees the dev data).

## Features

`citefunc/features.py` turns a record into `group=value` strings, one group per feature in the proposal (`signal`, `cue`/`ctxcue`, `w`, `neg`, `part`, `string`, `quote`, `alone`), so an ablation can drop one group at a time. The docstring at the top of that file says what each group holds.

## Model

- **MaxEnt** (`citefunc/maxent.py`) is my HW5 trainer (`metrain_lbfgs.py`) moved into the package, so nobody needs my HW5 folder:
  - binary features, a feature cutoff, a Gaussian prior, and L-BFGS-B;
  - plus an always-on `bias` feature, optional `balanced` class weights for the rare labels, and prediction.
- **Majority** predicts the most frequent label in the training data.
- **Signal only** maps each signal to a label with `SIGNAL_RULE` in `citefunc/experiment.py`:
  - the proposal's "typical signals" column;
  - signals that column leaves out follow Bluebook rule 1.2: *E.g.* and *See, e.g.,* count as Support, and *quoting* and *citing* count as no signal.
  - **Paul:** this mapping is provisional until you settle it, and it must not change after anyone looks at dev results.

Evaluation rules:

- **Which records:** only records with a `label` (`gold` or `single`) take part.
- **Folds:** cross-validation keeps every opinion in one fold, and macro F1 is computed once over all folds' predictions.
- **Macro F1:** averages the labels that occur in the gold labels or the predictions (as scikit-learn does). Dev has no Criticize/Reject yet, so dev macro F1 averages three labels.
- **Test set:** only `citefunc test` scores the test split (step 9), and only once. `dev`, `cv`, and `--tune` never touch it.

The prediction files have one row per citation: `occurrence_id`, `opinion`, `split`, `fold`, `status`, `signal`, `label` (the reference label), then the `majority`, `signal_only`, and `maxent` predictions. Join them with `data/records/records.jsonl` on `occurrence_id` to see the sentence and context for error analysis.

## Pilot

Each of us labels the sampled citations in the five opinions in `data/pilot.txt`, working alone and following `annotation/guideline.md`. Once all four of us are done, we compute pairwise Cohen's kappa, Aaron adjudicates the disagreements, and we update the guideline and `annotation/decision_log.md` before the next round.
