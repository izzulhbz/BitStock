from django.http import HttpResponse

from ..services import ReportService
from . import serializers as s
from .base import MANAGER, api, ok, query_int


class DashboardView:
    def __init__(self, reports: ReportService) -> None:
        self.reports = reports

    @api(MANAGER)
    def dashboard(self, request):
        """GET /api/dashboard/ (FR-DR-01)."""
        return ok(s.dto(self.reports.dashboard()))

    @api(MANAGER)
    def report(self, request, name: str):
        """GET /api/reports/<name>/?days= — stock_levels, low_stock, slow_moving, ageing, lead_times."""
        return ok(s.dto(self.reports.run(name, query_int(request, "days"))))

    @api(MANAGER)
    def export_csv(self, request, name: str):
        """GET /api/reports/<name>/csv/ (FR-DR-05)."""
        content = self.reports.export_csv(name, query_int(request, "days"))
        response = HttpResponse(content, content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="{name}.csv"'
        return response
