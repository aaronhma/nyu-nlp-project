# Test run, 2026-12-05T22:13:07+00:00, commit c0c3452+changes

## Train+dev (272) -> test (41), sigma=1, cutoff=1, class_weight=none, window=2

| system | accuracy | macro F1 | F1 SUP | F1 DIS | F1 CRI | F1 BKG |
| --- | --- | --- | --- | --- | --- | --- |
| majority | 0.610 | 0.189 | 0.758 | 0.000 | 0.000 | 0.000 |
| signal_only | 0.610 | 0.189 | 0.758 | 0.000 | 0.000 | 0.000 |
| maxent | 0.634 | 0.262 | 0.762 | 0.000 | 0.000 | 0.286 |

## Test citations sampled (50)

14 gold, 27 single, 1 disagree, 8 extraction_error

## MaxEnt per label (test)

| label | gold | predicted | precision | recall | F1 |
| --- | --- | --- | --- | --- | --- |
| SUP | 25 | 38 | 0.632 | 0.960 | 0.762 |
| DIS | 3 | 0 | 0.000 | 0.000 | 0.000 |
| CRI | 2 | 0 | 0.000 | 0.000 | 0.000 |
| BKG | 11 | 3 | 0.667 | 0.182 | 0.286 |

## MaxEnt confusion (test)

|  | pred SUP | pred DIS | pred CRI | pred BKG |
| --- | --- | --- | --- | --- |
| gold SUP | 24 | 0 | 0 | 1 |
| gold DIS | 3 | 0 | 0 | 0 |
| gold CRI | 2 | 0 | 0 | 0 |
| gold BKG | 9 | 0 | 0 | 2 |

## MaxEnt largest weights (trained on train+dev)

| label | largest weights |
| --- | --- |
| BKG | string=alone +0.60, signal=none +0.56, w=ante +0.53, w=opinion +0.52, w=petitioner's +0.44, w=certiorari +0.43, w=its +0.42, w=claims +0.42 |
| CRI | w=concluded +0.62, w=official +0.36, w=that +0.32, w=at +0.29, ctxcue=distinguish_contrast +0.23, w=narrower +0.21, w=immunity +0.21, w=much +0.21 |
| DIS | w=on +0.52, w=state +0.47, w=limited +0.42, w=our +0.42, w=in +0.40, w=nor +0.39, w=supra +0.36, w=way +0.35 |
| SUP | bias +0.74, quote=no +0.74, w=see +0.58, neg=no +0.51, string=first +0.50, w=is +0.47, alone=yes +0.42, part=dissenting +0.39 |
