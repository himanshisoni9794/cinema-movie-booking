# Cinema Booking Django Project

## Run locally
1. Python 3.11+ recommended: `python -m venv .venv`
2. Activate the environment and run `pip install -r requirements.txt`
3. Copy `.env.example` to `.env`; export its variables (or load with python-dotenv).
4. `python manage.py makemigrations movies && python manage.py migrate`
5. `python manage.py createsuperuser`
6. `python manage.py runserver`
7. Open `/admin/` to create genres, languages, cast, movies, theaters, screens, seats and shows.

## Payments / background email
Set Razorpay TEST credentials and webhook secret. Configure Razorpay webhook URL `/payments/webhook/` for `payment.captured`.
For asynchronous mail, configure Django email settings in `cinema/settings.py`, start Redis, then run:
`celery -A cinema worker -l info`
Set `CELERY_TASK_ALWAYS_EAGER=0`. Default eager mode keeps development usable without Redis.
Set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, and `DEFAULT_FROM_EMAIL` in settings/environment.

## Admin access
Create your own administrator using `python manage.py createsuperuser`. Do not share a hard-coded username/password in a report. Submit credentials through your institute's approved private channel; change the password after evaluation.

## Important engineering notes / before production
- Reservation code uses `transaction.atomic`, row locks and uniqueness constraints. PostgreSQL is strongly recommended; SQLite does not provide equivalent row-level locking under concurrency. Configure PostgreSQL and test simultaneous requests before deployment.
- Add database-level uniqueness for active show-seat occupancy (recommended separate ShowSeatClaim table with unique(show, seat)); current reservation checks are transactional but a database constraint is needed for hard guarantees across all database engines. On PostgreSQL, implement that constraint/claim table before production.
- Add CSRF tokens to frontend AJAX requests. The Razorpay signature is verified server-side and webhook HMAC is verified. Configure webhook secret separately from API secret.
- For production, use HTTPS, secure cookies, environment-managed secrets, rate limiting, structured logging, monitoring, backups, and privacy/retention policies.
- Ticket download endpoint, refund execution, cancellation policy, full seat-map UI/live WebSocket updates, pagination UI, and richer analytics (occupancy, peak hours, growth, refund reports) are extension tasks; this submission scaffold includes the core data model and extension points but is not a certified production booking platform.
- Add tests for concurrency, payment replay/idempotency, expiry, permissions and webhook signatures before accepting real payments.
