from celery import shared_task

# Old queued tasks cannot create a payment without an authenticated order.
@shared_task
def initiate_cart_payment_task(*args, **kwargs):
    return {"error": "Legacy payment task disabled"}

@shared_task
def initiate_ref_payment_task(*args, **kwargs):
    return {"error": "Legacy payment task disabled"}
