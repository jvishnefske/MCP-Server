"""WSGI entry point: ``gunicorn run:app`` and ``flask --app run`` both load this module."""
from mcp import cli, create_app, db
from mcp.users.models import User

app = create_app()
cli.register(app)


@app.shell_context_processor
def make_shell_context():
    return {"db": db, "User": User}
