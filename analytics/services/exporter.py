import io
import pandas as pd
from openpyxl.styles import Font, PatternFill
from analytics.services.quant_engine import QuantAnalyticsEngine


class ReportExporter:
    """Exports cleaned stock indicators, KPIs, and correlation matrices to XLSX/CSV."""

    @staticmethod
    def build_excel_report(symbols: list[str]) -> io.BytesIO:
        clean_symbols = [s.strip().upper() for s in symbols if s.strip()]
        if not clean_symbols:
            raise ValueError("Provide at least one ticker symbol.")

        # Sheet 1: KPI Summary across all requested tickers
        kpi_rows = [QuantAnalyticsEngine.get_kpi_summary(sym) for sym in clean_symbols]
        kpi_df = pd.DataFrame(kpi_rows)

        # Sheet 2: Primary ticker detailed historical indicators
        primary_df = QuantAnalyticsEngine.compute_indicators(clean_symbols[0]).copy()
        primary_df["date"] = primary_df["date"].dt.strftime("%Y-%m-%d")
        primary_df = primary_df.round(4)

        # Sheet 3: Correlation Matrix (if >= 2 tickers)
        corr_df = None
        if len(clean_symbols) >= 2:
            corr_df = pd.DataFrame(QuantAnalyticsEngine.compute_correlation_matrix(clean_symbols))

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            kpi_df.to_excel(writer, sheet_name="KPI_Summary", index=False)
            primary_df.to_excel(writer, sheet_name=f"{clean_symbols[0]}_Data", index=False)
            if corr_df is not None:
                corr_df.to_excel(writer, sheet_name="Correlation_Matrix")

            # Format headers cleanly across all sheets
            header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
            header_font = Font(color="FFFFFF", bold=True)

            for sheet_name in writer.sheets:
                ws = writer.sheets[sheet_name]
                for cell in ws[1]:
                    cell.fill = header_fill
                    cell.font = header_font
                for col in ws.columns:
                    max_len = max(len(str(cell.value or "")) for cell in col) + 3
                    ws.column_dimensions[col[0].column_letter].width = min(max_len, 28)

        output.seek(0)
        return output

    @staticmethod
    def build_csv_report(symbol: str) -> str:
        df = QuantAnalyticsEngine.compute_indicators(symbol).copy()
        df["date"] = df["date"].dt.strftime("%Y-%m-%d")
        return df.round(4).to_csv(index=False)