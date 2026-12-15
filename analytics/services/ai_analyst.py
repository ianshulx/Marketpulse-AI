import json
import os
from pathlib import Path
from django.conf import settings
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from analytics.services.quant_engine import QuantAnalyticsEngine


class ExecutiveBriefSchema(BaseModel):
    headline: str = Field(description="One-line executive takeaway for stakeholders")
    trend_assessment: str = Field(description="Clear explanation of price movement, SMA trend, and RSI")
    risk_profile: str = Field(description="Interpretation of annualized volatility, max drawdown, and Sharpe ratio")
    actionable_insight: str = Field(description="Key takeaway for portfolio diversification or risk monitoring")


class FinancialAIAnalyst:
    """Grounded GenAI financial analyst powered by Gemini + QuantAnalyticsEngine."""

    MODELS = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]

    @classmethod
    def _get_client(cls) -> genai.Client:
        # 1. Check Django settings
        api_key = getattr(settings, "GEMINI_API_KEY", "").strip()

        # 2. Fallback: Check OS environment variable
        if not api_key:
            api_key = os.environ.get("GEMINI_API_KEY", "").strip()

        # 3. Fallback: Directly read .env file from project root
        if not api_key:
            env_file = Path(settings.BASE_DIR) / ".env"
            if env_file.exists():
                for line in env_file.read_text(encoding="utf-8-sig").splitlines():
                    clean_line = line.strip()
                    if clean_line.startswith("GEMINI_API_KEY="):
                        api_key = clean_line.split("=", 1)[1].strip().strip('"').strip("'")
                        break

        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is missing in .env")

        return genai.Client(api_key=api_key)

    @classmethod
    def _build_ground_truth_context(cls, symbols: list[str]) -> dict:
        clean_symbols = [s.strip().upper() for s in symbols if s.strip()]
        kpis = [QuantAnalyticsEngine.get_kpi_summary(sym) for sym in clean_symbols]
        volatile_days = {
            sym: QuantAnalyticsEngine.sql_top_volatile_days(sym, limit=3)
            for sym in clean_symbols
        }
        correlation = (
            QuantAnalyticsEngine.compute_correlation_matrix(clean_symbols)
            if len(clean_symbols) >= 2
            else {}
        )
        return {
            "kpi_summaries": kpis,
            "top_volatile_days": volatile_days,
            "correlation_matrix": correlation,
        }

    @classmethod
    def generate_executive_brief(cls, symbols: list[str]) -> dict:
        client = cls._get_client()
        context = cls._build_ground_truth_context(symbols)

        prompt = (
            "You are a senior quantitative data analyst presenting to business stakeholders. "
            "Analyze ONLY the verified financial metrics provided below. Do not invent numbers.\n\n"
            f"VERIFIED DATA:\n{json.dumps(context, default=str, indent=2)}"
        )

        last_err = None
        for model_name in cls.MODELS:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=ExecutiveBriefSchema,
                        temperature=0.2,
                    ),
                )
                return {
                    "model_used": model_name,
                    "brief": json.loads(response.text),
                    "context_used": context,
                }
            except Exception as exc:
                last_err = exc
                continue
        raise RuntimeError(f"Gemini brief generation failed: {last_err}")

    @classmethod
    def ask_data_question(cls, symbols: list[str], question: str) -> dict:
        client = cls._get_client()
        context = cls._build_ground_truth_context(symbols)

        prompt = (
            "You are a Financial Data Analyst assistant. Answer the user's question concisely using ONLY "
            "the verified metrics below. Cite exact percentages, Sharpe ratios, or dates from the data.\n\n"
            f"VERIFIED DATA:\n{json.dumps(context, default=str, indent=2)}\n\n"
            f"USER QUESTION: {question}"
        )

        last_err = None
        for model_name in cls.MODELS:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(temperature=0.2),
                )
                return {
                    "model_used": model_name,
                    "question": question,
                    "answer": response.text.strip(),
                }
            except Exception as exc:
                last_err = exc
                continue
        raise RuntimeError(f"Gemini Q&A failed: {last_err}")