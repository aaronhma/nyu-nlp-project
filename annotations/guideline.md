# Citation function annotation guideline

Version 1.1 (after adjudication round 1; see `decision_log.md`). Update this file and `decision_log.md` after each adjudication round.

## Annotation

For each sampled case citation, decide how the court uses the cited case in the passage around it. Choose one of four labels.

- **Labeling:** only rows with `sampled="yes"` in MAE. Everything else stays as is.
- **Unit:** one citation occurrence. A case name and its reporter ("McCulloch v. Maryland, 4 Wheat. 316") are *one* occurrence, and only the first tag is marked `sampled="yes"`.
- **Perspective:** the writing the citation appears in (`opinion_part`: main, concurring, or dissenting) – a dissent that relies on a case is giving Support, even if the majority disagrees.

## Labels

| Label | MAE value | The citing passage... | Typical signals | Example cue phrases |
| --- | --- | --- | --- | --- |
| Support | `support` | relies on the precedent for a rule or holding | none, *See*, *Accord*, *See also*, *Cf.* | "as we held in," "relied on" |
| Distinguish/Contrast | `distinguish_contrast` | says the precedent does not control because the facts or question differ | *Compare ... with* | "distinguishable," "unlike," "inapposite" |
| Criticize/Reject | `criticize_reject` | criticizes, rejects, limits, or overrules the precedent | *But see*, *Contra*, *But cf.* | "overrule," "we decline to follow," "wrongly decided" |
| Background/Neutral | `background_neutral` | cites it for history or general context without relying on it | *See generally* | "for a discussion of," "the history of" |

**Treat signals and cue phrases as clues, not rules.** Decide from what the passage says. A *See* can introduce a case the court then distinguishes, and many citations have no signal at all. Our research question asks whether text beyond the signal matters, so labels that just copy the signal would make the result circular. Be methodical here.

## Understanding the context

1. **Find the proposition.** A citation that stands as its own sentence ("*See* Smith v. Jones, 400 U.S. 1 (1970).") supports the sentence *before* it. A citation inside a sentence belongs to that sentence.
2. **Read the whole paragraph for context.** Criticism or distinguishing often comes a sentence or two after the citation.
3. **Stop at the next citation's proposition.** Don't apply a later case to an earlier one.

## Tie-breaker tests

- **Support or Background/Neutral?** If the legal claim in the passage loses its authority, the label is Support. If the passage only loses history, context, or a "for more on this" pointer, it's Background/Neutral.
- **Distinguish/Contrast or Criticize/Reject?** Ask whether the court says something is *wrong* with the precedent, or only that it's *different*. Different facts or a different question is Distinguish/Contrast. Faulting the precedent's reasoning, narrowing it, or overruling it is Criticize/Reject.
- **When a label still doesn't fit:** choose the closest one and set `unclear="yes"` (see below).

## Hard cases

- **Reported disagreement.** "The dissent, however, strongly disagreed with this framework. *Id.* at 393." Here the court is reporting someone else's view, not taking a position, so the label is Background/Neutral. Label the citing court's use, not the attitude it reports.
- **A later case, cited for history.** "In a subsequent case, the Court reevaluated similar restrictions. *See* Arizona Free Enterprise Club v. Bennett, 564 U.S. 721 (2011)." The label is Background/Neutral even though the signal is *See*.
- **The decision under review.** In the opening paragraphs, the opinion cites the lower court decision it is reviewing ("The Court of Appeals reversed. 699 F.2d 1219 (1983)."). Plain procedural history is Background/Neutral. If the passage says the lower court erred, the label is Criticize/Reject.
- **Parties' arguments.** "Petitioner contends that Smith controls." If the court responds in the same paragraph ("We disagree; Smith involved..."), label the court's response. If it never responds, the label is Background/Neutral.
- **String citations.** One signal can cover several cases ("*See* A; B; C."). Label each one. They usually share a label unless a parenthetical says otherwise.
- **Parentheticals.** "(Brennan, J., dissenting)" after a citation means it points to a separate opinion in the cited case. Still label by how the citing passage uses it.
- **Footnotes printed after a separate writing.** Some opinions print the majority's footnotes after a concurrence or dissent. Find the footnote marker in the text and label from the writing it belongs to, whatever `opinion_part` says.
- **Contrasting this case with a precedent's setting.** "Were this a criminal case, a more detailed showing might be necessary. Cf. Colorado v. Symes" in a civil case says the criminal cases' standard doesn't control here: Distinguish/Contrast, despite the *Cf.*
- **A borrowed phrase.** A footnote that only names where a quoted phrase comes from is Background/Neutral.
- **Dissents attacking the majority's cases.** "The Court's reliance on Smith is misplaced; Smith involved a federal statute." That says Smith is different, so the label is Distinguish/Contrast. "Smith was wrongly decided" is Criticize/Reject.

## `unclear`

Set `unclear="yes"` and say why in `comment` when:

- the context is too short, ambiguous, or curtailed to decide;
- two labels still fit equally after applying the tie-breakers;
- the tag isn't a case citation, or covers the wrong text. Write "extraction error" in `comment`, because those cases feed the extraction audit. If it is a real case citation with a bad span, still label it: the adjudicator can rule it valid and keep it.

Always pick your best label anyway. `unclear` is a status, not a fifth label, and the adjudicator needs your guess.

## Using MAE

1. Load `annotations/CITATION_FUNCTION.dtd`, then open your file from `annotations/<your name>/`. Never open files in `external/` (it's a submod).
2. Sort the citation table by `sampled`, and work through the `yes` rows in text order.
3. For each one, set `function`, set `unclear` if needed, and add a `comment` for anything non-obvious.
4. Don't add, delete, or resize tags, and don't edit any other attribute.
5. Save over the same file (it's your own copy).
6. Note how many minutes each file takes, since we report annotation time (we don't expect this to be perfect, so we may end up dropping this).

## Process

- Label independently, and don't discuss pilot items until all four of us have finished.
- After the pilot, we will compute agreement (Cohen's kappa for each pair), and Aaron will adjudicate disagreements.
- Every non-obvious ruling goes in `decision_log.md` with its occurrence ID (e.g. `111162-000`). The guideline gets updated before the next round.
