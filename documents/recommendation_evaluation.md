# Recommendation evaluation: baselines and hybrid (Hit@10 / MRR, test split)

Population: completed VGC battles with an upload time; unit = player-battle; identical teams of one player (per regulation) count once, at their earliest battle. Temporal split by UTC week within each regulation: train 70% / test 15% of the battles (validation in between); evaluated split: test. Leave-one-out: each member of a test team is hidden and ranked from the others; candidates already on the team are excluded. Every scorer is trained on the train weeks only. Popularity = usage in the same regulation and band. Lift = sum of the species-level lift of the candidate with each chosen member, pairs on fewer than 100 teams ignored (lift is co-occurrence, not synergy). Word2Vec = cosine similarity to the chosen members, one model per regulation (every band) trained on the kept train teams, tokens on fewer than 100 teams dropped (a baseline, not a validated recommender). Hybrid = 1 x usage + 0.03 x sum of (lift - 1) with the chosen members + 1 x usage-weighted mean of the win rate against the log5 expectation versus the 20 most-used species (pairs on fewer than 100 battles left out, never counted as 0) + 0.01 x gaps (rule-based role gap and type-weakness cover from the PokeAPI mechanics and the learnsets of the regulation's version group, in [0, 1]; a heuristic, not a measured effect); weights frozen after a grid search on the validation split (version 1847d9b8071c); candidates with fewer than 100 appearances are not ranked. Rating band = the player's own; 'all' is scored on its own, never summed from the bands. Cells with fewer than 100 test teams are skipped.

Not tuned on: gen9championsvgc2026regm-a (no validation team); the frozen weights, chosen on the other regulations, are applied there unchanged.

## Headline: Champions Reg M-A (gen9championsvgc2026regm-a), band all

5,617 test teams, 33,702 queries; popularity: Hit@10 0.419, MRR 0.179; lift: Hit@10 0.434, MRR 0.214; word2vec: Hit@10 0.162, MRR 0.068; hybrid: Hit@10 0.547, MRR 0.236.

Band all: the hybrid beats popularity on Hit@10 (0.547 vs 0.419) and beats popularity on MRR (0.236 vs 0.179).

The weights were not tuned on gen9championsvgc2026regm-a: it has no validation team (no week falls in its validation share), so the weights chosen on the other regulations are applied unchanged.

## gen9championsvgc2026regm-a

Word2Vec corpus: 77,962 kept train teams (every band; the train player-battles column is the n of popularity and lift).

| rating band | test teams | queries | train player-battles | Hit@10 popularity | MRR popularity | Hit@10 lift | MRR lift | Hit@10 word2vec | MRR word2vec | Hit@10 hybrid | MRR hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1200_1399 | 1,615 | 9,690 | 46,567 | 0.452 | 0.195 | 0.535 | 0.265 | 0.184 | 0.076 | 0.598 | 0.259 |
| 1400_1499 | 391 | 2,346 | 9,178 | 0.493 | 0.210 | 0.604 | 0.330 | 0.178 | 0.069 | 0.606 | 0.257 |
| 1500_plus | 325 | 1,950 | 6,620 | 0.505 | 0.218 | 0.598 | 0.363 | 0.218 | 0.086 | 0.583 | 0.282 |
| all | 5,617 | 33,702 | 158,634 | 0.419 | 0.179 | 0.434 | 0.214 | 0.162 | 0.068 | 0.547 | 0.236 |
| below_1200 | 3,032 | 18,192 | 85,595 | 0.387 | 0.164 | 0.414 | 0.204 | 0.142 | 0.061 | 0.494 | 0.210 |
| unknown | 254 | 1,524 | 10,674 | 0.418 | 0.179 | 0.482 | 0.252 | 0.164 | 0.070 | 0.492 | 0.221 |

Band all: the hybrid beats popularity on Hit@10 (0.547 vs 0.419) and beats popularity on MRR (0.236 vs 0.179).

The weights were not tuned on gen9championsvgc2026regm-a: it has no validation team (no week falls in its validation share), so the weights chosen on the other regulations are applied unchanged.

## gen9vgc2023regd

Word2Vec corpus: 831 kept train teams (every band; the train player-battles column is the n of popularity and lift).

| rating band | test teams | queries | train player-battles | Hit@10 popularity | MRR popularity | Hit@10 lift | MRR lift | Hit@10 word2vec | MRR word2vec | Hit@10 hybrid | MRR hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 147 | 878 | 1,786 | 0.462 | 0.250 | 0.407 | 0.291 | 0.323 | 0.198 | 0.510 | 0.282 |
| unknown | 147 | 878 | 1,786 | 0.462 | 0.250 | 0.407 | 0.291 | 0.323 | 0.198 | 0.510 | 0.282 |

Band all: the hybrid beats popularity on Hit@10 (0.510 vs 0.462) and beats popularity on MRR (0.282 vs 0.250).

## gen9vgc2024regf

Word2Vec corpus: 163,698 kept train teams (every band; the train player-battles column is the n of popularity and lift).

| rating band | test teams | queries | train player-battles | Hit@10 popularity | MRR popularity | Hit@10 lift | MRR lift | Hit@10 word2vec | MRR word2vec | Hit@10 hybrid | MRR hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1200_1399 | 5,096 | 30,490 | 144,094 | 0.436 | 0.208 | 0.416 | 0.195 | 0.270 | 0.098 | 0.556 | 0.252 |
| 1400_1499 | 1,033 | 6,179 | 40,731 | 0.458 | 0.214 | 0.536 | 0.242 | 0.284 | 0.101 | 0.619 | 0.291 |
| 1500_plus | 670 | 4,002 | 36,569 | 0.487 | 0.214 | 0.518 | 0.228 | 0.291 | 0.100 | 0.617 | 0.274 |
| all | 20,715 | 123,725 | 439,384 | 0.382 | 0.182 | 0.336 | 0.159 | 0.219 | 0.080 | 0.456 | 0.209 |
| below_1200 | 11,095 | 66,148 | 171,968 | 0.385 | 0.187 | 0.367 | 0.177 | 0.209 | 0.077 | 0.474 | 0.226 |
| unknown | 2,821 | 16,906 | 46,022 | 0.237 | 0.108 | 0.314 | 0.154 | 0.128 | 0.050 | 0.319 | 0.155 |

Band all: the hybrid beats popularity on Hit@10 (0.456 vs 0.382) and beats popularity on MRR (0.209 vs 0.182).

## gen9vgc2024regg

Word2Vec corpus: 227,239 kept train teams (every band; the train player-battles column is the n of popularity and lift).

| rating band | test teams | queries | train player-battles | Hit@10 popularity | MRR popularity | Hit@10 lift | MRR lift | Hit@10 word2vec | MRR word2vec | Hit@10 hybrid | MRR hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1200_1399 | 5,349 | 32,046 | 232,831 | 0.444 | 0.196 | 0.353 | 0.154 | 0.156 | 0.065 | 0.515 | 0.223 |
| 1400_1499 | 1,094 | 6,548 | 67,973 | 0.422 | 0.183 | 0.432 | 0.186 | 0.171 | 0.069 | 0.546 | 0.228 |
| 1500_plus | 681 | 4,068 | 55,970 | 0.448 | 0.184 | 0.384 | 0.158 | 0.165 | 0.069 | 0.568 | 0.226 |
| all | 30,989 | 185,260 | 665,462 | 0.352 | 0.162 | 0.248 | 0.110 | 0.130 | 0.053 | 0.389 | 0.171 |
| below_1200 | 13,684 | 81,637 | 270,956 | 0.398 | 0.187 | 0.323 | 0.147 | 0.138 | 0.056 | 0.465 | 0.216 |
| unknown | 10,181 | 60,961 | 37,732 | 0.228 | 0.108 | 0.280 | 0.132 | 0.099 | 0.042 | 0.308 | 0.150 |

Band all: the hybrid beats popularity on Hit@10 (0.389 vs 0.352) and beats popularity on MRR (0.171 vs 0.162).

## gen9vgc2025regh

Word2Vec corpus: 137,507 kept train teams (every band; the train player-battles column is the n of popularity and lift).

| rating band | test teams | queries | train player-battles | Hit@10 popularity | MRR popularity | Hit@10 lift | MRR lift | Hit@10 word2vec | MRR word2vec | Hit@10 hybrid | MRR hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1200_1399 | 4,464 | 26,659 | 170,158 | 0.394 | 0.190 | 0.320 | 0.153 | 0.217 | 0.088 | 0.489 | 0.239 |
| 1400_1499 | 737 | 4,408 | 38,232 | 0.438 | 0.192 | 0.434 | 0.192 | 0.254 | 0.101 | 0.561 | 0.260 |
| 1500_plus | 258 | 1,548 | 23,297 | 0.451 | 0.192 | 0.444 | 0.185 | 0.255 | 0.106 | 0.578 | 0.257 |
| all | 19,128 | 114,077 | 532,464 | 0.352 | 0.165 | 0.271 | 0.135 | 0.192 | 0.078 | 0.428 | 0.204 |
| below_1200 | 11,200 | 66,713 | 262,211 | 0.348 | 0.166 | 0.312 | 0.159 | 0.190 | 0.078 | 0.447 | 0.221 |
| unknown | 2,469 | 14,749 | 38,566 | 0.229 | 0.105 | 0.315 | 0.162 | 0.130 | 0.055 | 0.325 | 0.176 |

Band all: the hybrid beats popularity on Hit@10 (0.428 vs 0.352) and beats popularity on MRR (0.204 vs 0.165).

## gen9vgc2025regi

Word2Vec corpus: 225,555 kept train teams (every band; the train player-battles column is the n of popularity and lift).

| rating band | test teams | queries | train player-battles | Hit@10 popularity | MRR popularity | Hit@10 lift | MRR lift | Hit@10 word2vec | MRR word2vec | Hit@10 hybrid | MRR hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1200_1399 | 11,308 | 67,668 | 246,593 | 0.427 | 0.209 | 0.304 | 0.133 | 0.160 | 0.068 | 0.525 | 0.222 |
| 1400_1499 | 2,527 | 15,128 | 58,302 | 0.458 | 0.218 | 0.418 | 0.180 | 0.168 | 0.070 | 0.587 | 0.268 |
| 1500_plus | 1,641 | 9,827 | 37,856 | 0.489 | 0.239 | 0.422 | 0.178 | 0.182 | 0.077 | 0.598 | 0.272 |
| all | 41,480 | 247,779 | 706,662 | 0.381 | 0.189 | 0.260 | 0.120 | 0.143 | 0.061 | 0.450 | 0.195 |
| below_1200 | 21,077 | 125,714 | 318,373 | 0.385 | 0.187 | 0.297 | 0.134 | 0.135 | 0.058 | 0.456 | 0.202 |
| unknown | 4,927 | 29,442 | 45,538 | 0.239 | 0.122 | 0.317 | 0.162 | 0.118 | 0.052 | 0.353 | 0.184 |

Band all: the hybrid beats popularity on Hit@10 (0.450 vs 0.381) and beats popularity on MRR (0.195 vs 0.189).

## gen9vgc2025regj

Word2Vec corpus: 101,814 kept train teams (every band; the train player-battles column is the n of popularity and lift).

| rating band | test teams | queries | train player-battles | Hit@10 popularity | MRR popularity | Hit@10 lift | MRR lift | Hit@10 word2vec | MRR word2vec | Hit@10 hybrid | MRR hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1200_1399 | 3,566 | 21,274 | 110,227 | 0.426 | 0.189 | 0.347 | 0.162 | 0.199 | 0.079 | 0.511 | 0.229 |
| 1400_1499 | 811 | 4,847 | 36,026 | 0.423 | 0.203 | 0.420 | 0.199 | 0.215 | 0.086 | 0.558 | 0.263 |
| 1500_plus | 445 | 2,669 | 28,320 | 0.487 | 0.239 | 0.479 | 0.216 | 0.212 | 0.085 | 0.613 | 0.292 |
| all | 16,291 | 96,971 | 322,556 | 0.357 | 0.163 | 0.244 | 0.108 | 0.169 | 0.068 | 0.393 | 0.165 |
| below_1200 | 9,973 | 59,238 | 131,159 | 0.349 | 0.160 | 0.317 | 0.145 | 0.163 | 0.065 | 0.412 | 0.194 |
| unknown | 1,496 | 8,943 | 16,824 | 0.178 | 0.091 | 0.204 | 0.114 | 0.101 | 0.045 | 0.241 | 0.131 |

Band all: the hybrid beats popularity on Hit@10 (0.393 vs 0.357) and beats popularity on MRR (0.165 vs 0.163).

## gen9vgc2026regf

Word2Vec corpus: 183,515 kept train teams (every band; the train player-battles column is the n of popularity and lift).

| rating band | test teams | queries | train player-battles | Hit@10 popularity | MRR popularity | Hit@10 lift | MRR lift | Hit@10 word2vec | MRR word2vec | Hit@10 hybrid | MRR hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1200_1399 | 4,613 | 27,573 | 234,591 | 0.390 | 0.181 | 0.366 | 0.187 | 0.265 | 0.105 | 0.508 | 0.241 |
| 1400_1499 | 810 | 4,853 | 56,603 | 0.416 | 0.192 | 0.473 | 0.235 | 0.297 | 0.117 | 0.576 | 0.287 |
| 1500_plus | 406 | 2,430 | 41,876 | 0.430 | 0.197 | 0.424 | 0.180 | 0.271 | 0.115 | 0.563 | 0.252 |
| all | 21,544 | 128,616 | 723,256 | 0.319 | 0.152 | 0.293 | 0.147 | 0.210 | 0.083 | 0.395 | 0.191 |
| below_1200 | 11,332 | 67,500 | 316,904 | 0.340 | 0.171 | 0.330 | 0.173 | 0.218 | 0.085 | 0.438 | 0.222 |
| unknown | 4,383 | 26,260 | 73,282 | 0.165 | 0.083 | 0.271 | 0.143 | 0.112 | 0.047 | 0.280 | 0.151 |

Band all: the hybrid beats popularity on Hit@10 (0.395 vs 0.319) and beats popularity on MRR (0.191 vs 0.152).

## gen9vgc2026regi

Word2Vec corpus: 60,305 kept train teams (every band; the train player-battles column is the n of popularity and lift).

| rating band | test teams | queries | train player-battles | Hit@10 popularity | MRR popularity | Hit@10 lift | MRR lift | Hit@10 word2vec | MRR word2vec | Hit@10 hybrid | MRR hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1200_1399 | 2,435 | 14,541 | 70,891 | 0.434 | 0.197 | 0.340 | 0.147 | 0.186 | 0.072 | 0.516 | 0.225 |
| 1400_1499 | 497 | 2,968 | 15,209 | 0.496 | 0.214 | 0.539 | 0.261 | 0.231 | 0.088 | 0.607 | 0.301 |
| 1500_plus | 155 | 929 | 5,302 | 0.461 | 0.214 | 0.559 | 0.282 | 0.229 | 0.095 | 0.563 | 0.300 |
| all | 10,740 | 63,941 | 194,194 | 0.346 | 0.164 | 0.272 | 0.128 | 0.154 | 0.062 | 0.421 | 0.189 |
| below_1200 | 7,229 | 42,978 | 93,160 | 0.319 | 0.153 | 0.314 | 0.153 | 0.139 | 0.058 | 0.406 | 0.196 |
| unknown | 424 | 2,525 | 9,632 | 0.171 | 0.086 | 0.198 | 0.123 | 0.105 | 0.045 | 0.224 | 0.132 |

Band all: the hybrid beats popularity on Hit@10 (0.421 vs 0.346) and beats popularity on MRR (0.189 vs 0.164).

## Secondary (correlational): win rate of suggested completions

Per regulation x band, the win rate of the test player-battles with a leave-one-out query whose hidden member the hybrid ranks in its top 10 (the team played a completion the hybrid suggests) and of the others, against the band baseline (win rate of every scored test team of that regulation and band). Each kept (deduplicated) team counts once, at its earliest battle: the later games of a Bo3 set and reused teams are left out, so this is not the band baseline of every player-battle. A team with both kinds of query counts in both groups; groups under 100 player-battles are hidden. Correlation, not causation: it does not show that following a suggestion wins games.

| regulation | rating band | player-battles | baseline | suggested (n) | suggested vs baseline | other (n) | other vs baseline |
|---|---|---:|---:|---:|---:|---:|---:|
| gen9championsvgc2026regm-a | 1200_1399 | 1,615 | 38.6% | 38.8% (1,543) | +0.2 pp | 38.6% (1,341) | -0.0 pp |
| gen9championsvgc2026regm-a | 1400_1499 | 391 | 41.9% | 41.3% (380) | -0.6 pp | 41.6% (344) | -0.4 pp |
| gen9championsvgc2026regm-a | 1500_plus | 325 | 39.7% | 40.6% (310) | +1.0 pp | 39.7% (282) | +0.0 pp |
| gen9championsvgc2026regm-a | all | 5,617 | 43.6% | 43.5% (5,140) | -0.1 pp | 43.9% (4,840) | +0.3 pp |
| gen9championsvgc2026regm-a | below_1200 | 3,032 | 46.9% | 46.6% (2,713) | -0.3 pp | 47.3% (2,735) | +0.4 pp |
| gen9championsvgc2026regm-a | unknown | 254 | 44.1% | 42.5% (219) | -1.6 pp | 43.4% (226) | -0.7 pp |
| gen9vgc2023regd | all | 147 | 47.6% | 46.8% (126) | -0.8 pp | 47.8% (138) | +0.2 pp |
| gen9vgc2023regd | unknown | 147 | 47.6% | 46.8% (126) | -0.8 pp | 47.8% (138) | +0.2 pp |
| gen9vgc2024regf | 1200_1399 | 5,096 | 49.5% | 50.2% (4,628) | +0.6 pp | 49.3% (4,267) | -0.3 pp |
| gen9vgc2024regf | 1400_1499 | 1,033 | 48.9% | 49.5% (977) | +0.7 pp | 49.0% (865) | +0.1 pp |
| gen9vgc2024regf | 1500_plus | 670 | 51.5% | 51.3% (651) | -0.2 pp | 51.2% (557) | -0.3 pp |
| gen9vgc2024regf | all | 20,715 | 46.1% | 47.2% (16,678) | +1.2 pp | 45.6% (17,982) | -0.5 pp |
| gen9vgc2024regf | below_1200 | 11,095 | 43.2% | 44.4% (9,299) | +1.2 pp | 42.2% (9,636) | -1.0 pp |
| gen9vgc2024regf | unknown | 2,821 | 48.8% | 49.8% (1,901) | +1.0 pp | 48.6% (2,587) | -0.2 pp |
| gen9vgc2024regg | 1200_1399 | 5,349 | 48.8% | 49.0% (4,920) | +0.2 pp | 48.5% (4,855) | -0.3 pp |
| gen9vgc2024regg | 1400_1499 | 1,094 | 45.7% | 46.1% (1,032) | +0.4 pp | 45.2% (1,001) | -0.5 pp |
| gen9vgc2024regg | 1500_plus | 681 | 51.4% | 51.1% (652) | -0.3 pp | 51.9% (620) | +0.5 pp |
| gen9vgc2024regg | all | 30,989 | 46.8% | 47.5% (23,358) | +0.8 pp | 46.6% (29,063) | -0.1 pp |
| gen9vgc2024regg | below_1200 | 13,684 | 44.8% | 46.0% (11,772) | +1.1 pp | 44.3% (12,625) | -0.5 pp |
| gen9vgc2024regg | unknown | 10,181 | 48.1% | 48.4% (6,817) | +0.3 pp | 48.3% (9,803) | +0.1 pp |
| gen9vgc2025regh | 1200_1399 | 4,464 | 47.6% | 48.2% (3,988) | +0.6 pp | 47.2% (4,098) | -0.5 pp |
| gen9vgc2025regh | 1400_1499 | 737 | 49.7% | 49.9% (687) | +0.3 pp | 49.8% (656) | +0.2 pp |
| gen9vgc2025regh | 1500_plus | 258 | 51.6% | 52.4% (248) | +0.9 pp | 51.6% (223) | +0.0 pp |
| gen9vgc2025regh | all | 19,128 | 46.3% | 47.5% (15,175) | +1.2 pp | 46.0% (17,627) | -0.3 pp |
| gen9vgc2025regh | below_1200 | 11,200 | 44.9% | 46.1% (9,363) | +1.2 pp | 44.5% (10,170) | -0.4 pp |
| gen9vgc2025regh | unknown | 2,469 | 48.6% | 50.6% (1,723) | +2.0 pp | 48.7% (2,317) | +0.1 pp |
| gen9vgc2025regi | 1200_1399 | 11,308 | 46.9% | 47.4% (10,643) | +0.5 pp | 46.4% (10,499) | -0.5 pp |
| gen9vgc2025regi | 1400_1499 | 2,527 | 47.1% | 47.1% (2,467) | +0.0 pp | 47.1% (2,298) | +0.1 pp |
| gen9vgc2025regi | 1500_plus | 1,641 | 48.9% | 49.1% (1,614) | +0.2 pp | 48.6% (1,460) | -0.4 pp |
| gen9vgc2025regi | all | 41,480 | 46.0% | 46.8% (35,094) | +0.8 pp | 45.7% (38,680) | -0.3 pp |
| gen9vgc2025regi | below_1200 | 21,077 | 44.6% | 45.7% (18,513) | +1.1 pp | 44.3% (19,884) | -0.3 pp |
| gen9vgc2025regi | unknown | 4,927 | 48.3% | 49.0% (3,338) | +0.6 pp | 48.3% (4,582) | -0.0 pp |
| gen9vgc2025regj | 1200_1399 | 3,566 | 47.0% | 47.7% (3,332) | +0.7 pp | 46.8% (3,373) | -0.2 pp |
| gen9vgc2025regj | 1400_1499 | 811 | 46.6% | 46.7% (793) | +0.0 pp | 47.6% (746) | +1.0 pp |
| gen9vgc2025regj | 1500_plus | 445 | 50.1% | 50.3% (433) | +0.2 pp | 49.0% (384) | -1.2 pp |
| gen9vgc2025regj | all | 16,291 | 46.6% | 48.4% (13,044) | +1.9 pp | 46.2% (15,538) | -0.3 pp |
| gen9vgc2025regj | below_1200 | 9,973 | 45.9% | 47.5% (8,516) | +1.6 pp | 45.5% (9,581) | -0.4 pp |
| gen9vgc2025regj | unknown | 1,496 | 49.1% | 50.8% (883) | +1.7 pp | 49.2% (1,468) | +0.1 pp |
| gen9vgc2026regf | 1200_1399 | 4,613 | 46.8% | 47.5% (4,036) | +0.7 pp | 46.9% (3,944) | +0.2 pp |
| gen9vgc2026regf | 1400_1499 | 810 | 46.8% | 48.1% (734) | +1.3 pp | 46.9% (663) | +0.1 pp |
| gen9vgc2026regf | 1500_plus | 406 | 48.8% | 48.4% (384) | -0.3 pp | 50.0% (354) | +1.2 pp |
| gen9vgc2026regf | all | 21,544 | 45.9% | 46.6% (15,706) | +0.7 pp | 45.7% (19,142) | -0.3 pp |
| gen9vgc2026regf | below_1200 | 11,332 | 43.9% | 44.6% (9,116) | +0.7 pp | 43.3% (10,016) | -0.5 pp |
| gen9vgc2026regf | unknown | 4,383 | 50.0% | 51.1% (2,622) | +1.1 pp | 49.9% (4,105) | -0.1 pp |
| gen9vgc2026regi | 1200_1399 | 2,435 | 49.2% | 50.1% (2,263) | +1.0 pp | 48.6% (2,243) | -0.6 pp |
| gen9vgc2026regi | 1400_1499 | 497 | 48.3% | 48.5% (489) | +0.2 pp | 47.5% (446) | -0.8 pp |
| gen9vgc2026regi | 1500_plus | 155 | 54.2% | 53.6% (151) | -0.6 pp | 55.2% (143) | +1.1 pp |
| gen9vgc2026regi | all | 10,740 | 47.0% | 49.1% (8,796) | +2.1 pp | 46.3% (9,974) | -0.7 pp |
| gen9vgc2026regi | below_1200 | 7,229 | 45.9% | 48.5% (5,906) | +2.5 pp | 45.2% (6,764) | -0.8 pp |
| gen9vgc2026regi | unknown | 424 | 49.1% | 49.8% (225) | +0.7 pp | 48.9% (401) | -0.2 pp |
