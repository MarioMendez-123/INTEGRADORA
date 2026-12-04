# Prueba de ruedas en el aire, sin brújula
decir("Prueba de ruedas")
adelante(0.30)          # las dos adelante, 30 cm a 0.10 m/s (unos 3 s)
esperar(1)
atras(0.30)             # avisa, espera 2 s, y las dos atrás 30 cm
esperar(1)
girar_ruedas(90)        # izquierda: rueda derecha adelante, izquierda atrás (unos 3 s)
esperar(1)
girar_ruedas(-90)       # derecha: rueda izquierda adelante, derecha atrás
esperar(1)
ruedas(0.05, 0.10, 2)   # 2 s: las dos adelante, la derecha al doble que la izquierda
decir("terminé")
