# Radar de aviones

[English](README.md)

Junta lo que oyen varias antenas ADS-B en un solo radar en directo para una página web. Python sin dependencias y una página sin librerías.

Es una versión limpia y simplificada de lo que hay detrás del radar de [daniporras.es](https://daniporras.es/#antena).

![Radar con 18 aviones inventados, el más lejano y el más alto](images/radar-es.png)

## Probarlo sin antena

Hace falta Python 3.9 o posterior. No hay que instalar nada:

```bash
python3 radar.py --demo
```

Abre <http://127.0.0.1:7120/>. Los aviones son inventados.

## El problema

Los aviones emiten su posición por radio, y un receptor USB barato con [dump1090](https://github.com/flightaware/dump1090) puede leerla. Tengo dos receptores en el mismo pueblo, pero mi web leía solo uno. Al compararlos en el mismo momento, ese tenía 8 aviones con posición y el otro, 23.

Había un segundo fallo. La lista se recortaba a los 10 aviones más cercanos *antes* de buscar el más lejano y el más alto, así que los dos datos podían estar mal.

## Cómo funciona

```mermaid
flowchart LR
    A[Receptor 1] --> J["radar.py"]
    B[Receptor 2] --> R["relay.py"]
    R --> J
    J --> D[(Récords del día)]
    J --> F["aircraft.json"]
    F --> P[Página web]
```

Cada 5 segundos `radar.py` pregunta a todos los receptores a la vez, junta las respuestas y publica un resumen. `relay.py` solo hace falta cuando la máquina que los junta no llega a uno de los receptores.

## Decisiones

**Una entrada por avión.** Cada avión tiene su propia dirección ICAO. Si lo oyen dos receptores, gana la posición más reciente, y si falta el indicativo se toma del otro.

**Una antena puede fallar.** El radar sigue con las demás. Si no responde ninguna, devuelve un error en vez de enseñar datos viejos como si fueran en directo.

**No todo lo que se oye se debe publicar.** Las posiciones se redondean a una décima de grado, y los aviones con un código de emergencia no salen, aunque lo haya oído un solo receptor.

**Los totales usan todos los aviones.** El radar dibuja los 25 más cercanos, pero la cuenta, el más lejano y el más alto los miran todos.

**Un nombre nunca se aleja de su punto.** Si no cabe al lado, sale solo el punto.

**Las unidades dependen de quien lee.** La página usa metros en español y pies en inglés.

## Usarlo con tus receptores

```bash
RADAR_SOURCES="http://receptor-uno.lan:8080/data/aircraft.json http://receptor-dos.lan:8080/data/aircraft.json" \
RADAR_HOME="40.4,-3.7" python3 radar.py
```

`RADAR_HOME` es el centro del radar y **se publica con los datos**: redondéalo para que no señale tu casa. La dirección de `aircraft.json` cambia según la versión de dump1090.

De serie solo escucha en tu propia máquina. Para ponerlo en internet, coloca un servidor web delante. Hay un ejemplo de [unidad de systemd](examples/radar.service) y el [reenvío](examples/relay.py).

## Pruebas

```bash
python3 -m unittest discover -s tests
```

## Qué mejoraría

- Dibujar el recorrido de cada avión, no solo dónde está ahora.
- Apuntar hasta dónde oye cada antena en cada dirección, para saber qué la tapa.

## Autor

Daniel Porras · [GitHub](https://github.com/daniporras) · [LinkedIn](https://www.linkedin.com/in/daniporras)
