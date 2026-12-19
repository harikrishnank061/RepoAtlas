"""Checkout orchestration and inventory compensation."""
from .inventory import Inventory
from .payments import PaymentGateway, PaymentDeclined
from .pricing import calculate_total


class OrderService:
    def __init__(self, inventory: Inventory, payments: PaymentGateway):
        self.inventory = inventory
        self.payments = payments
        self.completed = {}

    def checkout(self, order_id, sku, quantity, unit_price_cents, token, discount_percent=0):
        """Reserve inventory, charge payment, and release stock if payment fails."""
        if order_id in self.completed:
            return self.completed[order_id]
        total = calculate_total(unit_price_cents, quantity, discount_percent)
        self.inventory.reserve(order_id, sku, quantity)
        try:
            receipt = self.payments.charge(order_id, total, token)
        except PaymentDeclined:
            self.inventory.release(order_id)
            raise
        self.completed[order_id] = receipt
        return receipt
