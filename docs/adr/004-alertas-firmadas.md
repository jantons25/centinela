# 004. Las alertas de otros sistemas llegan firmadas

**Estado:** aceptada, 30-dic-2026

## Contexto

quipu-ledger necesita que el agente investigue sus transferencias sospechosas y le devuelva un veredicto. Cualquiera en internet puede llamar a esa ruta, y una alerta falsa gasta dinero en modelo.

## Decisión

- Cada pedido lleva `X-Centinela-Firma`: HMAC-SHA256 del momento, el método, la ruta y el cuerpo. Vence a los cinco minutos y no sirve para otra ruta. Sin `CENTINELA_SECRETO`, las rutas no existen.
- El identificador del caso hace de clave de idempotencia: repetir la alerta devuelve la misma investigación, sin gastar de nuevo.
- Lo recibido **no** aparece en la lista pública de casos. Solo lo lee quien tiene el secreto.
- Quien envía consulta el veredicto; centinela no lo llama de vuelta. Así funciona aunque el otro sistema esté apagado o detrás de un cortafuegos.
- El agente trata los textos recibidos como datos, igual que los propios. La decisión final sigue siendo de una persona.

## Consecuencias

- Los dos relojes deben estar sincronizados.
- Las alertas comparten los límites diarios de gasto. Al alcanzarlos se responde 429 y quien envía reintenta.
- Supone un solo servidor, como el resto de centinela.
