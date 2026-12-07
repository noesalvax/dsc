"""Datos ficticios y lógica simulada de las seis Tools (sin dependencias del modelo)."""

import copy
import json
import re
from datetime import date, datetime, timedelta

from . import config

AVISO = "Datos simulados con fines de capacitación; no corresponden a clientes reales."
FECHA_SISTEMA = config.FECHA_DEMO     # "hoy" del sistema simulado (fijo para que la demo sea reproducible)
PLAZO_RESPUESTA_DIAS_HABILES = 15     # Manual de Perú: plazo referencial de respuesta
FERIADOS_DEMO = {date(2026, 12, 8), date(2026, 12, 25)}  # calendario simplificado


def leer_json(nombre):
    with open(config.DIR_DATOS / nombre, encoding="utf-8") as archivo:
        return json.load(archivo)


CLIENTES = leer_json("clientes_demo.json")
MOVIMIENTOS = leer_json("movimientos_demo.json")
ASESORES = leer_json("asesores_demo.json")
RECLAMOS_SEMILLA = leer_json("reclamos_demo.json")

# Estado mutable del "sistema" simulado (se reinicia desde la semilla en cada conversación nueva)
RECLAMOS = []
DERIVACIONES = []


def reiniciar_datos():
    RECLAMOS.clear()
    RECLAMOS.extend(copy.deepcopy(RECLAMOS_SEMILLA))
    DERIVACIONES.clear()
    guardar_reclamos()


def guardar_reclamos():
    # Copia de los reclamos de la sesión para inspeccionarlos (no se sube al repositorio)
    with open(config.DIR_DATOS / "reclamos_sesion.json", "w", encoding="utf-8") as archivo:
        json.dump(RECLAMOS, archivo, ensure_ascii=False, indent=2)


reiniciar_datos()

TIPOS_RECLAMO = {
    "consumo_no_reconocido", "compra_duplicada", "importe_incorrecto", "cobro_indebido",
    "compra_no_recibida", "pago_no_aplicado", "devolucion_no_acreditada",
}
MOTIVOS_DERIVACION = {
    "bloqueo_tarjeta": "alta",
    "fraude_en_curso": "alta",
    "vulnerabilidad": "alta",
    "reclamo_vencido": "media",
    "operacion_no_autogestionable": "media",
    "solicitud_cliente": "normal",
}


def respuesta(**datos):
    return json.dumps({**datos, "aviso": AVISO}, ensure_ascii=False, indent=2)


def error(mensaje):
    return json.dumps({"error": mensaje, "aviso": AVISO}, ensure_ascii=False)


def dni_valido(dni):
    return isinstance(dni, str) and len(dni.strip()) == 8 and dni.strip().isdigit()


def ultimos4_validos(valor):
    return isinstance(valor, str) and len(valor.strip()) == 4 and valor.strip().isdigit()


def leer_fecha(texto):
    try:
        return datetime.strptime(str(texto).strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def sumar_dias_habiles(inicio, dias):
    fecha, contados = inicio, 0
    while contados < dias:
        fecha += timedelta(days=1)
        if fecha.weekday() < 5 and fecha not in FERIADOS_DEMO:
            contados += 1
    return fecha


def dias_habiles_entre(inicio, fin):
    if fin <= inicio:
        return -sum(1 for i in range(1, (inicio - fin).days + 1)
                    if (fin + timedelta(days=i)).weekday() < 5 and (fin + timedelta(days=i)) not in FERIADOS_DEMO)
    return sum(1 for i in range(1, (fin - inicio).days + 1)
               if (inicio + timedelta(days=i)).weekday() < 5 and (inicio + timedelta(days=i)) not in FERIADOS_DEMO)


def buscar_cliente(dni):
    return next((c for c in CLIENTES if c["dni"] == dni.strip()), None)


def tarjeta_del_cliente(cliente, ultimos_4):
    return next((t for t in cliente["tarjetas"] if t["ultimos_4"] == ultimos_4.strip()), None)


def fecha_corte(fecha_operacion, dia_corte):
    """Fecha de cierre del estado de cuenta en el que aparece la operación."""
    corte = fecha_operacion.replace(day=dia_corte)
    if fecha_operacion > corte:
        anio, mes = (corte.year + 1, 1) if corte.month == 12 else (corte.year, corte.month + 1)
        corte = date(anio, mes, dia_corte)
    return corte


# ------------------------------------------------------------------ Tool 1
def logica_identificar_cliente(dni: str) -> str:
    if not dni_valido(dni):
        return error("El DNI debe tener exactamente 8 dígitos. No se verificó la identidad.")
    cliente = buscar_cliente(dni)
    if cliente is None:
        return error("No se encontró un cliente con ese DNI en la base ficticia.")
    return respuesta(
        nombre=cliente["nombre"],
        tarjetas=[{k: t[k] for k in ("ultimos_4", "producto", "tipo", "estado", "fecha_bloqueo")}
                  for t in cliente["tarjetas"]],
    )


# ------------------------------------------------------------------ Tool 2
def logica_buscar_transacciones(dni: str, ultimos_4: str, fecha_reclamo: str, dias_ventana: int = 3) -> str:
    if not dni_valido(dni):
        return error("El DNI debe tener exactamente 8 dígitos.")
    if not ultimos4_validos(ultimos_4):
        return error("Indica solo los últimos 4 dígitos de la tarjeta.")
    fecha = leer_fecha(fecha_reclamo)
    if fecha is None:
        return error("La fecha debe tener el formato AAAA-MM-DD.")
    if not isinstance(dias_ventana, int) or not 0 <= dias_ventana <= 30:
        return error("La ventana de búsqueda debe estar entre 0 y 30 días.")
    cliente = buscar_cliente(dni)
    if cliente is None:
        return error("No se encontró un cliente con ese DNI en la base ficticia.")
    tarjeta = tarjeta_del_cliente(cliente, ultimos_4)
    if tarjeta is None:
        return error("La tarjeta indicada no pertenece al cliente identificado.")

    desde, hasta = fecha - timedelta(days=dias_ventana), fecha + timedelta(days=dias_ventana)
    movimientos = [
        {k: m[k] for k in ("id_transaccion", "fecha", "comercio", "monto", "moneda", "estado", "canal")}
        for m in MOVIMIENTOS
        if m["ultimos_4"] == tarjeta["ultimos_4"] and desde <= leer_fecha(m["fecha"]) <= hasta
    ]
    return respuesta(
        tarjeta=tarjeta["ultimos_4"],
        periodo_buscado={"desde": desde.isoformat(), "hasta": hasta.isoformat()},
        fecha_corte_estado_cuenta=fecha_corte(fecha, tarjeta["dia_corte"]).isoformat(),
        cantidad=len(movimientos),
        movimientos=movimientos,
        mensaje=None if movimientos else "No hay movimientos en ese periodo.",
    )


# ------------------------------------------------------------------ Tool 3
EVIDENCIA = {
    "compra_duplicada": "Ticket o comprobante de la compra única y, si existe, constancia del comercio de una sola venta.",
    "preautorizacion": "Comprobante del cargo final; esperar la liberación de la autorización pendiente.",
    "consumo_no_reconocido": "Declaración de no reconocimiento por cada operación y, si hubo robo, denuncia policial.",
    "operacion_internacional": "Comprobante en la moneda original y detalle de la conversión aplicada.",
    "consumo_tarjeta_adicional": "Confirmar con el usuario de la tarjeta adicional si realizó la compra.",
}


def logica_analizar_consumo_reclamado(dni: str, id_transaccion: str) -> str:
    if not dni_valido(dni):
        return error("El DNI debe tener exactamente 8 dígitos.")
    cliente = buscar_cliente(dni)
    if cliente is None:
        return error("No se encontró un cliente con ese DNI en la base ficticia.")
    mov = next((m for m in MOVIMIENTOS if m["id_transaccion"] == str(id_transaccion).strip().upper()), None)
    if mov is None:
        return error(f"No existe la transacción {id_transaccion} en la base ficticia.")
    tarjeta = tarjeta_del_cliente(cliente, mov["ultimos_4"])
    if tarjeta is None:
        return error("La transacción no corresponde a una tarjeta del cliente identificado.")

    alertas, tipo, siguiente = [], "consumo_no_reconocido", (
        "Confirma con el cliente si reconoce la operación; si no la reconoce, registra un reclamo por consumo no reconocido.")
    gemelos = [m for m in MOVIMIENTOS
               if m["id_transaccion"] != mov["id_transaccion"] and m["ultimos_4"] == mov["ultimos_4"]
               and m["comercio"] == mov["comercio"] and m["monto"] == mov["monto"] and m["fecha"] == mov["fecha"]]

    if gemelos:
        if any(m["estado"] == "pendiente" for m in gemelos + [mov]):
            tipo = "preautorizacion"
            alertas.append(f"Hay un cargo igual ({gemelos[0]['id_transaccion']}) pero uno está PENDIENTE: "
                           "puede ser una preautorización, no una compra duplicada.")
            siguiente = "No registrar reclamo todavía: explicar que la autorización pendiente debería liberarse."
        else:
            tipo = "compra_duplicada"
            alertas.append(f"Cargo idéntico procesado: {gemelos[0]['id_transaccion']} "
                           f"({mov['comercio']}, {mov['moneda']} {mov['monto']:.2f}, {mov['fecha']}).")
            siguiente = "Confirmar con el cliente cuál cargo es el correcto y registrar el reclamo SOLO por el segundo."

    if tarjeta["fecha_bloqueo"] and leer_fecha(mov["fecha"]) > leer_fecha(tarjeta["fecha_bloqueo"]):
        tipo = "consumo_no_reconocido"
        alertas.append(f"La operación es POSTERIOR al bloqueo de la tarjeta ({tarjeta['fecha_bloqueo']}).")
        siguiente = "Registrar reclamo por consumo no reconocido y derivar a un asesor por posible fraude."
    if mov["moneda"] != "PEN":
        alertas.append("Operación en moneda extranjera: revisar el tipo de cambio y la conversión aplicada.")
    if tarjeta["tipo"] == "adicional":
        alertas.append("La operación se hizo con una tarjeta ADICIONAL: el titular responde por sus consumos.")

    evidencia = [EVIDENCIA[tipo]]
    if mov["moneda"] != "PEN":
        evidencia.append(EVIDENCIA["operacion_internacional"])
    if tarjeta["tipo"] == "adicional":
        evidencia.append(EVIDENCIA["consumo_tarjeta_adicional"])
    return respuesta(
        transaccion={k: mov[k] for k in ("id_transaccion", "fecha", "comercio", "monto", "moneda", "estado")},
        tipo_caso_sugerido=tipo,
        alertas=alertas or ["Sin alertas automáticas: el cargo no coincide con otro movimiento."],
        evidencia_sugerida=evidencia,
        siguiente_paso=siguiente,
    )


# ------------------------------------------------------------------ Tool 4
def logica_registrar_reclamo(dni: str, ultimos_4: str, id_transaccion: str, tipo_reclamo: str, descripcion: str) -> str:
    faltantes = [nombre for nombre, valor in [("dni", dni), ("ultimos_4", ultimos_4), ("id_transaccion", id_transaccion),
                                              ("tipo_reclamo", tipo_reclamo), ("descripcion", descripcion)]
                 if not str(valor or "").strip()]
    if faltantes:
        return error(f"Faltan datos obligatorios: {', '.join(faltantes)}.")
    if not dni_valido(dni) or not ultimos4_validos(ultimos_4):
        return error("Revisa el DNI (8 dígitos) y los últimos 4 dígitos de la tarjeta.")
    if tipo_reclamo not in TIPOS_RECLAMO:
        return error(f"tipo_reclamo no válido. Usa uno de: {', '.join(sorted(TIPOS_RECLAMO))}.")
    cliente = buscar_cliente(dni)
    if cliente is None:
        return error("No se encontró un cliente con ese DNI en la base ficticia.")
    if tarjeta_del_cliente(cliente, ultimos_4) is None:
        return error("La tarjeta indicada no pertenece al cliente identificado.")
    id_tx = id_transaccion.strip().upper()
    mov = next((m for m in MOVIMIENTOS if m["id_transaccion"] == id_tx and m["ultimos_4"] == ultimos_4.strip()), None)
    if mov is None:
        return error("La transacción no existe o no pertenece a esa tarjeta.")

    # Validación de duplicidad: un solo reclamo abierto por transacción
    existente = next((r for r in RECLAMOS if r["id_transaccion"] == id_tx and not r["estado"].startswith("Cerrado")), None)
    if existente:
        return respuesta(
            duplicado=True,
            mensaje="Ya existe un reclamo abierto para esta transacción; no se registró uno nuevo.",
            numero_reclamo=existente["numero_reclamo"],
            estado=existente["estado"],
            fecha_limite_respuesta=existente["fecha_limite_respuesta"],
        )

    correlativo = max(int(r["numero_reclamo"].split("-")[-1]) for r in RECLAMOS) + 1
    nuevo = {
        "numero_reclamo": f"RC-{FECHA_SISTEMA.year}-{correlativo:06d}",
        "dni": dni.strip(),
        "ultimos_4": ultimos_4.strip(),
        "id_transaccion": id_tx,
        "tipo_reclamo": tipo_reclamo,
        "descripcion": descripcion.strip(),
        "fecha_registro": FECHA_SISTEMA.isoformat(),
        "fecha_limite_respuesta": sumar_dias_habiles(FECHA_SISTEMA, PLAZO_RESPUESTA_DIAS_HABILES).isoformat(),
        "estado": "Registrado",
        "respuesta": None,
    }
    RECLAMOS.append(nuevo)
    guardar_reclamos()
    return respuesta(
        duplicado=False,
        numero_reclamo=nuevo["numero_reclamo"],
        fecha_registro=nuevo["fecha_registro"],
        fecha_limite_respuesta=nuevo["fecha_limite_respuesta"],
        plazo=f"{PLAZO_RESPUESTA_DIAS_HABILES} días hábiles",
        transaccion=f"{mov['comercio']} {mov['moneda']} {mov['monto']:.2f} ({mov['fecha']})",
    )


# ------------------------------------------------------------------ Tool 5
def logica_consultar_estado_reclamo(numero_reclamo: str) -> str:
    numero = str(numero_reclamo or "").strip().upper()
    if not re.fullmatch(r"RC-\d{4}-\d{6}", numero):
        return error("El número de reclamo debe tener el formato RC-AAAA-NNNNNN.")
    reclamo = next((r for r in RECLAMOS if r["numero_reclamo"] == numero), None)
    if reclamo is None:
        return error(f"No se encontró el reclamo {numero} en la base ficticia.")
    limite = leer_fecha(reclamo["fecha_limite_respuesta"])
    cerrado = reclamo["estado"].startswith("Cerrado")
    restantes = dias_habiles_entre(FECHA_SISTEMA, limite)
    return respuesta(
        numero_reclamo=numero,
        tarjeta=reclamo["ultimos_4"],
        tipo_reclamo=reclamo["tipo_reclamo"],
        estado=reclamo["estado"],
        fecha_registro=reclamo["fecha_registro"],
        fecha_limite_respuesta=reclamo["fecha_limite_respuesta"],
        dias_habiles_restantes=None if cerrado else restantes,
        respuesta_del_banco=reclamo["respuesta"],
        puede_escalar=(not cerrado and restantes < 0),
        nota=("El plazo venció sin respuesta: el cliente puede escalar el caso o pedir un asesor."
              if (not cerrado and restantes < 0) else None),
    )


# ------------------------------------------------------------------ Tool 6
def logica_derivar_a_asesor(motivo: str, resumen_caso: str, ultimos_4: str = "") -> str:
    motivo = str(motivo or "").strip().lower()
    if motivo not in MOTIVOS_DERIVACION:
        return error(f"Motivo no válido. Usa uno de: {', '.join(MOTIVOS_DERIVACION)}.")
    if len(str(resumen_caso or "").strip()) < 10:
        return error("Incluye un resumen del caso (tipo, monto, fecha, comercio y acciones realizadas).")
    if ultimos_4 and not ultimos4_validos(ultimos_4):
        return error("Indica solo los últimos 4 dígitos de la tarjeta.")
    asesor = next(a for a in ASESORES if motivo in a["motivos"])
    ticket = f"DER-{FECHA_SISTEMA.year}-{len(DERIVACIONES) + 1:04d}"
    DERIVACIONES.append({"ticket": ticket, "motivo": motivo, "resumen": resumen_caso.strip(),
                         "ultimos_4": ultimos_4, "asesor": asesor["id_asesor"]})
    datos = dict(
        ticket=ticket,
        motivo=motivo,
        prioridad=MOTIVOS_DERIVACION[motivo],
        asesor=f"{asesor['nombre']} ({asesor['id_asesor']}, asesor ficticio)",
        area=asesor["area"],
        telefono_ficticio=asesor["telefono"],
        anexo=asesor["anexo"],
        horario=asesor["horario"],
    )
    if motivo == "bloqueo_tarjeta":
        datos["instruccion"] = (
            f"El agente virtual NO bloquea tarjetas. Llama al asesor al {asesor['telefono']} anexo {asesor['anexo']} "
            f"indicando el ticket {ticket} para bloquear la tarjeta terminada en {ultimos_4 or '----'}.")
    return respuesta(**datos)


