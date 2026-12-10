import psutil
import requests

API_URL = "http://127.0.0.1:8000/api/v1/telemetria/ingesta/"
CODIGO_QR_EQUIPO = "QR-NEXA-002"


def recolectar_y_enviar():
    payload = {
        "codigo_qr": CODIGO_QR_EQUIPO,
        "cpu_pct": psutil.cpu_percent(interval=1),
        "ram_pct": psutil.virtual_memory().percent,
        "disco_pct": psutil.disk_usage("/").percent,
    }
    try:
        resp = requests.post(API_URL, json=payload, timeout=5)
        print(f"[Telemetria] Enviado: {payload} -> Respuesta: {resp.json()}")
    except Exception as exc:
        print(f"[Error Agente] {exc}")


if __name__ == "__main__":
    recolectar_y_enviar()
