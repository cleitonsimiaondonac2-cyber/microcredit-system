from datetime import date
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.models.database import Client, Loan, LoanEstado, Payment, PaymentEstado, SessionLocal

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/stats", response_model=dict)
def get_dashboard_stats(db: Session = Depends(get_db)):
    active_loans = db.query(Loan).filter(
        Loan.estado.in_([LoanEstado.ATIVO, LoanEstado.ATRASADO, LoanEstado.APROVADO])
    ).all()

    total_emprestado = sum(float(l.valor or 0) for l in active_loans)
    total_recebido = sum(
        float(pag.valor_pago or 0)
        for loan in active_loans
        for pag in loan.pagamentos
    )

    completed_loans = db.query(Loan).filter(Loan.estado == LoanEstado.PAGO).all()
    for loan in completed_loans:
        for pag in loan.pagamentos:
            total_recebido += float(pag.valor_pago or 0)
            total_emprestado += float(loan.valor or 0)

    today = date.today()
    overdue_payments = db.query(Payment).filter(
        Payment.data_vencimento < today,
        Payment.estado != PaymentEstado.PAGO,
        Payment.estado != PaymentEstado.PERDOADO,
    ).all()
    total_atrasado = sum(float(p.valor_devido or 0) for p in overdue_payments)
    total_juros_atraso = sum(float(p.juros_atraso or 0) for p in overdue_payments)

    pending_payments = db.query(Payment).filter(
        Payment.data_vencimento >= today,
        Payment.estado != PaymentEstado.PAGO,
    ).all()
    total_pendente = sum(float(p.valor_devido or 0) for p in pending_payments)

    taxa_inadimplencia = (total_atrasado / total_emprestado * 100) if total_emprestado > 0 else 0

    numero_clientes_ativos = db.query(Client).join(Loan).filter(
        Loan.estado.in_([LoanEstado.ATIVO, LoanEstado.ATRASADO, LoanEstado.APROVADO])
    ).distinct().count()

    numero_emprestimos_ativos = db.query(Loan).filter(
        Loan.estado.in_([LoanEstado.ATIVO, LoanEstado.APROVADO])
    ).count()

    numero_emprestimos_atrasados = db.query(Loan).filter(
        Loan.estado == LoanEstado.ATRASADO
    ).count()

    status_dist = {}
    for loan in db.query(Loan).all():
        status_dist[loan.estado] = status_dist.get(loan.estado, 0) + 1

    return {
        "total_emprestado": round(total_emprestado, 2),
        "total_recebido": round(total_recebido, 2),
        "total_pendente": round(total_pendente, 2),
        "total_atrasado": round(total_atrasado, 2),
        "total_juros_atraso": round(total_juros_atraso, 2),
        "taxa_inadimplencia": round(taxa_inadimplencia, 2),
        "numero_clientes_ativos": numero_clientes_ativos,
        "numero_emprestimos_ativos": numero_emprestimos_ativos,
        "numero_emprestimos_atrasados": numero_emprestimos_atrasados,
        "distribuicao_status": status_dist,
    }
