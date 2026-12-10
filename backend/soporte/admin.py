from django.contrib import admin
from .models import ActuacionIASoporte, AuditoriaInmutable, Empresa, EquipoActivo, Ticket

@admin.register(Empresa)
class EmpresaAdmin(admin.ModelAdmin):
    list_display = ('id', 'rut_empresa', 'razon_social', 'plan_sla', 'activa')

@admin.register(EquipoActivo)
class EquipoAdmin(admin.ModelAdmin):
    list_display = ('codigo_qr', 'hostname', 'empresa', 'estado_salud')

@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ('codigo_unico', 'empresa', 'tipo_operacion', 'origen', 'estado', 'resuelto_por_ia', 'fecha_creacion')
    list_filter = ('empresa', 'estado', 'tipo_operacion')

@admin.register(ActuacionIASoporte)
class ActuacionAdmin(admin.ModelAdmin):
    list_display = ('ticket', 'tipo_actor', 'fecha_registro')

@admin.register(AuditoriaInmutable)
class AuditoriaAdmin(admin.ModelAdmin):
    list_display = ('timestamp_utc', 'empresa', 'codigo_ticket', 'accion_evento', 'hash_integridad')
    readonly_fields = ('empresa', 'codigo_ticket', 'accion_evento', 'hash_integridad', 'timestamp_utc')
