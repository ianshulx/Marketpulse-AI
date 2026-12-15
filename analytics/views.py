from django.core.cache import cache
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from analytics.services.ai_analyst import FinancialAIAnalyst
from analytics.services.charts import ChartGenerator
from analytics.services.exporter import ReportExporter
from analytics.services.quant_engine import QuantAnalyticsEngine
from stocks.services.etl import StockETLPipeline


def _parse_symbols(raw: str | list) -> list[str]:
    if isinstance(raw, list):
        return [s.strip().upper() for s in raw if str(s).strip()]
    return [s.strip().upper() for s in str(raw).split(",") if s.strip()]


class AnalyzeStocksAPIView(APIView):
    """Syncs tickers (if requested) and returns KPIs, charts, SQL stats, and correlation."""

    def post(self, request):
        symbols = _parse_symbols(request.data.get("symbols", ["RELIANCE.NS", "TCS.NS"]))
        period = request.data.get("period", "1y")
        sync_fresh = bool(request.data.get("sync", True))

        if not symbols:
            return Response({"error": "Provide at least one stock symbol."}, status=status.HTTP_400_BAD_REQUEST)

        cache_key = f"analyze:{'-'.join(sorted(symbols))}:{period}"
        if not sync_fresh:
            cached_data = cache.get(cache_key)
            if cached_data:
                return Response({**cached_data, "cached": True})

        try:
            if sync_fresh:
                for sym in symbols:
                    StockETLPipeline.sync_ticker(sym, period=period)

            kpis = [QuantAnalyticsEngine.get_kpi_summary(sym) for sym in symbols]
            primary_chart = ChartGenerator.price_and_drawdown_chart(symbols[0])
            volatile_days = QuantAnalyticsEngine.sql_top_volatile_days(symbols[0], limit=5)

            corr_matrix = None
            heatmap_chart = None
            if len(symbols) >= 2:
                corr_matrix = QuantAnalyticsEngine.compute_correlation_matrix(symbols)
                heatmap_chart = ChartGenerator.correlation_heatmap(symbols)

            payload = {
                "symbols": symbols,
                "kpis": kpis,
                "sql_top_volatile_days": volatile_days,
                "correlation_matrix": corr_matrix,
                "charts": {
                    "price_drawdown_base64": primary_chart,
                    "correlation_heatmap_base64": heatmap_chart,
                },
            }
            cache.set(cache_key, payload, timeout=900)
            return Response({**payload, "cached": False})
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class AIBriefAPIView(APIView):
    """Generates structured Gemini executive brief or answers natural-language data questions."""

    def post(self, request):
        symbols = _parse_symbols(request.data.get("symbols", ["RELIANCE.NS"]))
        question = request.data.get("question", "").strip()

        try:
            if question:
                result = FinancialAIAnalyst.ask_data_question(symbols, question)
            else:
                result = FinancialAIAnalyst.generate_executive_brief(symbols)
            return Response(result)
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class ExportReportAPIView(APIView):
    """Downloads formatted multi-sheet .xlsx or .csv analytics report."""

    def get(self, request):
        symbols = _parse_symbols(request.query_params.get("symbols", "RELIANCE.NS"))
        fmt = request.query_params.get("file_type", "xlsx").lower()  # <-- 'format' ki jagah 'file_type'

        try:
            if fmt == "csv":
                csv_data = ReportExporter.build_csv_report(symbols[0])
                resp = HttpResponse(csv_data, content_type="text/csv")
                resp["Content-Disposition"] = f'attachment; filename="{symbols[0]}_analytics.csv"'
                return resp

            excel_io = ReportExporter.build_excel_report(symbols)
            resp = HttpResponse(
                excel_io.read(),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            resp["Content-Disposition"] = 'attachment; filename="MarketPulse_Report.xlsx"'
            return resp
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)



    