"""Compatibility entry point for the face-authentication service."""

import os

from face_auth_service import app, load_primitive_faces


if __name__ == "__main__":
    load_primitive_faces()
    print("خادم التشفير والتعرف على الوجه يعمل...")
    app.run(
        host=os.getenv("PARLIAMENT_BIND_HOST", "127.0.0.1"),
        port=int(os.getenv("PARLIAMENT_PORT", "5000")),
        debug=False,
    )
