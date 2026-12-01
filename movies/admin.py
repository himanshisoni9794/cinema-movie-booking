from django.contrib import admin
from .models import *
admin.site.register([Genre,Language,CastMember,Movie,PosterImage,Theater,Screen,Seat,Show,Booking,SeatReservation,Payment,Review,MovieView])
