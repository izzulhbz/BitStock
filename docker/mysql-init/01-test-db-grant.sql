-- Let the app user create and drop the Django test database (python manage.py test).
GRANT ALL PRIVILEGES ON `test_bitstock`.* TO 'bitstock_app'@'%';
FLUSH PRIVILEGES;
