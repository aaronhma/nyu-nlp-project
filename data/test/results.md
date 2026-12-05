# Test run, 2026-12-05T21:08:13+00:00, commit 0e1250a+changes

## Train+dev (190) -> test (32), sigma=1, cutoff=1, class_weight=none, window=2

| system | accuracy | macro F1 | F1 SUP | F1 DIS | F1 CRI | F1 BKG |
| --- | --- | --- | --- | --- | --- | --- |
| majority | 0.562 | 0.180 | 0.720 | 0.000 | 0.000 | 0.000 |
| signal_only | 0.562 | 0.180 | 0.720 | 0.000 | 0.000 | 0.000 |
| maxent | 0.531 | 0.238 | 0.667 | 0.000 | 0.000 | 0.286 |

## Test citations sampled (50)

6 gold, 26 single, 8 extraction_error, 10 unlabeled

## MaxEnt per label (test)

| label | gold | predicted | precision | recall | F1 |
| --- | --- | --- | --- | --- | --- |
| SUP | 18 | 27 | 0.556 | 0.833 | 0.667 |
| DIS | 3 | 0 | 0.000 | 0.000 | 0.000 |
| CRI | 2 | 0 | 0.000 | 0.000 | 0.000 |
| BKG | 9 | 5 | 0.400 | 0.222 | 0.286 |

## MaxEnt confusion (test)

|  | pred SUP | pred DIS | pred CRI | pred BKG |
| --- | --- | --- | --- | --- |
| gold SUP | 15 | 0 | 0 | 3 |
| gold DIS | 3 | 0 | 0 | 0 |
| gold CRI | 2 | 0 | 0 | 0 |
| gold BKG | 7 | 0 | 0 | 2 |

## MaxEnt largest weights (trained on train+dev)

| label | largest weights |
| --- | --- |
| BKG | string=last +0.58, w=also +0.51, w=opinion +0.44, w=app +0.43, w=consider +0.41, w=petitioner's +0.41, w=justice +0.41, w=appeals +0.40 |
| CRI | w=concluded +0.62, ctxcue=background_neutral +0.45, w=example +0.35, w=opinions +0.32, w=dissenting +0.31, w=for +0.31, w=vi +0.30, w=armis +0.30 |
| DIS | w=limited +0.47, w=we +0.46, w=did +0.37, w=way +0.35, w=seeking +0.33, w=appear +0.32, w=supra +0.31, w=denied +0.31 |
| SUP | w=see +0.76, bias +0.50, string=first +0.50, quote=no +0.47, alone=yes +0.47, w=is +0.45, w=are +0.44, w=to +0.41 |
