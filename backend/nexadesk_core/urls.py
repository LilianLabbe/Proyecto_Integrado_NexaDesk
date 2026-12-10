from django.contrib import admin
from django.urls import path
from soporte import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/tickets/", views.gestionar_tickets),
    path("api/v1/tickets/<int:ticket_id>/ia-asistencia/", views.asistencia_ia_n1),
    path("api/v1/tickets/<int:ticket_id>/escalar-n2/", views.escalar_especialista_n2),
    path("api/v1/telemetria/ingesta/", views.ingesta_telemetria),
]
