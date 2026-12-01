from celery import shared_task
from django.core.mail import EmailMessage
from django.conf import settings
from django.template.loader import render_to_string
from .models import Booking
from .ticket import build_ticket
@shared_task(bind=True,autoretry_for=(Exception,),retry_backoff=True,retry_kwargs={"max_retries":5})
def email_ticket(self,booking_id):
    b=Booking.objects.select_related("user","show__movie","show__screen__theater").get(pk=booking_id)
    pdf=build_ticket(b)
    msg=EmailMessage(subject=f"Your movie ticket - {b.booking_id}",body="Your confirmed ticket is attached.",
        to=[b.user.email])
    msg.attach(f"{b.booking_id}.pdf",pdf,"application/pdf")
    msg.send(fail_silently=False)
