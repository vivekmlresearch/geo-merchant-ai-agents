"""Generate offline, non-customer evaluation cases. Run python -m evals.commerce_eval."""
from itertools import product

from geo_agent.commerce import ROLES, select, guidance
from geo_agent.scenarios import Scenario, calculate


def evaluate():
    scores = {"trajectory": 0, "constraints": 0, "optimality": 0}
    for key in ROLES:
        team = select("Review " + key)
        scores["trajectory"] += int(key in team and 2 <= len(team) <= 3 and all(guidance(t) for t in team))
    for price, cost, stock, limit in product((0, 100, 200), (0, 100, 300), (0, 5, 11), (0, 200, 900)):
        s = Scenario(question="Compare prices", price=100, proposed=price, cost=cost, fixed=300,
                     demand=12, expected=8, capacity=3, stock=stock, budget=limit)
        r = calculate(s)
        scores["constraints"] += int(0 <= r["units"] <= min(stock, 8) and r["cost"] <= limit)
        best = max((price-cost)*v-300 for v in range(min(stock, 8)+1) if v*cost <= limit)
        scores["optimality"] += int(best == r["profit"])
    print(scores)
    if scores != {"trajectory": 20, "constraints": 81, "optimality": 81}:
        raise SystemExit("Evaluation failed")


if __name__ == "__main__":
    evaluate()
