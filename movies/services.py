from datetime import timedelta
from uuid import uuid4
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.utils import timezone
from .models import Booking, SeatReservation, Seat, Payment
def expire_holds():
    now = timezone.now()

    with transaction.atomic():
        expired_bookings = Booking.objects.filter(
            status="PENDING",
            reservations__expires_at__lte=now
        ).distinct()

        expired_ids = list(
            expired_bookings.values_list("id", flat=True)
        )

        if expired_ids:
            Booking.objects.filter(
                id__in=expired_ids,
                status="PENDING"
            ).update(status="EXPIRED")

            SeatReservation.objects.filter(
                booking_id__in=expired_ids
            ).delete()

@transaction.atomic
def reserve_seats(user, show_id, seat_ids):
    if not seat_ids or len(set(seat_ids))!=len(seat_ids): raise ValueError("Select unique seats.")
    expire_holds()
    seats=list(Seat.objects.select_for_update().filter(id__in=seat_ids,screen__shows__id=show_id))
    if len(seats)!=len(set(seat_ids)): raise ValueError("Invalid seat for this show.")
    now=timezone.now()
    conflict=SeatReservation.objects.filter(seat_id__in=seat_ids,booking__show_id=show_id).filter(
        Q(expires_at__gt=now,booking__status="PENDING")|Q(booking__status="CONFIRMED"))
    if conflict.exists(): raise ValueError("One or more seats are no longer available.")
    from .models import Show
    show=Show.objects.get(pk=show_id)
    booking=Booking.objects.create(user=user,show=show,booking_id=uuid4().hex[:20].upper(),
        amount=show.seat_price*len(seats))
    SeatReservation.objects.bulk_create([SeatReservation(booking=booking,seat=s,expires_at=now+timedelta(minutes=2)) for s in seats])
    return booking

@transaction.atomic
def change_seats(booking,user,seat_ids):
    booking=Booking.objects.select_for_update().get(pk=booking.pk,user=user,status="PENDING")
    SeatReservation.objects.filter(booking=booking).delete()
    now=timezone.now()
    conflicts=SeatReservation.objects.filter(seat_id__in=seat_ids,booking__show=booking.show).filter(
      Q(expires_at__gt=now,booking__status="PENDING")|Q(booking__status="CONFIRMED"))
    if conflicts.exists(): raise ValueError("Seat unavailable")
    seats=list(Seat.objects.filter(id__in=seat_ids,screen=booking.show.screen))
    if len(seats)!=len(set(seat_ids)): raise ValueError("Invalid seats")
    SeatReservation.objects.bulk_create([SeatReservation(booking=booking,seat=s,expires_at=now+timedelta(minutes=2)) for s in seats])
    booking.amount=booking.show.seat_price*len(seats); booking.save(update_fields=["amount"])
    return booking

@transaction.atomic
def mark_payment_success(payment, provider_payment_id):

    p = Payment.objects.select_for_update().get(pk=payment.pk)

    b = Booking.objects.select_for_update().get(pk=p.booking_id)

    if p.status == "SUCCESS" and b.status == "CONFIRMED":
        return b

    if b.status != "PENDING":
        raise ValueError("Booking is no longer payable.")

    if p.amount != b.amount:
        raise ValueError("Payment amount does not match booking amount.")

    now = timezone.now()

    all_reservations = b.reservations.select_for_update()

    total_seats = all_reservations.count()

    valid_seats = all_reservations.filter(
        expires_at__gt=now
    ).count()

    if total_seats == 0 or valid_seats != total_seats:
        raise ValueError("Seat hold expired. Please book again.")

    p.status = "SUCCESS"
    p.provider_payment_id = provider_payment_id
    p.save()

    b.status = "CONFIRMED"
    b.save(update_fields=["status"])

    from .tasks import email_ticket

    transaction.on_commit(lambda: email_ticket.delay(b.id))

    return b