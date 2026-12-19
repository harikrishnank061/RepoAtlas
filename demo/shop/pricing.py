"""Deterministic pricing in integer cents."""


def calculate_total(unit_price_cents, quantity, discount_percent=0):
    """Apply a percentage discount with integer rounding, then add delivery."""
    if unit_price_cents < 0 or quantity <= 0:
        raise ValueError("Invalid price or quantity")
    if not 0 <= discount_percent <= 50:
        raise ValueError("Discount must be between zero and fifty percent")
    subtotal = unit_price_cents * quantity
    discounted = subtotal * (100 - discount_percent) // 100
    delivery = 0 if discounted >= 5000 else 499
    return discounted + delivery
