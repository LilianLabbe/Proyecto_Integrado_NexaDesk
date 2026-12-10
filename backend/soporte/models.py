import hashlib, uuid
from django.db import models
from django.utils import timezone

class Empresa(models.Model):
    rut_empresa = models.CharField(max_length=15, unique=True)
    razon_social = models.CharField(max_length=120)
    plan_sla = models.CharField(max_length=30, default='PYME_ESTANDAR')
    activa = models.BooleanField(default=True)
    def __str__(self): return f'{self.razon_social} ({self.rut_empresa})'

class EquipoActivo(models.Model):
    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name='equipos')
    codigo_qr = models.CharField(max_length=50, unique=True)
    hostname = models.CharField(max_length=80)
    cpu_ultimo = models.FloatField(default=18.5)
    ram_ultimo = models.FloatField(default=42.0)
    disco_ultimo = models.FloatField(default=54.0)
    estado_salud = models.CharField(max_length=20, default='NORMAL')
    def __str__(self): return f'{self.codigo_qr} - {self.hostname}'

class Ticket(models.Model):
    TIPO_OPERACION = [('CONSULTA', 'Consulta Tecnica'), ('MODIFICACION', 'Modificacion Permisos'), ('SOPORTE', 'Incidencia Hardware/Software'), ('PREVENTIVO', 'Alerta Preventiva Agente')]
    ESTADOS = [('ABIERTO_IA', 'En Atencion IA N1'), ('RESUELTO_IA', 'Resuelto por IA'), ('ESCALADO_N2', 'Escalado a Tecnico N2'), ('CERRADO', 'Cerrado con SLA')]
    codigo_unico = models.CharField(max_length=25, unique=True, editable=False)
    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name='tickets')
    equipo = models.ForeignKey(EquipoActivo, on_delete=models.SET_NULL, null=True, blank=True)
    solicitante_correo = models.EmailField()
    tipo_operacion = models.CharField(max_length=20, choices=TIPO_OPERACION, default='CONSULTA')
    origen = models.CharField(max_length=20, default='WEB')
    descripcion = models.TextField()
    nota_cierre_n2 = models.TextField(blank=True, default='')
    estado = models.CharField(max_length=20, choices=ESTADOS, default='ABIERTO_IA')
    resuelto_por_ia = models.BooleanField(default=False)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    def save(self, *args, **kwargs):
        if not self.codigo_unico:
            self.codigo_unico = f'#TK-2026-{uuid.uuid4().hex[:6].upper()}'
        super().save(*args, **kwargs)

class ActuacionIASoporte(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name='actuaciones')
    tipo_actor = models.CharField(max_length=15)
    detalle_accion = models.TextField()
    traza_ia_json = models.JSONField(default=dict, blank=True)
    fecha_registro = models.DateTimeField(auto_now_add=True)

class AuditoriaInmutable(models.Model):
    empresa = models.ForeignKey(Empresa, on_delete=models.PROTECT)
    codigo_ticket = models.CharField(max_length=25)
    accion_evento = models.CharField(max_length=120)
    hash_integridad = models.CharField(max_length=64, editable=False)
    timestamp_utc = models.DateTimeField(default=timezone.now, editable=False)
    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError('RNF04: AuditoriaInmutable no permite UPDATE.')
        cadena = f'{self.empresa_id}|{self.codigo_ticket}|{self.accion_evento}|{self.timestamp_utc.isoformat()}'
        self.hash_integridad = hashlib.sha256(cadena.encode('utf-8')).hexdigest()
        super().save(*args, **kwargs)
    def delete(self, *args, **kwargs):
        raise PermissionError('RNF04: AuditoriaInmutable no permite DELETE.')
