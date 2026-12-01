import json, csv, io
from django.conf import settings
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.db.models import Count, Avg, Sum, Q
from django.http import JsonResponse, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from .models import *
from .services import reserve_seats, change_seats, expire_holds, mark_payment_success
from .serializers import ReviewSerializer
from django.contrib.auth import authenticate, login,logout 
from django.shortcuts import redirect
from django.contrib.auth.forms import UserCreationForm
from uuid import uuid4
def discover(request):
    qs=Movie.objects.all().prefetch_related("genres","languages")
    q=request.GET.get("q")
    if q: qs=qs.filter(title__icontains=q)
    for field in ["genres__id","languages__id"]:
        val=request.GET.get(field)
        if val: qs=qs.filter(**{field:val})
    city=request.GET.get("city")
    if city: qs=qs.filter(shows__screen__theater__city__iexact=city,shows__starts_at__gte=timezone.now())
    rating=request.GET.get("rating")
    if rating: qs=qs.annotate(avg=Avg("reviews__rating")).filter(avg__gte=rating)
    sort=request.GET.get("sort","newest")
    if sort=="rating": qs=qs.annotate(avg=Avg("reviews__rating")).order_by("-avg")
    elif sort=="popular": qs=qs.annotate(n=Count("shows__booking")).order_by("-n")
    else: qs=qs.order_by("-release_date","title")
    return render(request,"movies/discover.html",{"movies":qs.distinct()[:60],"count":qs.distinct().count()})

def movie_detail(request,slug):
    movie=get_object_or_404(Movie,slug=slug)
    if request.user.is_authenticated: MovieView.objects.create(user=request.user,movie=movie)
    similar=Movie.objects.filter(genres__in=movie.genres.all(),languages__in=movie.languages.all()).exclude(pk=movie.pk).distinct()[:6]
    return render(request,"movies/detail.html",{"movie":movie,"similar":similar})

@login_required
@require_POST
def reserve(request,show_id):
    try:
        data=json.loads(request.body)
        b=reserve_seats(request.user,show_id,data.get("seat_ids",[]))
        return JsonResponse({"booking_id":b.booking_id,"booking_pk":b.pk,"amount":str(b.amount),"expires_in_seconds":120})
    except Exception as e: return JsonResponse({"error":str(e)},status=400)

@login_required
@require_POST
def update_reservation(request,booking_id):
    try:
        b=get_object_or_404(Booking,booking_id=booking_id,user=request.user)
        b=change_seats(b,request.user,json.loads(request.body).get("seat_ids",[]))
        return JsonResponse({"amount":str(b.amount),"expires_in_seconds":120})
    except Exception as e: return JsonResponse({"error":str(e)},status=400)
@login_required
def payment_page(request, booking_id):

    booking = get_object_or_404(
        Booking,
        booking_id=booking_id,
        user=request.user,
        status="PENDING"
    )

    reservations = booking.reservations.select_related(
        "seat"
    ).filter(
        expires_at__gt=timezone.now()
    )

    if not reservations.exists():
        booking.status = "EXPIRED"
        booking.save(update_fields=["status"])

        return redirect("my_bookings")

    return render(
        request,
        "movies/payment.html",
        {
            "booking": booking,
            "reservations": reservations,
            "show": booking.show
        }
    )
@login_required
@require_POST
@transaction.atomic
def demo_payment(request, booking_id):

    booking = get_object_or_404(
        Booking.objects.select_for_update(),
        booking_id=booking_id,
        user=request.user
    )

    if booking.status != "PENDING":
        return JsonResponse({
            "success": False,
            "error": "Booking is not pending. Current status: " + booking.status
        }, status=400)

    payment = Payment.objects.create(
        booking=booking,
        amount=booking.amount,
        status="CREATED"
    )

    demo_transaction_id = "DEMO_" + uuid4().hex[:16].upper()

    try:
        confirmed_booking = mark_payment_success(
            payment,
            demo_transaction_id
        )

        return JsonResponse({
            "success": True,
            "message": "Demo payment successful!",
            "booking_id": confirmed_booking.booking_id
        })

    except ValueError as e:
        payment.status = "FAILED"
        payment.save(update_fields=["status"])

        return JsonResponse({
            "success": False,
            "error": str(e)
        }, status=400)
@login_required
@require_POST
def create_payment(request,booking_id):
    b=get_object_or_404(Booking,booking_id=booking_id,user=request.user,status="PENDING")
    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        return JsonResponse({"error":"Configure Razorpay keys in environment."},status=503)
    import razorpay
    client=razorpay.Client(auth=(settings.RAZORPAY_KEY_ID,settings.RAZORPAY_KEY_SECRET))
    order=client.order.create({"amount":int(b.amount*100),"currency":"INR","receipt":b.booking_id})
    p=Payment.objects.create(booking=b,provider_order_id=order["id"],amount=b.amount)
    return JsonResponse({"key":settings.RAZORPAY_KEY_ID,"order":order,"payment_id":p.pk})

@login_required
@require_POST
def verify_payment(request):
    import razorpay
    data=json.loads(request.body)
    client=razorpay.Client(auth=(settings.RAZORPAY_KEY_ID,settings.RAZORPAY_KEY_SECRET))
    try:
        client.utility.verify_payment_signature({"razorpay_order_id":data["razorpay_order_id"],
          "razorpay_payment_id":data["razorpay_payment_id"],"razorpay_signature":data["razorpay_signature"]})
        p=get_object_or_404(Payment,provider_order_id=data["razorpay_order_id"],booking__user=request.user)
        b=mark_payment_success(p,data["razorpay_payment_id"])
        return JsonResponse({"status":"CONFIRMED","booking_id":b.booking_id})
    except Exception as e: return JsonResponse({"error":str(e)},status=400)

@csrf_exempt
@require_POST
def razorpay_webhook(request):
    import hmac, hashlib, os
    secret=os.getenv("RAZORPAY_WEBHOOK_SECRET","")
    signature=request.headers.get("X-Razorpay-Signature","")
    expected=hmac.new(secret.encode(),request.body,hashlib.sha256).hexdigest()
    if not secret or not hmac.compare_digest(signature,expected): return HttpResponse(status=400)
    payload=json.loads(request.body)
    if payload.get("event")=="payment.captured":
        entity=payload["payload"]["payment"]["entity"]
        p=Payment.objects.filter(provider_order_id=entity.get("order_id")).first()
        if p:
            try: mark_payment_success(p,entity["id"])
            except Exception: pass
    return HttpResponse(status=200)

@login_required
def my_bookings(request):
    return render(request,"movies/bookings.html",{"bookings":Booking.objects.filter(user=request.user).prefetch_related("reservations__seat","payments").order_by("-created_at")})

@login_required
@require_POST
def add_review(request, movie_id):
    try:
        data = json.loads(request.body)

        booking = get_object_or_404(
            Booking,
            user=request.user,
            show__movie_id=movie_id,
            status="CONFIRMED",
            show__starts_at__lt=timezone.now()
        )

        serializer = ReviewSerializer(data=data)

        if not serializer.is_valid():
            return JsonResponse(
                serializer.errors,
                status=400
            )

        review, created = Review.objects.update_or_create(
            movie_id=movie_id,
            user=request.user,
            defaults={
                "booking": booking,
                "rating": serializer.validated_data["rating"],
                "text": serializer.validated_data["text"]
            }
        )

        return JsonResponse({
            "ok": True,
            "created": created,
            "review": ReviewSerializer(review).data
        })

    except (ValueError, KeyError):
        return JsonResponse(
            {"error": "Invalid review data"},
            status=400
        )
@login_required
@require_POST
def report_review(request,review_id):
    r=get_object_or_404(Review,pk=review_id)
    r.is_reported=True; r.save(update_fields=["is_reported"])
    return JsonResponse({"ok":True})

@login_required
@permission_required("movies.view_booking",raise_exception=True)
def analytics(request):
    start=request.GET.get("start"); end=request.GET.get("end")
    qs=Booking.objects.filter(status="CONFIRMED")
    if start: qs=qs.filter(created_at__date__gte=start)
    if end: qs=qs.filter(created_at__date__lte=end)
    totals=qs.aggregate(revenue=Sum("amount"),bookings=Count("id"))
    by_day=list(qs.extra(select={"day":"date(created_at)"}).values("day").annotate(revenue=Sum("amount"),bookings=Count("id")).order_by("day"))
    top_movies=list(qs.values("show__movie__title").annotate(bookings=Count("id")).order_by("-bookings")[:10])
    return render(request,"movies/analytics.html",{"totals":totals,"by_day":by_day,"top_movies":top_movies})

@login_required
@permission_required("movies.view_booking",raise_exception=True)
def export_csv(request):
    qs=Booking.objects.filter(status="CONFIRMED").select_related("show__movie","user")
    start=request.GET.get("start"); end=request.GET.get("end")
    if start: qs=qs.filter(created_at__date__gte=start)
    if end: qs=qs.filter(created_at__date__lte=end)
    response=HttpResponse(content_type="text/csv")
    response["Content-Disposition"]='attachment; filename="booking-report.csv"'
    w=csv.writer(response); w.writerow(["Booking ID","User","Movie","Amount","Created","Status"])
    for b in qs.iterator(chunk_size=2000): w.writerow([b.booking_id,b.user.username,b.show.movie.title,b.amount,b.created_at,b.status])
    return response
from django.views.decorators.http import require_GET
from django.contrib.auth.decorators import login_required
from django.db.models import Q


@login_required
def seat_selection(request, show_id):
    show = get_object_or_404(
        Show.objects.select_related(
            "movie", "screen", "screen__theater"
        ),
        id=show_id
    )

    return render(
        request,
        "movies/seat_selection.html",
        {"show": show}
    )


@login_required
@require_GET
def seat_availability(request, show_id):
    show = get_object_or_404(Show, id=show_id)

    # Release expired reservations first
    expire_holds()

    seats = Seat.objects.filter(
        screen=show.screen
    ).order_by("row", "number")

    now = timezone.now()

    reservations = SeatReservation.objects.filter(
        booking__show=show
    ).filter(
        Q(
            booking__status="PENDING",
            expires_at__gt=now
        ) |
        Q(booking__status="CONFIRMED")
    ).values_list(
        "seat_id", "booking__status"
    )

    seat_status = {
        seat_id: (
            "booked" if status == "CONFIRMED" else "reserved"
        )
        for seat_id, status in reservations
    }

    seat_data = []

    for seat in seats:
        seat_data.append({
            "id": seat.id,
            "row": seat.row,
            "number": seat.number,
            "label": str(seat),
            "status": seat_status.get(seat.id, "available")
        })

    return JsonResponse({
        "show_id": show.id,
        "seats": seat_data,
        "price": str(show.seat_price)
    })
 

def login_view(request):
    error = ""

    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None:
            login(request, user)
            return redirect("/")

        else:
            error = "Invalid username or password!"

    return render(request, "movies/registration/login.html", {"error": error})
def register_view(request):
    if request.method == "POST":
        form = UserCreationForm(request.POST)

        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("/")

    else:
        form = UserCreationForm()

    return render(
        request,
        "movies/registration/register.html",
        {"form": form}

    )@login_required
def booking_ticket(request, booking_id):
    booking = get_object_or_404(
        Booking,
        booking_id=booking_id,
        user=request.user,
        status="CONFIRMED"
    )

    reservations = booking.reservations.select_related("seat").all()

    return render(
        request,
        "movies/ticket.html",
        {
            "booking": booking,
            "reservations": reservations
        }
    )@login_required
def booking_ticket(request, booking_id):
    booking = get_object_or_404(
        Booking,
        booking_id=booking_id,
        user=request.user,
        status="CONFIRMED"
    )

    reservations = booking.reservations.select_related(
        "seat"
    ).all()

    return render(
        request,
        "movies/ticket.html",
        {
            "booking": booking,
            "reservations": reservations
        }
    )


def logout_view(request):
    logout(request)
    return redirect("login")