from decouple import config
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from orders.models import Order
from .services import create_payment_intent
import stripe

def _start_payment(request, checkout=False):
    reference = request.data.get("reference") or request.data.get("ref")
    order_id = request.data.get("order_id")
    orders = Order.objects.filter(user=request.user, is_paid=False, status="pending")
    if order_id is not None:
        if type(order_id) is not int and not (isinstance(order_id, str) and order_id.isdecimal() and len(order_id) < 19):
            return Response({"error": "Invalid order ID"}, status=400)
        order = get_object_or_404(orders, pk=order_id)
    elif isinstance(reference, str) and 0 < len(reference) <= 100:
        matches = list(orders.filter(reference=reference)[:2])
        if len(matches) != 1:
            return Response({"error": "Order not found"}, status=404)
        order = matches[0]
    else:
        return Response({"error": "Create an order first; order_id is required"}, status=400)
    if order.total_price <= 0:
        return Response({"error": "Invalid order total"}, status=400)
    try:
        result = create_payment_intent(
            amount_eur=order.total_price,
            reference=str(order.pk),
            metadata={"order_id": str(order.pk), "user_id": str(order.user_id), "source": "shoplg_order_v2"},
            return_url=config("FROND_URL").rstrip("/") + "/success" if checkout else None,
        )
    except stripe.error.StripeError:
        return Response({"error": "Payment provider unavailable"}, status=502)
    return Response(result)

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def get_stripe_client_secret(request):
    return _start_payment(request)

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_checkout_session(request):
    return _start_payment(request, checkout=True)

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def init_payment(request):
    return _start_payment(request)

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def init_ref_payment(request):
    return _start_payment(request, checkout=True)

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def init_cart_payment(request):
    return Response({"error": "Create an order before starting payment"}, status=409)

init_cart_payment_stripe = init_cart_payment

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_task_status(request):
    return Response({"error": "Legacy asynchronous payment route disabled"}, status=410)

class CheckOrderPayment(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, reference):
        orders = list(Order.objects.filter(user=request.user, reference=reference)[:2])
        if len(orders) != 1:
            return Response({"error": "Order not found"}, status=404)
        return Response({"is_paid": orders[0].is_paid})
