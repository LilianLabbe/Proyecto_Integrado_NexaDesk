import re
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view
from rest_framework.response import Response
from .models import ActuacionIASoporte, AuditoriaInmutable, Empresa, EquipoActivo, Ticket


def sanitizar_prompt_ia(texto: str) -> str:
    patrones = [
        r"(?i)(password|clave|contraseña|token|api_key)\s*[:=]\s*\S+",
        r"\b\d{1,2}\.\d{3}\.\d{3}-[\dkK]\b",
    ]
    limpio = texto
    for patron in patrones:
        limpio = re.sub(patron, "[REDACTADO]", limpio)
    return limpio


def obtener_sesion_rbac(request):
    """Determina la jerarquia exacta del usuario: ADMIN_TI, SOPORTE_N2 o TRABAJADOR."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Token "):
        return None, None
    key = auth_header.split(" ", 1)[1].strip()
    token_obj = Token.objects.filter(key=key).select_related("user").first()
    if not token_obj:
        return None, None
    u = token_obj.user
    if u.is_superuser:
        rol = "ADMIN_TI"
    elif u.is_staff:
        rol = "SOPORTE_N2"
    else:
        rol = "TRABAJADOR"
    return u, rol


@api_view(["POST"])
def registrar_trabajador(request):
    """Autoregistro publico seguro: fuerza is_staff=False e is_superuser=False (OWASP ASVS)."""
    username = request.data.get("username", "").strip().lower()
    email = request.data.get("email", "").strip().lower()
    password = request.data.get("password", "")
    empresa_id = int(request.data.get("empresa_id", 1))

    if not username or not email or len(password) < 8:
        return Response(
            {"error": "Complete usuario, correo corporativo y una contrasena de al menos 8 caracteres."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if User.objects.filter(username=username).exists():
        return Response({"error": "Ese nombre de usuario ya esta registrado."}, status=status.HTTP_400_BAD_REQUEST)

    # Seguridad estricta: el autoregistro JAMAS puede asignar permisos de soporte ni admin
    nuevo_usuario = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=f"TENANT_{empresa_id}",
        is_staff=False,
        is_superuser=False,
    )
    empresa = Empresa.objects.filter(id=empresa_id).first() or Empresa.objects.first()
    AuditoriaInmutable.objects.create(
        empresa=empresa,
        codigo_ticket="IAM-REGISTRO",
        accion_evento=f"AUTOREGISTRO_TRABAJADOR_{nuevo_usuario.username}",
    )
    return Response(
        {"mensaje": f"Cuenta de Trabajador '{nuevo_usuario.username}' creada con exito. Ya puede iniciar sesion."},
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET", "POST"])
def gestionar_cuentas_soporte(request):
    """Exclusivo ADMIN_TI: lista usuarios y aprovisiona cuentas privilegiadas de Soporte N2."""
    user, rol = obtener_sesion_rbac(request)
    if not user:
        return Response({"error": "No autenticado"}, status=status.HTTP_401_UNAUTHORIZED)
    if rol != "ADMIN_TI":
        return Response(
            {"error": "Acceso denegado: solo el Administrador Informatico puede crear cuentas de Soporte Tecnico."},
            status=status.HTTP_403_FORBIDDEN,
        )

    empresa_id = int(request.headers.get("X-Tenant-ID", 1))
    empresa = get_object_or_404(Empresa, id=empresa_id)

    if request.method == "GET":
        usuarios = User.objects.all().order_by("-is_superuser", "-is_staff", "username")
        return Response([
            {
                "id": u.id,
                "username": u.username,
                "email": u.email,
                "rol": "ADMIN_TI" if u.is_superuser else ("SOPORTE_N2" if u.is_staff else "TRABAJADOR"),
                "activo": u.is_active,
            }
            for u in usuarios
        ])

    username = request.data.get("username", "").strip().lower()
    email = request.data.get("email", "").strip().lower()
    password = request.data.get("password", "")
    rol_solicitado = request.data.get("rol", "SOPORTE_N2")

    if not username or not email or len(password) < 8:
        return Response(
            {"error": "Debe ingresar usuario, correo y contrasena minima de 8 caracteres."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if User.objects.filter(username=username).exists():
        return Response({"error": "El usuario ya existe en el sistema."}, status=status.HTTP_400_BAD_REQUEST)

    es_soporte = rol_solicitado == "SOPORTE_N2"
    creado = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=f"TENANT_{empresa_id}",
        is_staff=es_soporte,
        is_superuser=False,
    )
    AuditoriaInmutable.objects.create(
        empresa=empresa,
        codigo_ticket="IAM-ADMIN",
        accion_evento=f"PROVISION_CUENTA_{rol_solicitado}_{creado.username}_POR_{user.username}",
    )
    return Response(
        {"mensaje": f"Cuenta {rol_solicitado} '{creado.username}' aprovisionada por Administrador TI."},
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
def iniciar_sesion(request):
    username = request.data.get("username", "").strip()
    password = request.data.get("password", "")
    user = authenticate(username=username, password=password)
    if not user:
        return Response(
            {"error": "Credenciales invalidas. Verifique usuario y contrasena."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    token, _ = Token.objects.get_or_create(user=user)
    if user.is_superuser:
        rol = "ADMIN_TI"
    elif user.is_staff:
        rol = "SOPORTE_N2"
    else:
        rol = "TRABAJADOR"

    empresa_id = 2 if ("sur" in user.username.lower() or user.first_name == "TENANT_2") else 1
    empresa = Empresa.objects.filter(id=empresa_id).first() or Empresa.objects.first()

    AuditoriaInmutable.objects.create(
        empresa=empresa,
        codigo_ticket="AUTH-LOGIN",
        accion_evento=f"INICIO_SESION_{rol}_{user.username}",
    )
    return Response({
        "token": token.key,
        "username": user.username,
        "email": user.email or f"{user.username}@nexati.cl",
        "rol": rol,
        "empresa_id": empresa.id if empresa else 1,
        "empresa_nombre": empresa.razon_social if empresa else "NexaTI Solutions",
    })


@api_view(["GET"])
def dashboard_sla(request):
    user, rol = obtener_sesion_rbac(request)
    if not user:
        return Response({"error": "No autenticado"}, status=status.HTTP_401_UNAUTHORIZED)
    if rol not in ["SOPORTE_N2", "ADMIN_TI"]:
        return Response({"error": "Acceso denegado: requiere rol Soporte N2 o Admin TI"}, status=status.HTTP_403_FORBIDDEN)

    empresa = get_object_or_404(Empresa, id=request.headers.get("X-Tenant-ID", 1))
    tickets = Ticket.objects.filter(empresa=empresa)
    total = tickets.count()
    abiertos = tickets.filter(estado__in=["ABIERTO_IA", "ESCALADO_N2"]).count()
    resueltos_ia = tickets.filter(resuelto_por_ia=True).count()
    cerrados_n2 = tickets.filter(estado="CERRADO", resuelto_por_ia=False).count()
    criticos = EquipoActivo.objects.filter(empresa=empresa, estado_salud="CRITICO").count()
    sla = 100.0 if total == 0 else round(((total - abiertos) / total) * 100, 1)
    return Response({
        "empresa": empresa.razon_social,
        "total_tickets": total,
        "tickets_abiertos": abiertos,
        "resueltos_ia": resueltos_ia,
        "cerrados_n2": cerrados_n2,
        "equipos_criticos": criticos,
        "cumplimiento_sla": sla,
    })


@api_view(["GET"])
def listar_equipos(request):
    user, rol = obtener_sesion_rbac(request)
    if not user:
        return Response({"error": "No autenticado"}, status=status.HTTP_401_UNAUTHORIZED)
    if rol not in ["SOPORTE_N2", "ADMIN_TI"]:
        return Response({"error": "Acceso denegado: telemetria restringida"}, status=status.HTTP_403_FORBIDDEN)

    equipos = EquipoActivo.objects.filter(empresa_id=request.headers.get("X-Tenant-ID", 1))
    return Response([
        {
            "id": e.id,
            "codigo_qr": e.codigo_qr,
            "hostname": e.hostname,
            "cpu_pct": e.cpu_ultimo,
            "ram_pct": e.ram_ultimo,
            "disco_pct": e.disco_ultimo,
            "estado_salud": e.estado_salud,
        }
        for e in equipos
    ])


@api_view(["GET"])
def listar_auditoria(request):
    user, rol = obtener_sesion_rbac(request)
    if not user:
        return Response({"error": "No autenticado"}, status=status.HTTP_401_UNAUTHORIZED)
    if rol not in ["SOPORTE_N2", "ADMIN_TI"]:
        return Response({"error": "Acceso denegado: auditoria restringida"}, status=status.HTTP_403_FORBIDDEN)

    logs = AuditoriaInmutable.objects.filter(empresa_id=request.headers.get("X-Tenant-ID", 1)).order_by("-timestamp_utc")[:25]
    return Response([
        {
            "codigo_ticket": l.codigo_ticket,
            "accion_evento": l.accion_evento,
            "hash_integridad": l.hash_integridad[:18] + "...",
            "timestamp_utc": l.timestamp_utc.strftime("%Y-%m-%d %H:%M:%S UTC"),
        }
        for l in logs
    ])


@api_view(["GET", "POST"])
def gestionar_tickets(request):
    user, rol = obtener_sesion_rbac(request)
    if not user:
        return Response({"error": "Debe iniciar sesion para operar tickets"}, status=status.HTTP_401_UNAUTHORIZED)

    empresa = get_object_or_404(Empresa, id=request.headers.get("X-Tenant-ID", 1))
    if request.method == "GET":
        tickets = Ticket.objects.filter(empresa=empresa).order_by("-fecha_creacion")
        if rol == "TRABAJADOR":
            tickets = tickets.filter(solicitante_correo=user.email)
        return Response([
            {
                "id": t.id,
                "codigo_unico": t.codigo_unico,
                "solicitante": t.solicitante_correo,
                "tipo_operacion": t.tipo_operacion,
                "origen": t.origen,
                "estado": t.estado,
                "equipo_qr": t.equipo.codigo_qr if t.equipo else "Sin QR",
                "descripcion": t.descripcion,
                "nota_cierre_n2": t.nota_cierre_n2,
                "fecha": t.fecha_creacion.strftime("%d/%m/%Y %H:%M"),
                "historial_ia": [a.detalle_accion for a in t.actuaciones.all()],
            }
            for t in tickets
        ])

    codigo_qr = request.data.get("codigo_qr")
    equipo = EquipoActivo.objects.filter(empresa=empresa, codigo_qr=codigo_qr).first() if codigo_qr else None
    ticket = Ticket.objects.create(
        empresa=empresa,
        equipo=equipo,
        solicitante_correo=user.email or f"{user.username}@nexati.cl",
        tipo_operacion=request.data.get("tipo_operacion", "CONSULTA"),
        origen="QR" if equipo else "WEB",
        descripcion=request.data.get("descripcion", ""),
    )
    AuditoriaInmutable.objects.create(
        empresa=empresa,
        codigo_ticket=ticket.codigo_unico,
        accion_evento=f"CREACION_TICKET_{ticket.origen}_POR_{user.username}",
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
    user, _ = obtener_sesion_rbac(request)
    if not user:
        return Response({"error": "No autenticado"}, status=status.HTTP_401_UNAUTHORIZED)

    ticket = get_object_or_404(Ticket, id=ticket_id, empresa_id=request.headers.get("X-Tenant-ID", 1))
    sanitizado = sanitizar_prompt_ia(request.data.get("mensaje", ticket.descripcion))
    if ticket.tipo_operacion == "MODIFICACION":
        pasos = "1) Validar perfil RBAC en modulo ERP. 2) Verificar certificado digital activo. 3) Si requiere elevacion de privilegios, presione 'Hablar con Tecnico N2'."
    elif ticket.tipo_operacion == "SOPORTE":
        pasos = "1) Verificar enlace de red LAN/Wi-Fi y cola de impresion. 2) Reiniciar terminal. 3) Si persiste el fallo fisico, derive a N2."
    else:
        pasos = "1) Revisar credenciales corporativas vigentes. 2) Limpiar cache de sesion PWA. 3) Confirme si la guia resolvio su consulta."

    guia = f"[Asistente IA N1 · {ticket.codigo_unico}] Contexto sanitizado: '{sanitizado}'. Pasos recomendados: {pasos}"
    ActuacionIASoporte.objects.create(
        ticket=ticket,
        tipo_actor="IA",
        detalle_accion=guia,
        traza_ia_json={"prompt_sanitizado": sanitizado, "contexto_protegido": True},
    )
    return Response({"codigo_unico": ticket.codigo_unico, "respuesta_ia": guia})


@api_view(["POST"])
def confirmar_resolucion_ia(request, ticket_id):
    user, _ = obtener_sesion_rbac(request)
    if not user:
        return Response({"error": "No autenticado"}, status=status.HTTP_401_UNAUTHORIZED)

    ticket = get_object_or_404(Ticket, id=ticket_id, empresa_id=request.headers.get("X-Tenant-ID", 1))
    ticket.estado = "RESUELTO_IA"
    ticket.resuelto_por_ia = True
    ticket.save()
    AuditoriaInmutable.objects.create(
        empresa=ticket.empresa,
        codigo_ticket=ticket.codigo_unico,
        accion_evento=f"CIERRE_CONFIRMADO_POR_IA_{user.username}",
    )
    return Response({"mensaje": f"Ticket {ticket.codigo_unico} cerrado como Resuelto por IA."})


@api_view(["POST"])
def escalar_especialista_n2(request, ticket_id):
    user, _ = obtener_sesion_rbac(request)
    if not user:
        return Response({"error": "No autenticado"}, status=status.HTTP_401_UNAUTHORIZED)

    ticket = get_object_or_404(Ticket, id=ticket_id, empresa_id=request.headers.get("X-Tenant-ID", 1))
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
        accion_evento=f"ESCALAMIENTO_N2_POR_{user.username}",
    )
    return Response({"mensaje": f"Ticket {ticket.codigo_unico} derivado a especialista N2 conservando el mismo ID."})


@api_view(["POST"])
def cerrar_ticket_n2(request, ticket_id):
    user, rol = obtener_sesion_rbac(request)
    if not user:
        return Response({"error": "No autenticado"}, status=status.HTTP_401_UNAUTHORIZED)
    if rol not in ["SOPORTE_N2", "ADMIN_TI"]:
        return Response({"error": "Solo un Especialista N2 autorizado puede cerrar casos"}, status=status.HTTP_403_FORBIDDEN)

    ticket = get_object_or_404(Ticket, id=ticket_id, empresa_id=request.headers.get("X-Tenant-ID", 1))
    ticket.estado = "CERRADO"
    ticket.nota_cierre_n2 = request.data.get("nota_tecnica", f"Cerrado por especialista {user.username} bajo SLA.")
    ticket.save()
    if ticket.equipo:
        ticket.equipo.estado_salud = "NORMAL"
        ticket.equipo.save()
    AuditoriaInmutable.objects.create(
        empresa=ticket.empresa,
        codigo_ticket=ticket.codigo_unico,
        accion_evento=f"CIERRE_TECNICO_N2_POR_{user.username}",
    )
    return Response({"mensaje": f"Ticket {ticket.codigo_unico} cerrado por Especialista N2 ({user.username})."})


@api_view(["POST"])
def ingesta_telemetria(request):
    equipo = get_object_or_404(EquipoActivo, codigo_qr=request.data.get("codigo_qr"))
    cpu = float(request.data.get("cpu_pct", 0))
    ram = float(request.data.get("ram_pct", 0))
    disco = float(request.data.get("disco_pct", 0))
    equipo.cpu_ultimo, equipo.ram_ultimo, equipo.disco_ultimo = cpu, ram, disco
    alerta = cpu > 90.0 or disco > 85.0
    tk_code = None
    if alerta:
        equipo.estado_salud = "CRITICO"
        tk = Ticket.objects.create(
            empresa=equipo.empresa,
            equipo=equipo,
            solicitante_correo="agente-psutil@nexati.cl",
            tipo_operacion="PREVENTIVO",
            origen="AGENTE",
            descripcion=f"Alerta preventiva: CPU={cpu}%, RAM={ram}%, Disco={disco}%",
        )
        tk_code = tk.codigo_unico
        AuditoriaInmutable.objects.create(
            empresa=equipo.empresa,
            codigo_ticket=tk.codigo_unico,
            accion_evento="ALERTA_PREVENTIVA_UMBRAL_CRITICO",
        )
    else:
        equipo.estado_salud = "ADVERTENCIA" if (cpu > 75.0 or disco > 75.0) else "NORMAL"
    equipo.save()
    return Response({"equipo": equipo.codigo_qr, "alerta_critica": alerta, "ticket_preventivo": tk_code})