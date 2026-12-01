from django.urls import path
from . import views
urlpatterns=[
  path(
    "shows/<int:show_id>/seats/",
    views.seat_selection,
    name="seat_selection"
),
path(
    "booking/<str:booking_id>/demo-payment/",
    views.demo_payment,
    name="demo_payment"
),
path(
    "shows/<int:show_id>/availability/",
    views.seat_availability,
    name="seat_availability"
),path(
    "booking/<str:booking_id>/ticket/",
    views.booking_ticket,
    name="booking_ticket"
),
 path("",views.discover,name="discover"),path("movie/<slug:slug>/",views.movie_detail,name="movie_detail"),
 path("shows/<int:show_id>/reserve/",views.reserve,name="reserve"),
 path("booking/<str:booking_id>/seats/",views.update_reservation,name="update_reservation"),
 path("booking/<str:booking_id>/pay/",views.create_payment,name="create_payment"),
 path("payments/verify/",views.verify_payment,name="verify_payment"),path("payments/webhook/",views.razorpay_webhook,name="razorpay_webhook"),
 path("my-bookings/",views.my_bookings,name="my_bookings"),path("movie/<int:movie_id>/review/",views.add_review,name="add_review"),
 path("review/<int:review_id>/report/",views.report_review,name="report_review"),
 path("admin/analytics/",views.analytics,name="analytics"),path("admin/analytics.csv",views.export_csv,name="export_csv"),
 path("login/", views.login_view, name="login"),
 path("logout/", views.logout_view, name="logout"),
 path("register/", views.register_view, name="register"),
 path("booking/<str:booking_id>/payment/",views.payment_page,name="payment_page"),
 path("booking/<str:booking_id>/pay/", views.create_payment, name="create_payment"),
]
