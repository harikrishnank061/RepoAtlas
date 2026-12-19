"""Public service facade for the demonstration application."""
from .inventory import Inventory
from .orders import OrderService
from .payments import PaymentGateway


def create_service():
    return OrderService(Inventory({"book": 20, "pen": 100}), PaymentGateway())
