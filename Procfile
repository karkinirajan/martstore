release: python manage.py migrate --noinput && python manage.py seed_plans
web: gunicorn martsummit.wsgi:application --log-file -
