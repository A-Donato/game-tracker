# Un programa de escritorio que ejecuta el extractor como comando

El usuario usa un único programa de Windows (`.exe`, Rust + Tauri), que ejecuta el extractor de Python como un proceso aparte y lee los archivos que genera. Python y sus dependencias se instalan por separado, una vez por PC, porque el único usuario es el autor. El extractor es siempre un comando que funciona por sí solo: así se puede usar desde la terminal o desde una skill de Claude Code antes de que exista la ventana, sin duplicar lógica.

## Considered Options

- **Empaquetar Python con el programa:** se instalaría en otra PC sin preparar nada, pero suma varios GB y es delicado de armar con la GPU. Se puede adoptar más adelante sin cambiar los archivos ni el visor.
- **Todo en Rust:** un programa más liviano y sin Python, pero obliga a reescribir el extractor antes de saber si funciona.
- **Solo una skill, sin programa:** sirve para procesar, pero no reemplaza al tablero 2D sincronizado con el video.

## Consequences

- El comando tiene que informar su avance y sus errores de forma que los pueda leer otro programa, y terminar con un código de error si falla.
- Si el extractor falla o se queda sin memoria de video, la ventana sigue abierta.
- La skill es opcional. Claude Code necesita internet, pero el procesamiento sigue siendo local y nada del sistema depende de ella.
- Los datos de cada partido viven en su propia carpeta, fuera del repo.
