"""Inventory reservation and release for checkout."""


class Inventory:
    def __init__(self, stock):
        self.stock = dict(stock)
        self.reservations = {}

    def reserve(self, order_id, sku, quantity):
        """Reserve stock once per order. Reject insufficient inventory."""
        if order_id in self.reservations:
            return
        if quantity <= 0:
            raise ValueError("Quantity must be positive")
        if self.stock.get(sku, 0) < quantity:
            raise ValueError("Insufficient inventory")
        self.stock[sku] -= quantity
        self.reservations[order_id] = (sku, quantity)

    def release(self, order_id):
        """Restore inventory after failed payment; repeated releases are harmless."""
        reservation = self.reservations.pop(order_id, None)
        if reservation:
            sku, quantity = reservation
            self.stock[sku] += quantity
