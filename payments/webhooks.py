import os
import stripe
from django.db import transaction
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from orders.models import Order

@csrf_exempt
@require_POST
def handle_payment_notification(request):
    secret = os.getenv("STRIPE_WEBHOOK_SECRET")
    if not secret:
        return HttpResponse(status=503)
    try:
        event = stripe.Webhook.construct_event(request.body, request.META.get("HTTP_STRIPE_SIGNATURE", ""), secret)
    except (ValueError, stripe.error.SignatureVerificationError):
        return HttpResponse(status=400)
    kind = event["type"]
    if kind not in ("checkout.session.completed", "checkout.session.async_payment_succeeded", "payment_intent.succeeded"):
        return HttpResponse(status=200)
    obj = event["data"]["object"]
    metadata = obj.get("metadata") or {}
    if metadata.get("source") != "shoplg_order_v2":
        return HttpResponse(status=200)
    if kind == "payment_intent.succeeded":
        if obj.get("status") != "succeeded":
            return HttpResponse(status=200)
        amount = obj.get("amount_received")
    else:
        if obj.get("payment_status") != "paid" or obj.get("mode") != "payment":
            return HttpResponse(status=200)
        amount = obj.get("amount_total")
    order_id = metadata.get("order_id")
    if not isinstance(order_id, str) or not order_id.isdecimal() or len(order_id) > 18:
        return HttpResponse(status=400)
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id).first()
        if not order or metadata.get("user_id") != str(order.user_id):
            return HttpResponse(status=400)
        if obj.get("currency") != "eur" or amount != int(order.total_price * 100) or order.total_price <= 0:
            return HttpResponse(status=400)
        if order.is_paid:
            return HttpResponse(status=200)
        if order.status != "pending":
            return HttpResponse(status=409)
        order.is_paid = True
        order.save(update_fields=["is_paid", "updated_at"])
    return HttpResponse(status=200)
