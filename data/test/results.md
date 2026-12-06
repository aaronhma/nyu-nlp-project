# Test run, 2026-12-06T22:22:14+00:00, commit 222dbf7+changes

## Train+dev (256) -> test (36), sigma=1, cutoff=1, class_weight=none, window=2

| system | accuracy | macro F1 | F1 SUP | F1 DIS | F1 CRI | F1 BKG |
| --- | --- | --- | --- | --- | --- | --- |
| majority | 0.667 | 0.200 | 0.800 | 0.000 | 0.000 | 0.000 |
| signal_only | 0.667 | 0.200 | 0.800 | 0.000 | 0.000 | 0.000 |
| maxent | 0.667 | 0.248 | 0.793 | 0.000 | 0.000 | 0.200 |

## Test citations sampled (50)

36 gold, 3 disagree, 1 unclear, 10 extraction_error

## MaxEnt per label (test)

| label | gold | predicted | precision | recall | F1 |
| --- | --- | --- | --- | --- | --- |
| SUP | 24 | 34 | 0.676 | 0.958 | 0.793 |
| DIS | 2 | 0 | 0.000 | 0.000 | 0.000 |
| CRI | 2 | 0 | 0.000 | 0.000 | 0.000 |
| BKG | 8 | 2 | 0.500 | 0.125 | 0.200 |

## MaxEnt confusion (test)

|  | pred SUP | pred DIS | pred CRI | pred BKG |
| --- | --- | --- | --- | --- |
| gold SUP | 23 | 0 | 0 | 1 |
| gold DIS | 2 | 0 | 0 | 0 |
| gold CRI | 2 | 0 | 0 | 0 |
| gold BKG | 7 | 0 | 0 | 1 |

## MaxEnt largest weights (trained on train+dev)

| label | largest weights |
| --- | --- |
| BKG | string=alone +0.63, w=ante +0.52, w=opinion +0.49, signal=none +0.47, w=petitioner's +0.45, w=claims +0.44, part=main +0.42, w=certiorari +0.42 |
| CRI | w=concluded +0.60, w=official +0.35, w=that +0.35, w=at +0.26, ctxcue=distinguish_contrast +0.23, w=had +0.23, w=immunity +0.21, w=litigate +0.21 |
| DIS | w=on +0.56, w=in +0.50, w=our +0.41, w=limited +0.41, w=supra +0.35, w=argues +0.35, w=supports +0.35, w=way +0.35 |
| SUP | quote=no +0.74, bias +0.73, w=see +0.59, string=first +0.48, w=is +0.47, neg=no +0.46, part=dissenting +0.43, alone=yes +0.39 |
