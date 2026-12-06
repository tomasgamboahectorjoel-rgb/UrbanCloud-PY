"""Lectura privada sin rutas proporcionadas por el cliente."""

from pathlib import Path


class Local:
    def __init__(self, raiz: str):
        self.raiz = Path(raiz).resolve()

    def leer(self, clave: str) -> bytes:
        ruta = (self.raiz / clave).resolve()
        if not ruta.is_relative_to(self.raiz):
            raise ValueError("Ruta no válida")
        return ruta.read_bytes()


class S3:
    def __init__(self, bucket: str, endpoint: str):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        self.cliente = boto3.client(
            "s3", endpoint_url=endpoint or None,
            config=Config(s3={"addressing_style": "path"}),
        )

    def leer(self, clave: str) -> bytes:
        return self.cliente.get_object(Bucket=self.bucket, Key=clave)["Body"].read()
