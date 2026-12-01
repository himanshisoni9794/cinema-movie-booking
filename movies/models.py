from django.conf import settings
from django.db import models
from django.db.models import Avg
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator

class Genre(models.Model):
    name=models.CharField(max_length=80,unique=True)
    def __str__(self): return self.name
class Language(models.Model):
    name=models.CharField(max_length=80,unique=True)
    def __str__(self): return self.name
class CastMember(models.Model):
    name=models.CharField(max_length=120)
    bio=models.TextField(blank=True)
    def __str__(self): return self.name
class Movie(models.Model):
    title=models.CharField(max_length=200,db_index=True)
    slug=models.SlugField(unique=True)
    description=models.TextField()
    genres=models.ManyToManyField(Genre,blank=True)
    languages=models.ManyToManyField(Language,blank=True)
    cast=models.ManyToManyField(CastMember,blank=True)
    trailer_url=models.URLField(blank=True,help_text="YouTube URL; rendered using youtube-nocookie embed")
    age_certificate=models.CharField(max_length=10,default="U")
    duration_minutes=models.PositiveSmallIntegerField(default=120)
    release_date=models.DateField(null=True,blank=True,db_index=True)
    poster=models.ImageField(upload_to="posters/",blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    @property
    def average_rating(self):
        return self.reviews.filter(is_reported=False).aggregate(v=Avg("rating"))["v"] or 0
    def youtube_embed_url(self):
        import re
        m=re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|embed/))([\w-]{11})",self.trailer_url or "")
        return f"https://www.youtube-nocookie.com/embed/{m.group(1)}" if m else ""
    def __str__(self): return self.title
class PosterImage(models.Model):
    movie=models.ForeignKey(Movie,on_delete=models.CASCADE,related_name="posters")
    image=models.ImageField(upload_to="posters/gallery/")
    caption=models.CharField(max_length=120,blank=True)
class Theater(models.Model):
    name=models.CharField(max_length=160)
    city=models.CharField(max_length=100,db_index=True)
    address=models.TextField(blank=True)
    def __str__(self): return f"{self.name}, {self.city}"
class Screen(models.Model):
    theater=models.ForeignKey(Theater,on_delete=models.CASCADE,related_name="screens")
    name=models.CharField(max_length=80)
    def __str__(self): return f"{self.theater} - {self.name}"
class Seat(models.Model):
    screen=models.ForeignKey(Screen,on_delete=models.CASCADE,related_name="seats")
    row=models.CharField(max_length=3)
    number=models.PositiveSmallIntegerField()
    class Meta: unique_together=("screen","row","number")
    def __str__(self): return f"{self.row}{self.number}"
class Show(models.Model):
    movie=models.ForeignKey(Movie,on_delete=models.PROTECT,related_name="shows")
    screen=models.ForeignKey(Screen,on_delete=models.PROTECT,related_name="shows")
    starts_at=models.DateTimeField(db_index=True)
    seat_price=models.DecimalField(max_digits=8,decimal_places=2)
    class Meta: indexes=[models.Index(fields=["starts_at","movie"])]
    def __str__(self): return f"{self.movie} @ {self.starts_at}"
class Booking(models.Model):
    STATUS=[("PENDING","Pending payment"),("CONFIRMED","Confirmed"),("CANCELLED","Cancelled"),("EXPIRED","Expired")]
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    show=models.ForeignKey(Show,on_delete=models.PROTECT)
    booking_id=models.CharField(max_length=24,unique=True)
    status=models.CharField(max_length=12,choices=STATUS,default="PENDING",db_index=True)
    amount=models.DecimalField(max_digits=10,decimal_places=2)
    created_at=models.DateTimeField(auto_now_add=True,db_index=True)
class SeatReservation(models.Model):
    booking=models.ForeignKey(Booking,on_delete=models.CASCADE,related_name="reservations")
    seat=models.ForeignKey(Seat,on_delete=models.PROTECT)
    expires_at=models.DateTimeField(db_index=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["booking","seat"],name="uniq_booking_seat")]
        indexes=[models.Index(fields=["seat","expires_at"])]
class Payment(models.Model):
    STATUS=[("CREATED","Created"),("SUCCESS","Success"),("FAILED","Failed"),("CANCELLED","Cancelled"),("REFUNDED","Refunded")]
    booking=models.ForeignKey(Booking,on_delete=models.PROTECT,related_name="payments")
    provider_order_id=models.CharField(max_length=120,blank=True,db_index=True)
    provider_payment_id=models.CharField(max_length=120,blank=True,unique=True,null=True)
    status=models.CharField(max_length=12,choices=STATUS,default="CREATED",db_index=True)
    amount=models.DecimalField(max_digits=10,decimal_places=2)
    created_at=models.DateTimeField(auto_now_add=True)
class Review(models.Model):
    movie = models.ForeignKey(
        Movie,
        on_delete=models.CASCADE,
        related_name="reviews"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    booking = models.ForeignKey(
        Booking,
        on_delete=models.PROTECT
    )

    rating = models.PositiveSmallIntegerField(
        validators=[
            MinValueValidator(1),
            MaxValueValidator(5)
        ]
    )

    text = models.TextField()
    is_reported = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["movie", "user"],
                name="one_review_per_user_per_movie"
            )
        ]

    def __str__(self):
        return f"{self.movie.title} - {self.user}"

    @property
    def verified_viewer(self):
        return (
            self.booking.user_id == self.user_id
            and self.booking.show.movie_id == self.movie_id
            and self.booking.status == "CONFIRMED"
            and self.booking.show.starts_at <= timezone.now()
        )
class ReviewReport(models.Model):
    review = models.ForeignKey(
        Review,
        on_delete=models.CASCADE,
        related_name="reports"
    )

    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    reason = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["review", "reported_by"],
name="one_report_per_user_per_review"
            )
        ]

    def __str__(self):
        return f"Report for review {self.review_id}"
class MovieView(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    movie=models.ForeignKey(Movie,on_delete=models.CASCADE)
    viewed_at=models.DateTimeField(auto_now_add=True)
