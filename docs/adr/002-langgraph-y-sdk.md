# 002. LangGraph para el recorrido, SDK de Anthropic para el modelo

**Contexto.** Hacen falta pausa, reanudación tras un corte y un historial que se pueda auditar.

**Decisión.** LangGraph guarda el estado en PostgreSQL después de cada paso. Dentro del nodo se llama a Claude con el SDK oficial, no con `langchain-anthropic`.

**Por qué.** Los modelos actuales rechazan parámetros que antes eran normales (`temperature`, forzar una herramienta) y exigen devolver intactos los bloques de pensamiento. Con el SDK se ve y se prueba exactamente qué se envía (`tests/test_modelo.py`).

**Consecuencias.**
- El modelo no está obligado a entregar el veredicto. Si no lo hace, se le pide dos veces más y luego el caso pasa a una persona.
- No se usa el modelo de respaldo que ofrece la API: mezclaría dos modelos en una misma medición. Una negativa se trata como «sin propuesta».
- Se guarda con `durability="sync"`. El valor por defecto guarda en segundo plano, y un corte en ese instante repetiría una llamada ya pagada (`test_lo_pagado_se_guarda_antes_de_seguir`).
- La reanudación al arrancar supone un solo servidor. Con varios haría falta un cerrojo por investigación.
