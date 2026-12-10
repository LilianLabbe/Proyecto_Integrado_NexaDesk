from django.test import TestCase
from rest_framework.test import APIClient
from .models import Empresa, EquipoActivo, Ticket
from .views import sanitizar_prompt_ia


class NexaDeskQATests(TestCase):
    def setUp(self):
        self.emp_a = Empresa.objects.create(rut_empresa="76.111.111-1", razon_social="NexaTI Solutions")
        self.emp_b = Empresa.objects.create(rut_empresa="76.222.222-2", razon_social="Empresa B")
        self.eq = EquipoActivo.objects.create(empresa=self.emp_a, codigo_qr="QR-NEXA-002", hostname="CAJA-02")
        self.client = APIClient()

    def test_pu01_sanitizacion_secretos(self):
        texto = "Error al conectar con password=MiClaveSecreta123 y rut 12.345.678-9"
        resultado = sanitizar_prompt_ia(texto)
        self.assertNotIn("MiClaveSecreta123", resultado)
        self.assertIn("[REDACTADO]", resultado)

    def test_ps01_aislamiento_multitenant_anti_idor(self):
        ticket_a = Ticket.objects.create(empresa=self.emp_a, descripcion="Falla POS")
        resp = self.client.post(
            f"/api/v1/tickets/{ticket_a.id}/escalar-n2/",
            HTTP_X_TENANT_ID=str(self.emp_b.id),
        )
        self.assertEqual(resp.status_code, 404)
