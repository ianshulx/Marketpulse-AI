from django.urls import path
from analytics.views import AIBriefAPIView, AnalyzeStocksAPIView, ExportReportAPIView

urlpatterns = [
    path("analyze/", AnalyzeStocksAPIView.as_view(), name="api-analyze"),
    path("ai-brief/", AIBriefAPIView.as_view(), name="api-ai-brief"),
    path("export/", ExportReportAPIView.as_view(), name="api-export"),
]