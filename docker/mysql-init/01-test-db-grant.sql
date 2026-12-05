-- Let the app user create and drop the Django test database (python manage.py test).
GRANT ALL PRIVILEGES ON `test_bright_current`.* TO 'bc_app'@'%';
FLUSH PRIVILEGES;
