# Test run, 2026-12-05T22:07:13+00:00, commit 77b5148+changes

## Train+dev (244) -> test (32), sigma=1, cutoff=1, class_weight=none, window=2

| system | accuracy | macro F1 | F1 SUP | F1 DIS | F1 CRI | F1 BKG |
| --- | --- | --- | --- | --- | --- | --- |
| majority | 0.562 | 0.180 | 0.720 | 0.000 | 0.000 | 0.000 |
| signal_only | 0.562 | 0.180 | 0.720 | 0.000 | 0.000 | 0.000 |
| maxent | 0.531 | 0.212 | 0.681 | 0.000 | 0.000 | 0.167 |

## Test citations sampled (50)

6 gold, 26 single, 8 extraction_error, 10 unlabeled

## MaxEnt per label (test)

| label | gold | predicted | precision | recall | F1 |
| --- | --- | --- | --- | --- | --- |
| SUP | 18 | 29 | 0.552 | 0.889 | 0.681 |
| DIS | 3 | 0 | 0.000 | 0.000 | 0.000 |
| CRI | 2 | 0 | 0.000 | 0.000 | 0.000 |
| BKG | 9 | 3 | 0.333 | 0.111 | 0.167 |

## MaxEnt confusion (test)

|  | pred SUP | pred DIS | pred CRI | pred BKG |
| --- | --- | --- | --- | --- |
| gold SUP | 16 | 0 | 0 | 2 |
| gold DIS | 3 | 0 | 0 | 0 |
| gold CRI | 2 | 0 | 0 | 0 |
| gold BKG | 8 | 0 | 0 | 1 |

## MaxEnt largest weights (trained on train+dev)

| label | largest weights |
| --- | --- |
| BKG | part=main +0.58, w=also +0.53, ctxcue=support +0.51, w=ante +0.49, w=app +0.48, w=opinion +0.48, string=alone +0.44, w=petitioner's +0.43 |
| CRI | w=concluded +0.63, ctxcue=background_neutral +0.50, w=example +0.35, w=armis +0.33, w=et +0.33, w=trespass +0.33, w=vi +0.33, w=for +0.32 |
| DIS | w=we +0.50, w=limited +0.48, w=in +0.42, w=supra +0.40, w=appellants +0.38, w=seeking +0.38, w=appear +0.37, w=did +0.36 |
| SUP | w=see +0.61, bias +0.61, quote=no +0.59, string=first +0.48, w=is +0.44, w=congress +0.44, neg=no +0.44, alone=yes +0.43 |
