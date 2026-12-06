from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def not_found(request, exception=None):
    return JsonResponse({"error": f"No endpoint at {request.path}."}, status=404)


def server_error(request):
    return JsonResponse({"error": "Internal server error."}, status=500)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("inventory.urls")),
    path("api/", include("orders.urls")),
]

handler404 = not_found
handler500 = server_error
