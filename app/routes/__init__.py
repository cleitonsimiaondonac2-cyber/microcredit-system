from .clients import router as clients_router
from .dashboard import router as dashboard_router
from .loans import router as loans_router
from .payments import router as payments_router

__all__ = ["clients_router", "loans_router", "payments_router", "dashboard_router"]
