import logging
import os

from flask import Flask

from .config import Config


def create_app(config=None):
    """Application factory. `config` is an optional dict that overrides Config (used by tests)."""
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)
    logging.basicConfig(level=logging.DEBUG if app.config["DEBUG"] else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    os.makedirs(os.path.dirname(os.path.abspath(app.config["DB_PATH"])), exist_ok=True)

    from . import db
    db.init_app(app)
    from .routes import bp
    app.register_blueprint(bp)
    return app
