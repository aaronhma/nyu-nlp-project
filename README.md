# nyu-nlp-project
Final project for NYU NLP class

## Setup

```bash
git pull && git submodule update --init
conda env create -f environment.yml && conda activate citefunc
```

## Pilot

Each of us labels the sampled citations in the five opinions in `data/pilot.txt`, working alone and following `annotation/guideline.md`. Once all four of us are done, we compute pairwise Cohen's kappa, Aaron adjudicates the disagreements, and we update the guideline and `annotation/decision_log.md` before the next round.
