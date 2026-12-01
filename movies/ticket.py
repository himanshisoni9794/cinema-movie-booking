from io import BytesIO
import qrcode
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from .models import SeatReservation
def build_ticket(booking):
    out=BytesIO(); c=canvas.Canvas(out,pagesize=A4); w,h=A4
    show=booking.show
    seats=", ".join(str(x.seat) for x in booking.reservations.select_related("seat"))
    lines=[("MOVIE TICKET",30), (f"Booking: {booking.booking_id}",-35),
      (f"Movie: {show.movie.title}",-30),(f"Theater: {show.screen.theater.name}",-25),
      (f"Screen: {show.screen.name}",-25),(f"Show: {show.starts_at:%d %b %Y, %I:%M %p}",-25),
      (f"Seats: {seats}",-25),(f"Amount: INR {booking.amount}",-25)]
    y=h-70
    for text,dy in lines: c.setFont("Helvetica-Bold" if dy==30 else "Helvetica",16 if dy==30 else 11); c.drawString(55,y,text); y+=dy
    qr=qrcode.make(booking.booking_id); buf=BytesIO(); qr.save(buf,format="PNG"); buf.seek(0)
    from reportlab.lib.utils import ImageReader
    c.drawImage(ImageReader(buf),55, y-120,width=100,height=100)
    c.setFont("Helvetica",8); c.drawString(55,45,"Present this QR code and booking ID at the theater.")
    c.save(); return out.getvalue()
