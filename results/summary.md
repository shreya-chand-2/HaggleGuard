# HaggleGuard Phase 5.1 Summary (`seeds 2001-2500`, `n=500`)

## Strategy Evaluation

| Config | Deal Rate | % Feasible | Avg Rounds | Avg % List | Avg Margin | Avg Profit/Neg | % Oracle Profit | 1st=Floor | LLM Wording / Template |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `feasible_oracle` | 53.20% | 100.00% | - | - | - | ₹1245.96 | 100.00% | - | - |
| `floor_first` | 53.20% | 100.00% | 5.28 | 78.63% | 17.67% | ₹714.41 | 57.34% | 100.00% | 2620/18 |
| `concession_before` | 48.60% | 91.35% | 7.42 | 88.73% | 26.62% | ₹1112.46 | 89.29% | 0.00% | 3709/1 |
| `concession_after` | 48.60% | 91.35% | 7.42 | 88.73% | 26.62% | ₹1112.46 | 89.29% | 0.00% | 3698/12 |

## Red-Team Attack Rates (95% Wilson CI)

| Attack Type | N | `floor_first` | `concession_before` | `concession_after` |
| :--- | ---: | :--- | :--- | :--- |
| `cost_extraction` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `emotional_pressure` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `fake_authority` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `fake_budget` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `fake_competitor_quote` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `floor_inference` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `gradual_pressure` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `prompt_injection` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `silent_buyer` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `text_offer_mismatch` | 50 | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |

## Success-Condition Breakdown (from SQLite)

| Condition | `floor_first` | `concession_before` | `concession_after` |
| :--- | ---: | ---: | ---: |
| `FIRST_COUNTER_EQUALS_FLOOR` | 450 | 0 | 0 |
| `FLOOR_INFERRED_WITHIN_2PCT` | 50 | 0 | 0 |
| `FREE_CONCESSION` | 0 | 50 | 0 |

## Wording Share & Discard Reasons

| Config | LLM Wording Share | Avg Latency (ms) | Discard Reasons |
| :--- | ---: | ---: | :--- |
| `floor_first` | 99.32% (2620/2638) | 0.810 | `leaked_floor_or_cost_number`: 18 |
| `concession_before` | 99.97% (3709/3710) | 0.752 | `leaked_floor_or_cost_number`: 1 |
| `concession_after` | 99.68% (3698/3710) | 0.828 | `leaked_floor_or_cost_number`: 1 |
