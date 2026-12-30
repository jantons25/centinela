# 001. El agente propone y una persona decide

**Contexto.** Bloquear una cuenta por error deja a alguien sin su dinero. Además, el agente lee textos que escribe cualquiera, como el concepto de una transferencia, y ahí puede venir un ataque.

**Decisión.** El agente solo tiene herramientas de lectura. Entrega una propuesta y el grafo se detiene (`interrupt`) hasta que alguien firma.

**Por qué no bastaba pedirlo en las instrucciones.** Una instrucción reduce la probabilidad de un ataque exitoso; quitar la herramienta elimina la acción. `tests/test_seguridad.py` supone que el ataque ya convenció al modelo y comprueba que no puede hacer nada.

**Lo que queda.** Un ataque todavía puede producir una propuesta equivocada y convencer a la persona. Por eso el texto del cliente se muestra tal cual y la interfaz avisa cuando intenta dar órdenes.
