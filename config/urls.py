from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import include, path


def not_found(request, exception=None):
    return JsonResponse({"error": f"No endpoint at {request.path}."}, status=404)


def server_error(request):
    return JsonResponse({"error": "Internal server error."}, status=500)


def health(request):
    """Up check for the deploy job: answers 200 only when the app can reach its database."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/", include("inventory.urls")),
    path("api/", include("orders.urls")),
    path("api/", include("assistant.urls")),
]

handler404 = not_found
handler500 = server_error
