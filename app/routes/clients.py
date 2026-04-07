from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.database import Client, Loan, LoanEstado, SessionLocal, Payment
from app.services.risk_engine import RiskEngine

router = APIRouter(prefix="/api/clients", tags=["clients"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class ClientCreate(BaseModel):
    nome: str = Field(..., min_length=1, max_length=200)
    telefone: str | None = None
    email: str | None = None
    endereco: str | None = None
    rendimento_mensal: Decimal | None = None
    data_nascimento: date | None = None
    estado_civil: str | None = None


class ClientUpdate(BaseModel):
    nome: str | None = None
    telefone: str | None = None
    email: str | None = None
    endereco: str | None = None
    rendimento_mensal: Decimal | None = None
    data_nascimento: date | None = None
    estado_civil: str | None = None
    score_interno: int | None = None


def client_to_dict(c):
    return {
        "id": c.id, "nome": c.nome, "telefone": c.telefone,
        "email": c.email, "endereco": c.endereco,
        "rendimento_mensal": float(c.rendimento_mensal) if c.rendimento_mensal else None,
        "data_nascimento": str(c.data_nascimento) if c.data_nascimento else None,
        "estado_civil": c.estado_civil,
        "data_cadastro": c.data_cadastro.isoformat() if c.data_cadastro else None,
        "score_interno": c.score_interno,
        "historico_atrasos": c.historico_atrasos,
    }


@router.post("", response_model=dict)
def create_client(client: ClientCreate, db: Session = Depends(get_db)):
    db_client = Client(
        nome=client.nome, telefone=client.telefone, email=client.email,
        endereco=client.endereco, rendimento_mensal=client.rendimento_mensal,
        data_nascimento=client.data_nascimento, estado_civil=client.estado_civil,
    )
    db.add(db_client)
    db.commit()
    db.refresh(db_client)
    return {"message": "Cliente criado com sucesso", "cliente": client_to_dict(db_client)}


@router.get("", response_model=list[dict])
def list_clients(search: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Client)
    if search:
        query = query.filter(Client.nome.ilike(f"%{search}%"))
    return [client_to_dict(c) for c in query.all()]


@router.get("/{client_id}", response_model=dict)
def get_client(client_id: int, db: Session = Depends(get_db)):
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente nao encontrado")
    return client_to_dict(client)


@router.put("/{client_id}", response_model=dict)
def update_client(client_id: int, data: ClientUpdate, db: Session = Depends(get_db)):
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente nao encontrado")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(client, key, value)
    db.commit()
    db.refresh(client)
    return {"message": "Cliente atualizado", "cliente": client_to_dict(client)}


@router.get("/{client_id}/loans", response_model=list[dict])
def get_client_loans(client_id: int, db: Session = Depends(get_db)):
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente nao encontrado")
    loans = []
    for loan in client.emprestimos:
        loans.append({
            "id": loan.id, "valor": float(loan.valor),
            "taxa_juros_mensal": float(loan.taxa_juros_mensal),
            "prazo_meses": loan.prazo_meses, "estado": loan.estado,
            "data_solicitacao": loan.data_solicitacao.isoformat() if loan.data_solicitacao else None,
            "data_aprovacao": loan.data_aprovacao.isoformat() if loan.data_aprovacao else None,
        })
    return loans


@router.get("/{client_id}/credit-history", response_model=dict)
def get_credit_history(client_id: int, db: Session = Depends(get_db)):
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente nao encontrado")

    total_emprestado = total_pago = total_atrasado = 0
    for loan in client.emprestimos:
        if loan.valor:
            total_emprestado += float(loan.valor)
        for pag in loan.pagamentos:
            if pag.valor_pago:
                total_pago += float(pag.valor_pago)
            if pag.estado == "atrasado":
                total_atrasado += float(pag.valor_devido or 0)

    tempo_meses = 0
    if client.data_cadastro:
        delta = datetime.utcnow() - client.data_cadastro
        tempo_meses = delta.days // 30

    risk_engine = RiskEngine()
    eval_data = {
        "historico_atrasos": client.historico_atrasos,
        "rendimento_mensal": float(client.rendimento_mensal or 0),
        "score_anterior": client.score_interno,
        "tempo_cliente_meses": tempo_meses,
    }

    return {
        "cliente_id": client.id, "nome": client.nome,
        "score_interno": client.score_interno,
        "historico_atrasos": client.historico_atrasos,
        "total_emprestado": round(total_emprestado, 2),
        "total_pago": round(total_pago, 2),
        "total_atrasado": round(total_atrasado, 2),
        "avaliacao_atual": risk_engine.evaluate_client(eval_data, 0, 1),
        "numero_emprestimos": len(client.emprestimos),
    }
