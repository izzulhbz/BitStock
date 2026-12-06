"""F8 Orders dashboard and reports."""
from django.http import HttpResponse

from common.errors import Forbidden

from ..services import RETURN_REPORTS, OrderReportService
from .base import OPERATIONS_MANAGER, SERVICE, api, ok, query_date, roles_of


class OrdersDashboardView:
    def __init__(self, reports: OrderReportService) -> None:
        self.reports = reports

    @api(OPERATIONS_MANAGER)
    def dashboard(self, request):
        return ok(self.reports.dashboard())

    @api(*SERVICE)
    def report(self, request, name: str):
        self._check(request.user, name)
        return ok(self.reports.report(name, query_date(request, "start"), query_date(request, "end")))

    @api(*SERVICE)
    def export_csv(self, request, name: str):
        self._check(request.user, name)
        text = self.reports.export_csv(name, query_date(request, "start"), query_date(request, "end"))
        response = HttpResponse(text, content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="{name}.csv"'
        return response

    @staticmethod
    def _check(user, name: str) -> None:
        """FR-OD-05: Customer Service Staff see the returns reports only."""
        if OPERATIONS_MANAGER not in roles_of(user) and name not in RETURN_REPORTS:
            raise Forbidden(f"The {name} report needs the role: {OPERATIONS_MANAGER}.")
