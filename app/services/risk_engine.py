"""
Risk Engine - Core credit evaluation and scoring service.

Decides whether to approve, reject, or flag a loan application for manual review
based on a weighted scoring model.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any


@dataclass
class LoanEvaluation:
    """Result of a credit risk evaluation."""

    score: int
    decision: str  # "approved" | "rejected" | "review"
    reasons: list[str]


class RiskEngine:
    """
    Evaluates microcredit applications using a weighted scoring model.

    The model scores across five dimensions (total 100 points):
      - Delay history      (30 pts)
      - Income vs payment  (25 pts)
      - Previous score     (20 pts)
      - Client tenure      (15 pts)
      - Loan size vs income(10 pts)
    """

    def evaluate_client(
        self,
        client_data: dict[str, Any],
        loan_amount: float,
        loan_term: int,
    ) -> dict[str, Any]:
        """
        Evaluate a client's credit application and return a decision.

        Args:
            client_data: Dictionary with client information. Expected keys:
                - historico_atrasos: int  (number of past delays)
                - rendimento_mensal: float  (monthly income)
                - score_anterior: int | None  (previous internal score, if any)
                - tempo_cliente_meses: int  (months as a client)
            loan_amount: Requested loan amount.
            loan_term: Number of monthly installments.

        Returns:
            dict with ``score`` (0-100), ``decision`` ("approved"|"rejected"|"review"),
            and ``reasons`` (list of explanatory strings).
        """
        reasons: list[str] = []

        rendimento_mensal = client_data.get("rendimento_mensal", 0)
        if rendimento_mensal <= 0:
            return {
                "score": 0,
                "decision": "rejected",
                "reasons": ["Rendimento mensal invalido ou nao informado"],
            }

        monthly_payment = loan_amount / loan_term if loan_term > 0 else loan_amount
        parcela_pct = (monthly_payment / rendimento_mensal) * 100

        # 1. Historico de atrasos (30 pts)
        historico_atrasos = client_data.get("historico_atrasos", 0)
        if historico_atrasos == 0:
            score_atrasos = 30
            reasons.append("Nenhum registro de atraso no historico")
        elif historico_atrasos <= 2:
            score_atrasos = 15
            reasons.append(f"Historico de {historico_atrasos} atraso(s) observado - reducao de pontos")
        else:
            score_atrasos = 0
            reasons.append(f"Historico grave: {historico_atrasos} atrasos registrados")

        # 2. Rendimento vs parcela (25 pts)
        if parcela_pct <= 20:
            score_renda = 25
            reasons.append(f"Parcela compromete {parcela_pct:.1f}% do rendimento (ate 20%) - excelente")
        elif parcela_pct <= 30:
            score_renda = 15
            reasons.append(f"Parcela compromete {parcela_pct:.1f}% do rendimento (20-30%) - aceitavel")
        else:
            score_renda = 0
            reasons.append(f"Parcela compromete {parcela_pct:.1f}% do rendimento (acima de 30%) - risco alto")

        # 3. Score interno anterior (20 pts)
        score_anterior = client_data.get("score_anterior")
        if score_anterior is not None:
            if score_anterior >= 70:
                score_previo = 20
                reasons.append(f"Score anterior {score_anterior} - bom perfil")
            elif score_anterior >= 50:
                score_previo = 10
                reasons.append(f"Score anterior {score_anterior} - perfil moderado")
            else:
                score_previo = 0
                reasons.append(f"Score anterior {score_anterior} - perfil de risco")
        else:
            score_previo = 10  # neutral - no history
            reasons.append("Sem score anterior - avaliacao neutra")

        # 4. Tempo como cliente (15 pts)
        tempo_meses = client_data.get("tempo_cliente_meses", 0)
        if tempo_meses > 12:
            score_tempo = 15
            reasons.append(f"Cliente ha {tempo_meses} meses - perfil consolidado")
        elif tempo_meses >= 6:
            score_tempo = 10
            reasons.append(f"Cliente ha {tempo_meses} meses - relacionamento medio")
        else:
            score_tempo = 5
            reasons.append(f"Cliente novo ({tempo_meses} meses) - relatorio limitado")

        # 5. Valor do emprestimo vs rendimento (10 pts)
        valor_total = loan_amount
        multiplicador = valor_total / rendimento_mensal if rendimento_mensal > 0 else float("inf")
        if multiplicador <= 3:
            score_valor = 10
            reasons.append(f"Valor do emprestimo equivale a {multiplicador:.1f}x o rendimento - adequado")
        elif multiplicador <= 5:
            score_valor = 5
            reasons.append(f"Valor do emprestimo equivale a {multiplicador:.1f}x o rendimento - atencao")
        else:
            score_valor = 0
            reasons.append(
                f"Valor do emprestimo equivale a {multiplicador:.1f}x o rendimento - acima do recomendado"
            )

        total_score = score_atrasos + score_renda + score_previo + score_tempo + score_valor

        # Decision
        if total_score >= 65:
            decision = "approved"
        elif total_score >= 40:
            decision = "review"
        else:
            decision = "rejected"

        return {
            "score": total_score,
            "decision": decision,
            "reasons": reasons,
        }

    def calculate_ideal_score(
        self,
        client_data: dict[str, Any],
        loan_amount: float,
        loan_term: int,
    ) -> dict[str, Any]:
        """
        Compute the client's score and the maximum ideal loan amount.

        The ideal max loan is based on the rule that total loan should not
        exceed 3x monthly income, and each installment should not exceed
        30% of monthly income.

        Args:
            client_data: Same structure expected by ``evaluate_client``.
            loan_amount: Proposed loan amount.
            loan_term: Number of installments.

        Returns:
            dict with the evaluation result plus ``ideal_max_amount``.
        """
        evaluation = self.evaluate_client(client_data, loan_amount, loan_term)

        rendimento = client_data.get("rendimento_mensal", 0)

        # Max based on installment <= 30% of income
        max_by_installment = rendimento * 0.30 * loan_term if rendimento > 0 else 0

        # Max based on total <= 3x income
        max_by_total = rendimento * 3 if rendimento > 0 else 0

        # The conservative cap is the lower of the two
        ideal_max_amount = min(max_by_installment, max_by_total) if max_by_total > 0 else max_by_installment

        evaluation["ideal_max_amount"] = round(ideal_max_amount, 2)
        return evaluation

    def calculate_late_penalty(
        self,
        days_late: int,
        amount_due: float,
        daily_rate: float = 0.001,
    ) -> float:
        """
        Calculate a late payment penalty.

        Args:
            days_late: Number of days the payment is overdue.
            amount_due: The principal amount that is overdue.
            daily_rate: Daily penalty rate (default 0.001 = 0.1% per day).

        Returns:
            Penalty amount in currency units.
        """
        if days_late <= 0 or amount_due <= 0:
            return 0.0
        return round(amount_due * daily_rate * days_late, 2)

    def calculate_installments(
        self,
        loan_amount: float,
        monthly_rate: float,
        months: int,
        start_date: date | None = None,
    ) -> list[dict[str, Any]]:
        """
        Generate an amortization schedule using the French (PMT) method.

        Args:
            loan_amount: Total principal to be financed.
            monthly_rate: Monthly interest rate (e.g. 0.02 for 2%).
            months: Number of monthly installments.
            start_date: Due date of the first installment (default: today + 30 days).

        Returns:
            List of dicts, each with:
              - parcela: int (1-based installment number)
              - valor: float (payment amount)
              - data_vencimento: date
        """
        if monthly_rate == 0:
            constant_payment = loan_amount / months
        else:
            rate_factor = (1 + monthly_rate) ** months
            constant_payment = loan_amount * monthly_rate * rate_factor / (rate_factor - 1)

        constant_payment = round(constant_payment, 2)

        if start_date is None:
            start_date = date.today() + timedelta(days=30)

        installments: list[dict[str, Any]] = []
        for i in range(1, months + 1):
            due_date = start_date + timedelta(days=30 * i)
            # Adjust last installment to absorb rounding differences
            if i == months:
                total_prev = constant_payment * (months - 1)
                value = round(loan_amount + (loan_amount * monthly_rate * months) - total_prev, 2)
                # Keep it close to constant; if PMT rounding makes this odd, use constant_payment
                if abs(value - constant_payment) > 0.05:
                    value = constant_payment
            else:
                value = constant_payment

            installments.append(
                {
                    "parcela": i,
                    "valor": value,
                    "data_vencimento": due_date,
                }
            )

        return installments
