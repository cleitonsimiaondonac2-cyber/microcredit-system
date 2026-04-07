from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.database import Client, Loan, LoanEstado, Payment, PaymentEstado, SessionLocal
from app.services.risk_engine import RiskEngine

router = APIRouter(prefix="/api/loans", tags=["loans"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class LoanCreate(BaseModel):
    cliente_id: int
    valor: Decimal = Field(..., gt=0)
    taxa_juros_mensal: Decimal = Field(..., gt=0)
    prazo_meses: int = Field(..., gt=0)


@router.post("", response_model=dict)
def create_loan(loan_data: LoanCreate, db: Session = Depends(get_db)):
    """Create a loan request - triggers automatic risk evaluation."""
    client = db.query(Client).filter(Client.id == loan_data.cliente_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente nao encontrado")

    risk_engine = RiskEngine()
    tempo_meses = 0
    if client.data_cadastro:
        delta = datetime.utcnow() - client.data_cadastro
        tempo_meses = delta.days // 30

    eval_data = {
        "historico_atrasos": client.historico_atrasos,
        "rendimento_mensal": float(client.rendimento_mensal or 0),
        "score_anterior": client.score_interno,
        "tempo_cliente_meses": tempo_meses,
    }

    evaluation = risk_engine.evaluate_client(eval_data, float(loan_data.valor), loan_data.prazo_meses)

    estado = LoanEstado.PENDENTE
    if evaluation["decision"] == "rejected":
        estado = LoanEstado.REJEITADO
    elif evaluation["decision"] == "approved":
        estado = LoanEstado.APROVADO

    db_loan = Loan(
        cliente_id=loan_data.cliente_id,
        valor=loan_data.valor,
        taxa_juros_mensal=loan_data.taxa_juros_mensal,
        prazo_meses=loan_data.prazo_meses,
        estado=estado,
        risco_aprovado=evaluation["score"],
        data_solicitacao=datetime.utcnow(),
    )
    db.add(db_loan)
    db.commit()
    db.refresh(db_loan)

    return {
        "message": "Solicitacao de emprestimo criada",
        "emprestimo": {
            "id": db_loan.id,
            "valor": float(db_loan.valor),
            "estado": db_loan.estado,
            "score_risco": evaluation["score"],
            "decisao": evaluation["decision"],
            "razoes": evaluation["reasons"],
        },
    }


@router.get("", response_model=list[dict])
def list_loans(status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Loan)
    if status:
        query = query.filter(Loan.estado == status)
    result = []
    for loan in query.all():
        result.append({
            "id": loan.id,
            "cliente_nome": loan.cliente.nome if loan.cliente else "N/A",
            "valor": float(loan.valor) if loan.valor else 0,
            "taxa_juros_mensal": float(loan.taxa_juros_mensal) if loan.taxa_juros_mensal else 0,
            "prazo_meses": loan.prazo_meses,
            "estado": loan.estado,
            "data_solicitacao": loan.data_solicitacao.isoformat() if loan.data_solicitacao else None,
        })
    return result


@router.get("/{loan_id}", response_model=dict)
def get_loan(loan_id: int, db: Session = Depends(get_db)):
    loan = db.query(Loan).filter(Loan.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Emprestimo nao encontrado")

    total_pago = sum(float(p.valor_pago or 0) for p in loan.pagamentos)
    total_devido = sum(float(p.valor_devido or 0) for p in loan.pagamentos)

    return {
        "id": loan.id,
        "cliente": loan.cliente.nome if loan.cliente else "N/A",
        "valor": float(loan.valor) if loan.valor else 0,
        "taxa_juros_mensal": float(loan.taxa_juros_mensal) if loan.taxa_juros_mensal else 0,
        "prazo_meses": loan.prazo_meses,
        "estado": loan.estado,
        "data_solicitacao": loan.data_solicitacao.isoformat() if loan.data_solicitacao else None,
        "data_aprovacao": loan.data_aprovacao.isoformat() if loan.data_aprovacao else None,
        "desembolso": loan.data_primeiro_desembolso.isoformat() if loan.data_primeiro_desembolso else None,
        "risco_aprovado": loan.risco_aprovado,
        "total_pago": total_pago,
        "total_devido": total_devido,
        "parcelas": len(loan.pagamentos),
    }


@router.post("/{loan_id}/approve", response_model=dict)
def approve_loan(loan_id: int, db: Session = Depends(get_db)):
    loan = db.query(Loan).filter(Loan.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Emprestimo nao encontrado")
    if loan.estado != LoanEstado.PENDENTE:
        raise HTTPException(status_code=400, detail=f"Emprestimo esta '{loan.estado}'")
    loan.estado = LoanEstado.APROVADO
    loan.data_aprovacao = datetime.utcnow()
    db.commit()
    return {"message": "Emprestimo aprovado com sucesso"}


@router.post("/{loan_id}/reject", response_model=dict)
def reject_loan(loan_id: int, db: Session = Depends(get_db)):
    loan = db.query(Loan).filter(Loan.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Emprestimo nao encontrado")
    if loan.estado != LoanEstado.PENDENTE:
        raise HTTPException(status_code=400, detail="Emprestimo nao esta pendente")
    loan.estado = LoanEstado.REJEITADO
    db.commit()
    return {"message": "Emprestimo rejeitado"}


@router.post("/{loan_id}/disburse", response_model=dict)
def disburse_loan(loan_id: int, db: Session = Depends(get_db)):
    """Disburse an approved loan - activates it and creates installments."""
    loan = db.query(Loan).filter(Loan.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Emprestimo nao encontrado")
    if loan.estado != LoanEstado.APROVADO:
        raise HTTPException(status_code=400, detail="Emprestimo nao esta aprovado")

    risk_engine = RiskEngine()
    installments = risk_engine.calculate_installments(
        float(loan.valor), float(loan.taxa_juros_mensal), loan.prazo_meses,
    )

    for inst in installments:
        payment = Payment(
            emprestimo_id=loan_id,
            parcela_numero=inst["parcela"],
            valor_devido=Decimal(str(inst["valor"])),
            valor_pago=Decimal("0"),
            data_vencimento=inst["data_vencimento"],
            estado=PaymentEstado.PENDENTE,
            juros_atraso=Decimal("0"),
        )
        db.add(payment)

    loan.estado = LoanEstado.ATIVO
    loan.data_primeiro_desembolso = datetime.utcnow()
    db.commit()

    return {"message": "Emprestimo desembolsado", "parcelas_criadas": len(installments)}


@router.get("/{loan_id}/installments", response_model=list[dict])
def get_installments(loan_id: int, db: Session = Depends(get_db)):
    loan = db.query(Loan).filter(Loan.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Emprestimo nao encontrado")
    result = []
    for pag in sorted(loan.pagamentos, key=lambda p: p.parcela_numero):
        result.append({
            "parcela_numero": pag.parcela_numero,
            "valor_devido": float(pag.valor_devido or 0),
            "valor_pago": float(pag.valor_pago or 0),
            "data_vencimento": pag.data_vencimento.isoformat() if pag.data_vencimento else None,
            "data_pagamento": pag.data_pagamento.isoformat() if pag.data_pagamento else None,
            "estado": pag.estado,
            "juros_atraso": float(pag.juros_atraso or 0),
        })
    return result
