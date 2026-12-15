# Análisis táctico de Fútbol 7

Lenguaje para describir cómo un equipo de Fútbol 7 ocupa el espacio durante un partido grabado. Las definiciones van en español; entre paréntesis, el identificador que se usa en el código y en los datos.

## Language

**Cancha** (`pitch`):
El rectángulo de juego, en metros, con origen en su centro. El eje X recorre siempre el largo y el eje Y el ancho, sin importar dónde esté la cámara.
_Avoid_: Campo, field

**Track** (`track`):
Un tramo continuo de observación de una misma persona en el video. Termina cuando se la pierde de vista, por lo que una persona puede tener muchos tracks en un partido.
_Avoid_: Jugador, trayectoria

**Jugador** (`player`):
Una persona que participa del partido, con identidad propia más allá de los tracks con que se la observó.
_Avoid_: Track, ID

**Equipo propio** (`own`):
El equipo del usuario, cuya ocupación del espacio se quiere entender.
_Avoid_: Local, home

**Rival** (`opponent`):
El equipo que enfrenta al equipo propio en un partido.
_Avoid_: Visitante, away

**Bloque** (`block`):
El rectángulo alineado con los ejes de la cancha que contiene a los 6 jugadores de campo de un equipo, sin el arquero. Su largo y su ancho en metros son la medida de cuán compacto está el equipo.
_Avoid_: Compactación, formación

**Posesión** (`possession`):
Quién tiene la pelota en un momento del partido: el equipo propio, el rival o nadie con claridad (en disputa).
_Avoid_: Control, dominio

**Sin dato** (`no_data`):
Un instante en que falta la posición de al menos un jugador de campo del equipo medido, por lo que no se calcula su bloque.
_Avoid_: Cero, error

**Lente** (`lens`):
La deformación propia de la cámara con que se graba. Es la misma en todas las grabaciones hechas con esa cámara y ese modo de video.
_Avoid_: Perfil de cámara

**Calibración** (`calibration`):
La correspondencia entre la imagen y la cancha para una grabación en particular. Deja de valer si la cámara se mueve.
_Avoid_: Perfil de cámara, homografía

**Zona confiable** (`reliable_zone`):
La parte de la cancha lo bastante cercana a la cámara como para que las posiciones sirvan para medir. Un bloque cuyo borde lo define un jugador fuera de ella es poco confiable.
_Avoid_: Zona visible

**Corrección** (`correction`):
Un cambio hecho a mano por el usuario sobre lo que el sistema interpretó, como el equipo de un track o quién es el arquero. Nunca altera lo observado.
_Avoid_: Edición, ajuste
