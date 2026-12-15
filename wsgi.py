"""Initialize the database once before Gunicorn starts its workers."""

from app import app, wait_for_database

wait_for_database()
