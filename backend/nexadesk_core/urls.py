from django.contrib import admin
from django.http import FileResponse
from django.urls import path
from pathlib import Path
from soporte import views

FRONTEND_INDEX = Path(__file__).resolve().parent.parent.parent / "frontend" / "index.html"

def home_pwa(request):
    return FileResponse(open(FRONTEND_INDEX, "rb"), content_type="text/html")

urlpatterns = [
    path("", home_pwa),
    path("admin/", admin.site.urls),
    path("api/v1/tickets/", views.gestionar_tickets),
    path("api/v1/tickets/<int:ticket_id>/ia-asistencia/", views.asistencia_ia_n1),
    path("api/v1/tickets/<int:ticket_id>/escalar-n2/", views.escalar_especialista_n2),
    path("api/v1/telemetria/ingesta/", views.ingesta_telemetria),
]
