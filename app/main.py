from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent

from app.models.database import init_db
from app.routes.clients import router as clients_router
from app.routes.dashboard import router as dashboard_router
from app.routes.loans import router as loans_router
from app.routes.payments import router as payments_router

app = FastAPI(title="MicroCredito - Sistema de Gestao", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(clients_router)
app.include_router(loans_router)
app.include_router(payments_router)
app.include_router(dashboard_router)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "dashboard.html")


@app.get("/clientes", response_class=HTMLResponse)
async def clientes_page(request: Request):
    return templates.TemplateResponse(request, "clients.html")


@app.get("/emprestimos", response_class=HTMLResponse)
async def emprestimos_page(request: Request):
    return templates.TemplateResponse(request, "loans.html")


@app.get("/pagamentos", response_class=HTMLResponse)
async def pagamentos_page(request: Request):
    return templates.TemplateResponse(request, "payments.html")
