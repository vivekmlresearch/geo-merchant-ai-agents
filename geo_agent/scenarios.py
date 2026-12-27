"""Money in integer minor units. Scenario assumptions come from the merchant."""
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field

Quantity = Annotated[int, Field(ge=0, le=1_000_000)]
Money = Annotated[int, Field(ge=0, le=100_000_000)]


class Scenario(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    question: str = Field(min_length=3, max_length=300)
    price: Money
    cost: Money
    fixed: Money
    demand: Quantity
    stock: Quantity
    budget: Money
    proposed: Money
    expected: Quantity
    capacity: int = Field(ge=1, le=1000000)
    focus: str = Field(default="", max_length=32)
    rival: Money | None = None
    volatility: Quantity | None = None


def optimize(s):
    margin = s.proposed - s.cost
    maximum = min(s.expected, s.stock)
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        return (min(maximum, s.budget // s.cost if s.cost else maximum) if margin > 0 else 0), "Exact bound"
    model = cp_model.CpModel()
    units = model.new_int_var(0, maximum, "units")
    model.add(units * s.cost <= s.budget)
    model.maximize(units * (2 * margin - 1))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.max_time_in_seconds = 1
    status = solver.solve(model)
    if status != cp_model.OPTIMAL:
        raise ValueError("Optimizer did not prove an optimum")
    return solver.value(units), "OR-Tools CP-SAT"


def calculate(s):
    units, engine = optimize(s)
    affordable = s.budget // s.cost if s.cost else s.stock
    baseline = min(s.demand, s.stock, affordable) * (s.price - s.cost) - s.fixed
    margin = s.proposed - s.cost
    profit = units * margin - s.fixed
    downside = min(units, s.expected * 8 // 10) * margin - s.fixed
    return dict(baseline=baseline, profit=profit, delta=profit-baseline, units=units,
                margin=margin, downside=downside, cost=units*s.cost, engine=engine,
                shortage=max(0, s.expected-s.stock), trips=(units+s.capacity-1)//s.capacity,
                breakeven=(s.fixed+margin-1)//margin if margin > 0 else None)


def facts(s, r, profile, history):
    def money(x):
        return f"{x/100:,.2f}"
    return {
        "ceo": f"Modeled profit change {money(r['delta'])}.",
        "cfo": f"Operating profit {money(r['profit'])} after fixed costs of {money(s.fixed)}.",
        "location": f"Modeled fixed costs {money(s.fixed)}. No site traffic observation supplied.",
        "competitor": (f"Price gap {money(s.proposed-s.rival)}." if s.rival is not None else "No rival quote supplied."),
        "demand": f"Merchant assumption {s.expected} units, previously {s.demand}.",
        "pricing": f"Unit contribution {money(r['margin'])}. Break-even units {r['breakeven'] if r['breakeven'] is not None else 'undefined'}.",
        "inventory": f"Shortage {r['shortage']} units before budget constraints.",
        "logistics": f"Minimum {r['trips']} trips at {s.capacity} units per trip.",
        "supply-chain": f"Planned variable outlay {money(r['cost'])}.",
        "marketing": f"Incremental profit before extra campaign spend {money(r['delta'])}.",
        "customer": f"{len(history)} days of aggregate activity. No cohort data supplied.",
        "research": f"Test whether demand at {money(s.proposed)} reaches {s.expected} units.",
        "risk": f"20% lower demand scenario yields {money(r['downside'])}.",
        "digital-commerce": f"{s.stock} units available. Online listing URL {'supplied' if profile.get('website') else 'missing'}.",
        "storefront": "Opening hours " + ("supplied." if profile.get('hours') else "missing."),
        "negotiation": f"Unit cost headroom before fixed costs {money(r['margin'])}.",
        "simulation": f"Baseline {money(r['baseline'])}, proposed {money(r['profit'])}.",
        "evaluation": "Actual profit needed to score the proposed outcome.",
        "governance": "Draft only. No price or purchase has been published.",
        "optimization": f"{r['engine']} selected {r['units']} units subject to budget and stock."}
