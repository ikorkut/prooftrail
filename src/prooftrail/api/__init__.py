"""API Gateway: FastAPI app, upload streaming, Host/Origin guard, error mapping (K-40, K-119)."""

from prooftrail.api.app import create_app
from prooftrail.api.server import main

__all__ = ["create_app", "main"]
