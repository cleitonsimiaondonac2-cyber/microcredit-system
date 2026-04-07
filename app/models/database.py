from datetime import date as date_, datetime

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

DATABASE_URL = "sqlite:///./microcredit.db"

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class LoanEstado:
    PENDENTE = "pendente"
    APROVADO = "aprovado"
    ATIVO = "ativo"
    ATRASADO = "atrasado"
    PAGO = "pago"
    REJEITADO = "rejeitado"

    values = (PENDENTE, APROVADO, ATIVO, ATRASADO, PAGO, REJEITADO)


class PaymentEstado:
    PENDENTE = "pendente"
    PAGO = "pago"
    ATRASADO = "atrasado"
    PERDOADO = "perdoado"

    values = (PENDENTE, PAGO, ATRASADO, PERDOADO)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class Client(Base):
    __tablename__ = "clients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    nome = Column(String(200), nullable=False)
    telefone = Column(String(30), nullable=True)
    email = Column(String(200), nullable=True)
    endereco = Column(String(500), nullable=True)
    rendimento_mensal = Column(Numeric(10, 2), nullable=True)
    data_nascimento = Column(Date, nullable=True)
    estado_civil = Column(String(30), nullable=True)
    data_cadastro = Column(DateTime, default=datetime.utcnow)

    score_interno = Column(Integer, default=50, nullable=False)
    historico_atrasos = Column(Integer, default=0, nullable=False)

    # Relationships
    emprestimos = relationship("Loan", back_populates="cliente")

    def __repr__(self):
        return f"<Client(id={self.id}, nome='{self.nome}')>"


class Loan(Base):
    __tablename__ = "loans"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cliente_id = Column(Integer, ForeignKey("clients.id"), nullable=False)
    valor = Column(Numeric(10, 2), nullable=False)
    taxa_juros_mensal = Column(Numeric(10, 4), nullable=False)
    prazo_meses = Column(Integer, nullable=False)

    estado = Column(Enum(*LoanEstado.values, name="loan_estado"), default=LoanEstado.PENDENTE, nullable=False)

    data_solicitacao = Column(DateTime, default=datetime.utcnow, nullable=False)
    data_aprovacao = Column(DateTime, nullable=True)
    data_primeiro_desembolso = Column(DateTime, nullable=True)

    risco_aprovado = Column(Integer, nullable=True)

    # Relationships
    cliente = relationship("Client", back_populates="emprestimos")
    pagamentos = relationship("Payment", back_populates="emprestimo")

    def __repr__(self):
        return f"<Loan(id={self.id}, cliente_id={self.cliente_id}, estado='{self.estado}')>"


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    emprestimo_id = Column(Integer, ForeignKey("loans.id"), nullable=False)
    parcela_numero = Column(Integer, nullable=False)
    valor_devido = Column(Numeric(10, 2), nullable=False)
    valor_pago = Column(Numeric(10, 2), default=0, nullable=False)

    data_vencimento = Column(Date, nullable=False)
    data_pagamento = Column(Date, nullable=True)

    estado = Column(Enum(*PaymentEstado.values, name="payment_estado"), default=PaymentEstado.PENDENTE, nullable=False)

    juros_atraso = Column(Numeric(10, 2), default=0, nullable=False)

    # Relationships
    emprestimo = relationship("Loan", back_populates="pagamentos")

    def __repr__(self):
        return f"<Payment(id={self.id}, emprestimo_id={self.emprestimo_id}, parcela={self.parcela_numero})>"


class RiskRule(Base):
    __tablename__ = "risk_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    nome = Column(String(200), nullable=False, unique=True)
    descricao = Column(String(500), nullable=True)
    peso = Column(Integer, default=1, nullable=False)
    ativa = Column(Boolean, default=True, nullable=False)

    def __repr__(self):
        return f"<RiskRule(id={self.id}, nome='{self.nome}', ativa={self.ativa})>"


# ---------------------------------------------------------------------------
# Table creation helper
# ---------------------------------------------------------------------------

def init_db():
    """Create all tables if they do not exist."""
    Base.metadata.create_all(bind=engine)
