import re
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from .models import ActuacionIASoporte, AuditoriaInmutable, Empresa, EquipoActivo, Ticket


def sanitizar_prompt_ia(texto: str) -> str:
    """RNF02 / Ley N. 21.719: Enmascara contraseñas, tokens y RUT antes de salir a IA."""
    patrones = [
        r"(?i)(password|clave|contraseña|token|api_key)\s*[:=]\s*\S+",
        r"\b\d{1,2}\.\d{3}\.\d{3}-[\dkK]\b",
    ]
    limpio = texto
    for patron in patrones:
        limpio = re.sub(patron, "[REDACTADO]", limpio)
    return limpio


@api_view(["GET", "POST"])
def gestionar_tickets(request):
    """RF02 & RNF01: Lista tickets aislados por tenant o crea un Ticket Unico inmutable."""
    empresa_id = request.headers.get("X-Tenant-ID", 1)
    empresa = get_object_or_404(Empresa, id=empresa_id)

    if request.method == "GET":
        tickets = Ticket.objects.filter(empresa=empresa).order_by("-fecha_creacion")
        data = [
            {
                "id": t.id,
                "codigo_unico": t.codigo_unico,
                "tipo_operacion": t.tipo_operacion,
                "origen": t.origen,
                "estado": t.estado,
                "equipo_qr": t.equipo.codigo_qr if t.equipo else "N/A",
                "descripcion": t.descripcion,
            }
            for t in tickets
        ]
        return Response(data)

    codigo_qr = request.data.get("codigo_qr")
    equipo = EquipoActivo.objects.filter(empresa=empresa, codigo_qr=codigo_qr).first() if codigo_qr else None

    ticket = Ticket.objects.create(
        empresa=empresa,
        equipo=equipo,
        solicitante_correo=request.data.get("correo", "usuario@nexati.cl"),
        tipo_operacion=request.data.get("tipo_operacion", "CONSULTA"),
        origen="QR" if equipo else "WEB",
        descripcion=request.data.get("descripcion", ""),
    )

    AuditoriaInmutable.objects.create(
        empresa=empresa,
        codigo_ticket=ticket.codigo_unico,
        accion_evento=f"CREACION_TICKET_{ticket.origen}",
    )

    return Response(
        {
            "codigo_unico": ticket.codigo_unico,
            "id": ticket.id,
            "estado": ticket.estado,
            "equipo": equipo.hostname if equipo else None,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
def asistencia_ia_n1(request, ticket_id):
    """RF05: Diagnostico guiado IA N1 sobre un ticket unico ya creado."""
    empresa_id = request.headers.get("X-Tenant-ID", 1)
    ticket = get_object_or_404(Ticket, id=ticket_id, empresa_id=empresa_id)

    consulta_cruda = request.data.get("mensaje", ticket.descripcion)
    consulta_sanitizada = sanitizar_prompt_ia(consulta_cruda)

    guia_ia = (
        f"[Asistente IA N1 - Ticket {ticket.codigo_unico}] "
        f"Diagnostico sanitizado recibido: '{consulta_sanitizada}'. "
        "Pasos sugeridos: 1) Verificar conectividad de red y credenciales activas. "
        "2) Reiniciar el servicio local. Se resolvio el requerimiento?"
    )

    ActuacionIASoporte.objects.create(
        ticket=ticket,
        tipo_actor="IA",
        detalle_accion=guia_ia,
        traza_ia_json={"prompt_sanitizado": consulta_sanitizada, "contexto_protegido": True},
    )

    return Response({"codigo_unico": ticket.codigo_unico, "respuesta_ia": guia_ia})


@api_view(["POST"])
def escalar_especialista_n2(request, ticket_id):
    """RF07: Escala el MISMO numero de ticket a Tecnico N2 transfiriendo historial sanitizado."""
    empresa_id = request.headers.get("X-Tenant-ID", 1)
    ticket = get_object_or_404(Ticket, id=ticket_id, empresa_id=empresa_id)

    ticket.estado = "ESCALADO_N2"
    ticket.save()

    ActuacionIASoporte.objects.create(
        ticket=ticket,
        tipo_actor="TECNICO_N2",
        detalle_accion="Caso escalado a especialista humano N2 conservando ID unico e historial IA.",
    )
    AuditoriaInmutable.objects.create(
        empresa=ticket.empresa,
        codigo_ticket=ticket.codigo_unico,
        accion_evento="ESCALAMIENTO_N2_MISMO_TICKET",
    )

    return Response(
        {
            "codigo_unico": ticket.codigo_unico,
            "estado": ticket.estado,
            "mensaje": f"Ticket {ticket.codigo_unico} derivado a especialista N2 sin perdida de contexto.",
        }
    )


@api_view(["POST"])
def ingesta_telemetria(request):
    """RF09 & RF10: Recibe metricas psutil y crea ticket preventivo si supera umbral critico."""
    codigo_qr = request.data.get("codigo_qr")
    cpu = float(request.data.get("cpu_pct", 0))
    ram = float(request.data.get("ram_pct", 0))
    disco = float(request.data.get("disco_pct", 0))

    equipo = get_object_or_404(EquipoActivo, codigo_qr=codigo_qr)
    alerta_generada = cpu > 90.0 or disco > 85.0
    ticket_creado = None

    if alerta_generada:
        equipo.estado_salud = "CRITICO"
        equipo.save()
        ticket = Ticket.objects.create(
            empresa=equipo.empresa,
            equipo=equipo,
            solicitante_correo="agente-psutil@nexati.cl",
            tipo_operacion="PREVENTIVO",
            origen="AGENTE",
            descripcion=f"Alerta preventiva automatica: CPU={cpu}%, RAM={ram}%, Disco={disco}%",
        )
        ticket_creado = ticket.codigo_unico
        AuditoriaInmutable.objects.create(
            empresa=equipo.empresa,
            codigo_ticket=ticket.codigo_unico,
            accion_evento="ALERTA_PREVENTIVA_UMBRAL_CRITICO",
        )

    return Response(
        {
            "equipo": equipo.codigo_qr,
            "alerta_critica": alerta_generada,
            "ticket_preventivo": ticket_creado,
        }
    )
