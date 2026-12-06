"""Default delivery charges in S$ by method and weight band (FR-OP-04).

Placeholder figures until the real rates are agreed (open question 2).
"""

DELIVERY_RATES = [
    # method, up to grams, charge
    ("NEXT_DAY", 1000, "8.00"),
    ("NEXT_DAY", 5000, "12.00"),
    ("NEXT_DAY", 30000, "20.00"),
    ("THREE_DAY", 1000, "5.00"),
    ("THREE_DAY", 5000, "8.00"),
    ("THREE_DAY", 30000, "14.00"),
    ("ONE_WEEK", 1000, "3.00"),
    ("ONE_WEEK", 5000, "5.00"),
    ("ONE_WEEK", 30000, "9.00"),
]


def ensure_delivery_rates(rate_model) -> None:
    for method, max_weight_g, charge in DELIVERY_RATES:
        rate_model.objects.get_or_create(method=method, max_weight_g=max_weight_g, defaults={"charge": charge})
