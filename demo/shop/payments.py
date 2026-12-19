"""Simulated payment adapter. No actual payments are made."""


class PaymentDeclined(Exception):
    pass


class PaymentGateway:
    def __init__(self):
        self.receipts = {}

    def charge(self, order_id, amount_cents, token):
        """Idempotent charging returns the prior receipt for repeated order IDs."""
        if order_id in self.receipts:
            return self.receipts[order_id]
        if token == "declined":
            raise PaymentDeclined("Payment declined")
        receipt = {"order_id": order_id, "amount_cents": amount_cents, "status": "paid"}
        self.receipts[order_id] = receipt
        return receipt
