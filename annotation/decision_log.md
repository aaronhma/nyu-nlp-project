# Decision log

## Round 1 adjudication

**Scope:** every sampled record that was `disagree` (12), `unclear` (1), or `extraction_error` (39). The machine-readable rulings are in `adjudication.csv`; `citefunc` applies them on load.

**Outcome:** 13 records adjudicated to a label, 1 duplicate, 4 extraction flags overruled (real case citations), 34 extraction errors confirmed. No record is left `disagree` or `unclear`.

### General rulings

1. **Majority footnotes printed after a separate writing.** In several opinions the majority's footnotes come after a concurrence or dissent, so `opinion_part` names the wrong writing. Find the footnote marker in the text and label from the perspective of the writing it belongs to (108713 fns 27, 42, 49; 111159 fn 12; 107963 fn 4). `citefunc` now recomputes the part (footnotes included), and `uv run citefunc parts` lists every sampled citation whose part differs from the MAE file.
2. **A real case citation with a bad span** (extra words, or a name cut off) stays in the experiment with its label: ruling `valid`. It still counts as a span error in the extraction audit, because the flag stays in the annotation files. Tags that are not case citations stay `extraction_error`.
3. **A name and its reporter separated by a quotation** ("In Citizens United v. FEC, the Court concluded that '...' 558 U. S. ___") are one occurrence. The later tag is a `duplicate`.
4. **Contrasting this case with a precedent's setting is Distinguish/Contrast, even under *Cf.*** "Were this a criminal case, a more detailed showing might be necessary ... Cf. Colorado v. Symes" is anchored at "In a civil suit of this nature" and says the criminal cases' standard does not control a civil suit.
5. **Describing a precedent's facts to set up "ours are not of that kind" is Distinguish/Contrast.** This holds even when the comparison starts in the next paragraph, as long as no other citation intervenes (guideline, "Understanding the context" 2-3).
6. **A lower-court case relied on for a legal rule is Support.** A case cited as evidence of what courts used to hold is Background/Neutral (history).
7. **Crediting the source of a borrowed phrase is Background/Neutral.**
8. **Agency proceedings** (e.g., an ICC "Inclusion Case") are not case citations for this project.

### Rulings on disagreements and unclear items

| occurrence | labels before | ruling | why |
| --- | --- | --- | --- |
| 107963-023 | aaron SUP, paul DIS | DIS | General ruling 4. |
| 108713-043 | aaron SUP, eric BKG, paul SUP | SUP | Relied on, with Younger and Golden v. Zwickler, for the rule that so indirect an injury presents no case or controversy (6). |
| 108713-149 | aaron SUP, eric SUP, paul BKG | SUP | Stewart relies on Frankfurter's words for the open-ended meaning of "liberty"; the dissenting-opinion parenthetical doesn't change the citing passage's use. |
| 108713-188 | aaron BKG, eric BKG, paul SUP | BKG | Majority fn 27 (1): one of the 19th-century cases showing what American courts held at common law (6). |
| 108713-213 | aaron SUP, eric BKG, paul SUP | SUP | Majority fn 42 (1): supports the Court's own reason for dismissing the Victorian-morality rationale, "no court or commentator has taken the argument seriously." |
| 108713-228 | aaron SUP, eric SUP, paul SUP (unclear) | SUP | Majority fn 49 (1): "There is no immunity in Texas for the father who is not married to the mother" is the Court's own statement of law, resting on Hammett. All three chose SUP. |
| 110176-047 | aaron BKG, eric BKG, paul SUP | BKG | General ruling 7: footnote names the source of "like a loose cannon." |
| 110176-052 | aaron SUP (extraction), eric CRI, paul SUP | SUP | General ruling 2 (Dayton v. Brinkman; span starts in the Milliken I parenthetical). The dissent faults the court of appeals for ignoring Dayton, not Dayton itself. |
| 111159-011 | aaron SUP, paul DIS | DIS | General ruling 5: the pin cite closes a detailed account of Perkins; the Court then holds that Helicol's contacts are not "the kind ... the Court found to exist in Perkins." |
| 111159-025 | aaron DIS, paul SUP | DIS | Brennan: "Nothing in Perkins suggests ... that such contacts are a necessary minimum," so Perkins does not decide this question; in Part II he adds that Helicol's contacts, "unlike" Perkins', relate to the claim. |
| 111159-045 | aaron BKG, paul SUP | BKG | Majority fn 12 (1): reports how International Shoe characterized Rosenberg, offers an "arguable" reading, and declines to decide it. |
| 112218-010 | aaron BKG, paul SUP | BKG | Entick is identified in a parenthetical as part of the history of the general warrants (6). |
| 801500-036 | aaron DIS, eric CRI, paul CRI | CRI | "We disagree": the Court rejects the lower court's reliance on Poole, which Hartman abrogated, and treats arrest and prosecution claims as alike rather than distinguishing them. |
| 802972-004 | aaron CRI, alexander CRI, eric BKG, paul CRI | duplicate | General ruling 3: same occurrence as 802972-003 (Paul's comment says so too). |

### Rulings on extraction-error flags

- **Overruled (`valid`), real case citations with a bad span (general ruling 2):**
  - 802972-003 (Citizens United; now `gold` CRI, all four annotators agree);
  - 206187-108 (John Doe Agency);
  - 2621048-030 (Mareva);
  - 2655499-039 (Guidry).

  The last three have one annotator, so they are `single` until someone else labels them.
- **Confirmed, contested** (one annotator labeled the item normally): 107963-014, 108713-207, 111159-022, 111162-006, 111162-011, 111162-012, 112218-029, 2812588-058, 2812588-098, 2812588-129, 2812588-174, 801500-010, 801500-016, 802972-001.
  - They include running headers, the case's own caption, "Court's opinion" or "Court's judgment" in the same case, a statute fragment, a Senate report, and constitutional text.
  - Reasons per item are in `adjudication.csv`.
- **Confirmed, flagged by every annotator who labeled them:** the other 20, again with reasons in `adjudication.csv`. 107576-030 is an ICC proceeding (general ruling 8).
