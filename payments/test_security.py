from unittest.mock import patch
from decimal import Decimal
from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from django.urls import reverse
from orders.models import Order
import os

class PaymentSecurityTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="buyer", email="buyer@example.test", password="test-password")
        self.other = User.objects.create_user(username="other", email="other@example.test", password="test-password")
        self.order = Order.objects.create(user=self.user, total_price=Decimal("42.50"), reference="test-order")
        self.client = APIClient()

    @patch("payments.views.create_payment_intent")
    def test_client_amount_ignored_and_owner_checked(self, create):
        create.return_value = {"id": "pi_test"}
        self.client.force_authenticate(self.other)
        response = self.client.post(reverse("stripe_client_secret"), {"order_id": self.order.pk, "amount": 1}, format="json")
        self.assertEqual(response.status_code, 404)
        create.assert_not_called()
        self.client.force_authenticate(self.user)
        response = self.client.post(reverse("stripe_client_secret"), {"order_id": self.order.pk, "amount": 1}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(create.call_args.kwargs["amount_eur"], Decimal("42.50"))

    @patch.dict(os.environ, {"STRIPE_WEBHOOK_SECRET": "whsec_test"})
    @patch("payments.webhooks.stripe.Webhook.construct_event")
    def test_webhook_amount_and_replay(self, construct):
        obj = {"metadata": {"source":"shoplg_order_v2", "order_id":str(self.order.pk), "user_id":str(self.user.pk)}, "currency":"eur", "status":"succeeded", "amount_received":100}
        construct.return_value = {"type":"payment_intent.succeeded", "data":{"object":obj}}
        url = reverse("stripe_webhook")
        self.assertEqual(self.client.post(url, {}, format="json").status_code, 400)
        self.order.refresh_from_db()
        self.assertFalse(self.order.is_paid)
        obj["amount_received"] = 4250
        self.assertEqual(self.client.post(url, {}, format="json").status_code, 200)
        self.assertEqual(self.client.post(url, {}, format="json").status_code, 200)
        self.order.refresh_from_db()
        self.assertTrue(self.order.is_paid)
