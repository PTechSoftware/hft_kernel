# 04 — Heap del kernel

## Objetivo

Memoria dinámica dentro del kernel: poder usar `Box`, `Vec`, `String`, `Arc` y
`BTreeMap`. Es el punto de inflexión del proyecto, porque casi todas las
estructuras de las etapas siguientes (lista de tareas, colas de paquetes, tabla
de dispositivos) son dinámicas.

## Conceptos

- **Crate `alloc`**: la parte de la biblioteca estándar que solo necesita un
  asignador, sin sistema operativo. Se habilita en `no_std` definiendo un
  `#[global_allocator]`.
- **Trait `GlobalAlloc`**: dos métodos, `alloc(layout)` y `dealloc(ptr, layout)`.
  `Layout` trae tamaño y alineación.
- **Fragmentación**: después de muchas asignaciones y liberaciones de tamaños
  distintos puede haber memoria libre suficiente en total, pero repartida en
  huecos demasiado chicos.
- **Diseños de asignador**:

| Diseño | Asignar | Liberar | Comentario |
|---|---|---|---|
| Bump | O(1) | No libera (solo todo junto) | Para empezar y para arenas |
| Lista enlazada de huecos | O(n) | O(n) con fusión | Flexible, lento, fragmenta |
| Bloques de tamaño fijo | O(1) | O(1) | Una lista libre por clase de tamaño |
| Slab | O(1) | O(1) | Cachés por tipo de objeto, como en Linux |

## Pasos

1. **Compilar `alloc`**: en [.cargo/config.toml](../.cargo/config.toml), agregar
   `"alloc"` a `build-std`. En `main.rs`, `extern crate alloc;`.

2. **Reservar la región del heap**: elegir `HEAP_START` y `HEAP_SIZE` (por
   ejemplo 1 MiB para empezar) según el mapa de la etapa 03, y mapear cada página
   a un frame nuevo con `PRESENT | WRITABLE`.

3. **Primer asignador: usar un crate** (`linked_list_allocator`) para confirmar
   que la infraestructura funciona antes de escribir el tuyo:

   ```rust
   #[global_allocator]
   static ALLOCATOR: LockedHeap = LockedHeap::empty();
   // después de mapear: unsafe { ALLOCATOR.lock().init(HEAP_START, HEAP_SIZE) }
   ```

4. **Escribir los tuyos**, en este orden: bump → lista enlazada → bloques de
   tamaño fijo, usando la lista enlazada como respaldo para tamaños grandes. Los
   tests del paso siguiente te sirven para los tres.

5. **Heap que crece**: cuando se agota, mapear más páginas en vez de devolver
   nulo. Recién ahí importa que el asignador de frames pueda liberar.

6. **Asignación desde interrupciones**: decidir la política. Lo más sano es
   prohibirla: un handler nunca asigna. Si el asignador usa un spinlock y un
   handler asigna mientras el código interrumpido tiene el lock, hay deadlock
   (el mismo problema que `print!` en la etapa 01).

## Cómo probarlo

Tests de integración:

- `Box::new(41)` y leer el valor.
- Un `Vec` con mil elementos y verificar la suma.
- Bucle que crea y destruye `Box` más veces que el tamaño del heap: detecta
  asignadores que no reutilizan memoria.
- Un `Box` de vida larga creado al principio y liberado al final del bucle
  anterior: detecta el caso que el bump no resuelve.

## Errores típicos

- Ignorar la alineación del `Layout`: funciona con `u8` y corrompe con `u64` o
  con estructuras alineadas a 64 bytes.
- En la lista enlazada, no fusionar huecos vecinos al liberar: el heap se
  fragmenta hasta no poder servir pedidos grandes.
- Un hueco demasiado chico para guardar su propio nodo de lista: hay que imponer
  un tamaño mínimo de bloque.
- Inicializar el asignador antes de mapear las páginas: page fault en la primera
  asignación.

## Listo cuando

- [ ] `Box`, `Vec` y `String` funcionan en el kernel.
- [ ] Hay al menos un asignador propio que pasa los cuatro tests.
- [ ] Está decidida y documentada la política de asignación en interrupciones.
