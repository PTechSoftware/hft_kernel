# 02 — Memoria física

## Objetivo

Saber qué RAM existe y poder pedir y devolver *frames* (bloques físicos de 4 KiB).
Es el nivel más bajo de la gestión de memoria: la paginación y el heap piden
frames acá.

## Conceptos

- **Frame vs. página**: un *frame* es un bloque de memoria física; una *página*
  es un bloque de memoria virtual. La paginación (etapa 03) asocia páginas a frames.
- **Mapa de memoria**: el firmware informa qué rangos físicos son RAM utilizable
  y cuáles están reservados (firmware, dispositivos, tablas ACPI, el propio kernel).
  El bootloader lo entrega en `boot_info.memory_map`. Nunca hay que asumir que la
  memoria es contigua ni que empieza en cero.
- **Asignador de frames**: la estructura que recuerda qué frames están libres.
  Las variantes clásicas, de menor a mayor complejidad:

| Asignador | Idea | Libera | Uso |
|---|---|---|---|
| Bump | Un contador que avanza | No | Arranque |
| Bitmap | Un bit por frame | Sí | Simple, búsqueda lineal |
| Lista libre | Cada frame libre guarda el puntero al siguiente | Sí | Asignar y liberar en O(1) |
| Buddy | Bloques de tamaño 2ⁿ que se parten y se fusionan | Sí | Bloques contiguos grandes (huge pages, DMA) |

## Pasos

1. **Imprimir el mapa de memoria** al arrancar. Recorrer `boot_info.memory_map`,
   mostrar inicio, fin y tipo de cada región y el total utilizable. Es la mejor
   forma de entender qué te da el hardware.
2. **Asignador bump** que implemente el trait `FrameAllocator<Size4KiB>` del crate
   `x86_64`: filtra las regiones `Usable`, las divide en pasos de 4096 y entrega
   el frame siguiente. No libera. Alcanza para las etapas 03 y 04.
3. **Asignador con liberación**, cuando el bump quede chico (al crear y destruir
   tareas en la etapa 07). Recomendación: bitmap primero por lo fácil de depurar;
   buddy después, cuando necesites bloques contiguos.
   - El bitmap necesita memoria para sí mismo: reservar los primeros frames
     utilizables para guardarlo y marcarlos como ocupados.
   - Implementar también `FrameDeallocator`.
4. **Estadísticas**: frames totales, libres y usados, y un comando `mem` en la shell.

## Cómo probarlo

- La suma de las regiones utilizables coincide con el `-m` de QEMU (128 MiB por
  defecto, menos lo reservado). Probar con `-m 512M` y ver que cambia.
- Test: pedir N frames, comprobar que son todos distintos, que están alineados a
  4 KiB y que caen dentro de una región utilizable.
- Test con liberación: pedir, liberar, volver a pedir, y verificar que el
  contador de libres vuelve al valor inicial.

## Errores típicos

- Entregar un frame que ya usa el kernel o el bootloader. Las regiones que el
  bootloader marca como `Usable` ya excluyen el kernel y las tablas de páginas
  iniciales; respetar los tipos y no "adivinar" memoria.
- Usar el primer megabyte: contiene estructuras del BIOS y más adelante vas a
  necesitar un frame por debajo de 1 MiB para arrancar los otros núcleos
  (etapa 10). Conviene dejarlo fuera del asignador general.
- El asignador bump de la serie *Writing an OS in Rust* recalcula el iterador en
  cada llamada, con costo O(n). Sirve para aprender, no para quedarse.
- Para acceder a un frame recién asignado necesitás una dirección virtual que lo
  apunte. Eso es justamente la etapa 03; hasta entonces, el asignador solo maneja
  números.

## Listo cuando

- [ ] El kernel imprime el mapa de memoria.
- [ ] Hay un `FrameAllocator` global que entrega frames válidos.
- [ ] (Puede esperar a la etapa 07) Se pueden liberar frames.
