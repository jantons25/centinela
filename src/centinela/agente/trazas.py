"""Trazas OpenTelemetry. Langfuse, Jaeger o Grafana las reciben sin cambiar código:

    OTEL_EXPORTER_OTLP_ENDPOINT  a dónde se envían; sin esta variable no se envía nada
    OTEL_EXPORTER_OTLP_HEADERS   credenciales del destino

Llevan nombres, tiempos, tokens y costo. No llevan el contenido de los mensajes.
"""

import os

from opentelemetry import trace

trazador = trace.get_tracer("centinela")


def activar() -> bool:
    if not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return False
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    proveedor = TracerProvider(resource=Resource.create({"service.name": "centinela"}))
    proveedor.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(proveedor)
    return True
