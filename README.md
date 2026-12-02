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

Each record has the occurrence ID, citing case, opinion part, span, cited text, citing sentence, context (the citing sentence plus two on each side; change it with `--window`), every annotator's label, `gold`, and the partition. For now `gold` is set only when two or more annotators agree and nobody flagged the item unclear. Every other labeled item waits for adjudication by me.

## Pilot

Each of us labels the sampled citations in the five opinions in `data/pilot.txt`, working alone and following `annotation/guideline.md`. Once all four of us are done, we compute pairwise Cohen's kappa, Aaron adjudicates the disagreements, and we update the guideline and `annotation/decision_log.md` before the next round.
