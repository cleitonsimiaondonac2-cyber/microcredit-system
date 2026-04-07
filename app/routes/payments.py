from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.database import Loan, LoanEstado, Payment, PaymentEstado, SessionLocal
from app.services.risk_engine import RiskEngine

router = APIRouter(prefix="/api/payments", tags=["payments"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class PaymentCreate(BaseModel):
    emprestimo_id: int
    parcela_numero: int
    valor: Decimal = Field(..., gt=0)


@router.post("", response_model=dict)
def register_payment(data: PaymentCreate, db: Session = Depends(get_db)):
    """Register a payment against a specific installment."""
    loan = db.query(Loan).filter(Loan.id == data.emprestimo_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Emprestimo nao encontrado")
    if loan.estado not in (LoanEstado.ATIVO, LoanEstado.ATRASADO):
        raise HTTPException(status_code=400, detail="Emprestimo nao esta ativo")

    installment = db.query(Payment).filter(
        Payment.emprestimo_id == data.emprestimo_id,
        Payment.parcela_numero == data.parcela_numero,
    ).first()
    if not installment:
        raise HTTPException(status_code=404, detail="Parcela nao encontrada")
    if installment.estado == PaymentEstado.PAGO:
        raise HTTPException(status_code=400, detail="Parcela ja esta paga")

    total_due = float(installment.valor_devido or 0) + float(installment.juros_atraso or 0)
    new_valor_pago = float(installment.valor_pago or 0) + float(data.valor)

    installment.valor_pago = Decimal(str(new_valor_pago))
    installment.data_pagamento = date.today()
    installment.estado = PaymentEstado.PAGO if new_valor_pago >= total_due else PaymentEstado.PENDENTE
    db.commit()

    all_paid = all(
        p.estado in (PaymentEstado.PAGO, PaymentEstado.PERDOADO)
        for p in loan.pagamentos
    )
    if all_paid:
        loan.estado = LoanEstado.PAGO
        if loan.cliente:
            loan.cliente.score_interno = min(100, loan.cliente.score_interno + 5)
        db.commit()

    return {
        "message": "Pagamento registrado",
        "parcela": data.parcela_numero,
        "valor_pago": data.valor,
        "estado_parcela": installment.estado,
    }


@router.get("", response_model=list[dict])
def list_payments(loan_id: int | None = None, status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Payment).join(Loan)
    if loan_id:
        query = query.filter(Payment.emprestimo_id == loan_id)
    if status:
        query = query.filter(Payment.estado == status)
    result = []
    for p in query.all():
        result.append({
            "id": p.id, "emprestimo_id": p.emprestimo_id,
            "parcela_numero": p.parcela_numero,
            "valor_devido": float(p.valor_devido or 0),
            "valor_pago": float(p.valor_pago or 0),
            "data_vencimento": p.data_vencimento.isoformat() if p.data_vencimento else None,
            "data_pagamento": p.data_pagamento.isoformat() if p.data_pagamento else None,
            "estado": p.estado,
            "juros_atraso": float(p.juros_atraso or 0),
        })
    return result


@router.get("/overdue", response_model=list[dict])
def list_overdue(db: Session = Depends(get_db)):
    """List all overdue installments."""
    today = date.today()
    overdue = db.query(Payment).join(Loan).filter(
        Payment.data_vencimento < today,
        Payment.estado != PaymentEstado.PAGO,
        Payment.estado != PaymentEstado.PERDOADO,
    ).all()

    risk_engine = RiskEngine()
    result = []
    for p in overdue:
        days_late = (today - p.data_vencimento).days if p.data_vencimento else 0
        penalty = risk_engine.calculate_late_penalty(days_late, float(p.valor_devido or 0))
        if days_late > 0 and float(p.juros_atraso or 0) < penalty:
            p.juros_atraso = Decimal(str(penalty))
        result.append({
            "payment_id": p.id, "emprestimo_id": p.emprestimo_id,
            "cliente": p.emprestimo.cliente.nome if p.emprestimo and p.emprestimo.cliente else "N/A",
            "parcela_numero": p.parcela_numero,
            "valor_devido": float(p.valor_devido or 0),
            "juros_atraso": float(p.juros_atraso or 0),
            "total_devido": float(p.valor_devido or 0) + float(p.juros_atraso or 0),
            "dias_atraso": days_late,
            "data_vencimento": p.data_vencimento.isoformat() if p.data_vencimento else None,
        })
    db.commit()
    return result


@router.post("/apply-late-fees", response_model=dict)
def apply_late_fees(db: Session = Depends(get_db)):
    """Apply late fees to all overdue installments."""
    today = date.today()
    overdue = db.query(Payment).filter(
        Payment.data_vencimento < today,
        Payment.estado != PaymentEstado.PAGO,
        Payment.estado != PaymentEstado.PERDOADO,
    ).all()

    risk_engine = RiskEngine()
    applied = 0
    for p in overdue:
        days_late = (today - p.data_vencimento).days
        if days_late <= 0:
            continue
        penalty = risk_engine.calculate_late_penalty(days_late, float(p.valor_devido or 0))
        p.juros_atraso = Decimal(str(penalty))
        if p.estado != PaymentEstado.PENDENTE:
            p.estado = PaymentEstado.ATRASADO
        loan = p.emprestimo
        if loan and loan.estado != LoanEstado.ATRASADO:
            loan.estado = LoanEstado.ATRASADO
            if loan.cliente and loan.cliente.historico_atrasos < 100:
                loan.cliente.historico_atrasos += 1
                loan.cliente.score_interno = max(0, loan.cliente.score_interno - 3)
        applied += 1
    db.commit()
    return {"message": f"Juros de atraso aplicados a {applied} parcelas"}
