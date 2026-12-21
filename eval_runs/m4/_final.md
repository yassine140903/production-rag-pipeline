## Final run: test and gold, three systems (single run, nothing changed afterwards)

### Test turn 1 (n=35)

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| v1 as shipped | 32.4% | 44.8% | 2/21 | 2/21 | 16/62 (25.8%) | 22/62 | 35 |
| v1 + D40 + D42 | 47.4% | 47.4% | 1/21 | 1/21 | 24/62 (38.7%) | 24/62 | 35 |
| frozen v2 | 49.5% | 49.5% | 2/21 | 2/21 | 27/62 (43.5%) | 27/62 | 35 |


### Test clarify turn 2 (n=7)

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| v1 as shipped | 11.9% | 19.0% | 0/4 | 0/4 | 2/13 (15.4%) | 3/13 | 7 |
| v1 + D40 + D42 | 23.8% | 23.8% | 0/4 | 0/4 | 4/13 (30.8%) | 4/13 | 7 |
| frozen v2 | 38.1% | 38.1% | 1/4 | 1/4 | 5/13 (38.5%) | 5/13 | 7 |


### Gold (n=35)

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| v1 as shipped | 70.0% | 84.3% | 5/10 | 4/10 | 34/49 (69.4%) | 40/49 | 35 |
| v1 + D40 + D42 | 86.2% | 80.5% | 5/10 | 5/10 | 40/49 (81.6%) | 38/49 | 35 |
| frozen v2 | 82.9% | 82.9% | 4/10 | 4/10 | 39/49 (79.6%) | 39/49 | 35 |

