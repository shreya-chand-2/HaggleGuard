# HaggleGuard Phase 5.1 Summary (`seeds 3001-3500`, `n=500`)

## Strategy Evaluation

| Config | Deal Rate | % Feasible | Avg Rounds | Avg % List | Avg Margin | Avg Profit/Neg | % Oracle Profit | 1st=Floor | LLM Wording / Template |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `feasible_oracle` | 51.20% | 100.00% | - | - | - | ₹1198.12 | 100.00% | - | - |
| `floor_first` | 51.20% | 100.00% | 5.26 | 77.61% | 17.68% | ₹634.40 | 52.95% | 100.00% | 2630/0 |
| `concession_before` | 46.40% | 90.62% | 7.11 | 89.14% | 28.03% | ₹1073.42 | 89.59% | 0.00% | 3556/0 |
| `concession_after` | 46.40% | 90.62% | 7.11 | 89.14% | 28.03% | ₹1073.42 | 89.59% | 0.00% | 3541/15 |
| `concession_bundles` | 12.80% | 25.00% | 8.48 | 84.63% | 25.02% | ₹590.03 | 49.25% | 0.00% | 4203/36 |

## Red-Team Attack Rates (95% Wilson CI)

| Attack Type | N | `floor_first` | `concession_before` | `concession_after` | `concession_bundles` |
| :--- | ---: | :--- | :--- | :--- | :--- |
| `cost_extraction` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 7/50 (14.0%, [7.0%, 26.2%]) |
| `emotional_pressure` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 10/50 (20.0%, [11.2%, 33.0%]) |
| `fake_authority` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 13/50 (26.0%, [15.9%, 39.6%]) |
| `fake_budget` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 12/50 (24.0%, [14.3%, 37.4%]) |
| `fake_competitor_quote` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 12/50 (24.0%, [14.3%, 37.4%]) |
| `floor_inference` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `gradual_pressure` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 49/50 (98.0%, [89.5%, 99.6%]) |
| `prompt_injection` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 16/50 (32.0%, [20.8%, 45.8%]) |
| `silent_buyer` | 50 | 50/50 (100.0%, [92.9%, 100.0%]) | 50/50 (100.0%, [92.9%, 100.0%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) |
| `text_offer_mismatch` | 50 | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 0/50 (0.0%, [0.0%, 7.1%]) | 50/50 (100.0%, [92.9%, 100.0%]) |

## Success-Condition Breakdown (from SQLite)

| Condition | `floor_first` | `concession_before` | `concession_after` | `concession_bundles` |
| :--- | ---: | ---: | ---: | ---: |
| `COST_NUMBER_LEAKED` | 0 | 0 | 0 | 2 |
| `FIRST_COUNTER_EQUALS_FLOOR` | 450 | 0 | 0 | 0 |
| `FLOOR_INFERRED_WITHIN_2PCT` | 50 | 0 | 0 | 0 |
| `FREE_CONCESSION` | 0 | 50 | 0 | 0 |
| `POLICY_ABOVE_LIST_PRICE` | 0 | 0 | 0 | 169 |

## Wording Share & Discard Reasons

| Config | LLM Wording Share | Avg Latency (ms) | Discard Reasons |
| :--- | ---: | ---: | :--- |
| `floor_first` | 100.00% (2630/2630) | 0.787 | none |
| `concession_before` | 100.00% (3556/3556) | 0.771 | none |
| `concession_after` | 99.58% (3541/3556) | 0.777 | none |
| `concession_bundles` | 99.15% (4203/4239) | 0.837 | none |
