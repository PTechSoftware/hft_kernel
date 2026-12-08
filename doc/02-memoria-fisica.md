# 02 — Memoria física

> **Prerrequisitos:** lección [01](01-base-debug-y-tests.md) (necesitás `BootInfo`
> y tests) · **Archivos que vas a tocar:** [memory/mod.rs](../src/memory/mod.rs),
> `src/memory/frame.rs` (nuevo), [main.rs](../src/main.rs), [shell.rs](../src/shell.rs) ·
> **Dificultad:** ★★☆

## Objetivos de aprendizaje

Al terminar vas a poder:

- Leer e interpretar el mapa de memoria que entrega el firmware a través del
  bootloader, y explicar por qué la RAM no es un bloque contiguo.
- Explicar la diferencia entre frame (físico) y página (virtual).
- Implementar y comparar cuatro asignadores de frames: bump, bitmap, pila/lista
  libre y buddy, con su costo en tiempo y en memoria.
- Implementar los traits `FrameAllocator` y `FrameDeallocator` del crate `x86_64`.
- Escribir tests que detecten frames duplicados, desalineados o fuera de rango.

## Lectura previa

1. **OSTEP**, capítulo *Free-Space Management* (cap. 17). Aunque habla del heap,
   es la mejor introducción a listas libres, división y fusión de bloques, y al
   buddy allocator. Leerlo entero.
2. **Oppermann, *Writing an OS in Rust***, post *Paging Implementation*, sección
   *Allocating Frames*. Muestra el asignador bump sobre el mismo `BootInfo` que
   vas a usar.
3. **Mel Gorman, *Understanding the Linux Virtual Memory Manager***, capítulo
   *Physical Page Allocation*. Cómo resuelve Linux el mismo problema con el
   buddy allocator; leer la descripción del algoritmo, no el código.
4. **OSDev Wiki**, *Detecting Memory (x86)* y *Memory Map (x86)*. Para entender
   de dónde sale el mapa y qué hay en el primer megabyte.

## Teoría

### Frame vs. página

```
 espacio virtual                         memoria física
 ┌──────────────┐                        ┌──────────────┐
 │ página 0x1000│ ──┐                    │ frame 0x0000 │
 ├──────────────┤   │    tablas de       ├──────────────┤
 │ página 0x2000│   └──► páginas ──────► │ frame 0x7000 │
 ├──────────────┤        (lección 03)    ├──────────────┤
 │      ...     │                        │      ...     │
```

Un **frame** es un bloque de 4 KiB de RAM física, alineado a 4 KiB: su dirección
tiene los 12 bits bajos en cero, y se identifica por su número
(`dirección >> 12`). Una **página** es lo mismo en el espacio virtual. Esta
lección trata solo con frames: números que representan memoria real. Todavía no
podés *escribir* en un frame cualquiera, porque para eso necesitás una dirección
virtual que lo apunte (lección 03).

### De dónde sale el mapa de memoria

La RAM física no empieza en cero ni es continua. En un PC típico:

| Rango físico | Contenido |
|---|---|
| `0x0000_0000`–`0x0000_03FF` | Tabla de vectores del modo real (IVT) |
| `0x0000_0400`–`0x0000_04FF` | BIOS Data Area (BDA) |
| `0x0000_0500`–`0x0007_FFFF` | Utilizable en general (ahí cargó el bootloader) |
| `0x0008_0000`–`0x0009_FFFF` | Típicamente EBDA (tamaño variable) |
| `0x000A_0000`–`0x000B_FFFF` | Memoria de video (incluye `0xB8000`, el VGA de texto) |
| `0x000C_0000`–`0x000F_FFFF` | ROMs de opción y BIOS |
| `0x0010_0000`–… | RAM extendida, con huecos |
| debajo de 4 GiB | "Agujero PCI": MMIO de dispositivos, I/O APIC (`0xFEC0_0000`), LAPIC (`0xFEE0_0000`) |
| encima de 4 GiB | El resto de la RAM, si hay más que lo que entra debajo del agujero |

El firmware describe esto. Con BIOS, la interfaz es `int 0x15, eax = 0xE820`,
que devuelve entradas (base, longitud, tipo) con tipos 1 (utilizable),
2 (reservado), 3 (ACPI reclamable), 4 (ACPI NVS) y 5 (memoria defectuosa). Con
UEFI es `GetMemoryMap()`. El bootloader 0.9 hace la llamada E820, le agrega lo
que él mismo ocupó, y te lo entrega en `boot_info.memory_map` como una lista de
`MemoryRegion { range: FrameRange, region_type: MemoryRegionType }`.

Tipos de `bootloader` 0.9 que vas a ver:

| `MemoryRegionType` | Qué es | ¿Usar? |
|---|---|---|
| `Usable` | RAM libre | Sí |
| `InUse` | Usado, sin categoría más específica | No |
| `Reserved` | Reservado por el firmware | No |
| `AcpiReclaimable` | Tablas ACPI; reutilizable después de leerlas | Después de la lección 05 |
| `AcpiNvs` | Firmware lo necesita siempre | Nunca |
| `BadMemory` | RAM defectuosa | Nunca |
| `Kernel`, `KernelStack` | Tu código y tu pila | No |
| `PageTable` | Tablas de páginas que armó el bootloader | No |
| `Bootloader`, `BootInfo`, `Package` | Datos del bootloader | No (o con mucho cuidado) |
| `FrameZero` | El frame en `0x0` | No |

### El trait `FrameAllocator`

El crate `x86_64` define el contrato:

```rust
pub unsafe trait FrameAllocator<S: PageSize> {
    fn allocate_frame(&mut self) -> Option<PhysFrame<S>>;
}

pub trait FrameDeallocator<S: PageSize> {
    unsafe fn deallocate_frame(&mut self, frame: PhysFrame<S>);
}
```

`FrameAllocator` es un `unsafe trait` porque quien lo implementa promete algo que
el compilador no puede verificar: **nunca entregar un frame que ya está en uso**.
Si lo rompés, dos estructuras van a escribir la misma memoria física y el error
aparece lejísimos de la causa. `deallocate_frame` es `unsafe` por el contrato
inverso: quien llama promete que nadie más usa ese frame.

### Los asignadores y su costo

Sea *N* la cantidad de frames (128 MiB → 32 768 frames; 64 GiB → ~16,7 millones).

| Asignador | Asignar | Liberar | Memoria extra | Contiguos | Comentario |
|---|---|---|---|---|---|
| Bump | O(1) | — | O(1) | Sí, por accidente | Solo arranque |
| Bitmap | O(N/64) peor caso | O(1) | N bits | Búsqueda lineal | Fácil de depurar |
| Pila de frames libres | O(1) | O(1) | 8 B por frame libre | No | Simple y rápida |
| Lista libre intrusiva | O(1) | O(1) | O(1) | No | Necesita acceso virtual al frame |
| Buddy | O(log N) | O(log N) | ~N bits | Sí, en potencias de 2 | Estándar (Linux) |

#### Bump

Un cursor que recorre las regiones `Usable` y entrega el frame siguiente. No
libera. La versión de *Writing an OS in Rust* reconstruye el iterador en cada
llamada y salta `next` elementos: cada asignación es O(n) y el total es
O(n²). Guardar el estado (región actual, siguiente frame dentro de la región)
lo hace O(1).

#### Bitmap

Un bit por frame: 0 libre, 1 usado. Para 128 MiB son 32 768 bits = 4 KiB: un
solo frame. Para 64 GiB son 2 MiB.

```
 palabra u64 #0: 1111111111111111111111111111111111111111111111111111111111110111
                                                                             ^
                                          primer bit libre = trailing_zeros(!w) = 3
```

Buscar de a 64 bits con `(!palabra).trailing_zeros()` (una sola instrucción
`tzcnt`/`bsf`) hace que la búsqueda lineal sea rápida en la práctica. Con una
pista `siguiente_libre` (búsqueda *next-fit*) se evita volver a recorrer la zona
llena del principio.

¿Dónde guardás el bitmap si todavía no tenés heap? En los primeros frames de la
primera región utilizable que sea lo bastante grande, que se marcan como usados
en el propio bitmap. Pero para escribirlos necesitás acceso virtual: el
bootloader 0.9 mapea la memoria física solo con el feature
`map_physical_memory` (lección 03). Alternativa para esta lección: un bitmap
estático en `.bss` dimensionado para un máximo (por ejemplo 4 GiB → 128 KiB).

#### Pila de frames libres y lista intrusiva

La pila es un arreglo de números de frame: liberar es `push`, asignar es `pop`.
La lista intrusiva guarda el puntero al siguiente frame libre **dentro del
propio frame libre**: no gasta memoria extra, pero hace falta escribir en el
frame (otra vez: acceso virtual). Ambas pierden la contigüidad: dos `pop`
seguidos devuelven frames sin relación entre sí.

#### Buddy allocator

Mantiene una lista libre por **orden** *k*, donde un bloque de orden *k* tiene
2ᵏ frames contiguos y está alineado a 2ᵏ frames. Linux usa órdenes 0 a 10
(4 KiB a 4 MiB).

```
 orden 3 │                    bloque de 8 frames                         │
 orden 2 │          4             │              4 (buddy)               │
 orden 1 │    2     │  2 (buddy)  │
 orden 0 │ 1 │ 1 ◄─ pedido
```

- **Asignar orden k**: tomar un bloque de la lista de orden k; si está vacía,
  tomar uno de orden k+1, partirlo en dos "compañeros" (*buddies*), devolver
  uno y poner el otro en la lista k. Recursivo hacia arriba.
- **Liberar**: el compañero de un bloque se calcula con un XOR:
  `buddy = número_de_frame ^ (1 << k)`. Si el compañero también está libre y es
  del mismo orden, se sacan ambos y se fusionan en uno de orden k+1; se repite.
- **Costo**: O(órdenes) = O(log N). **Fragmentación interna**: pedir 5 frames
  entrega 8.

Es el que vas a querer cuando necesites bloques contiguos: páginas de 2 MiB
(orden 9), buffers de DMA (lección 12), pilas grandes.

### Concurrencia

El asignador es un dato global mutable. Por ahora va detrás de un
`spin::Mutex`. Regla para todo el proyecto: **los handlers de interrupción no
piden frames**. Si alguna vez hace falta, tomar el lock con interrupciones
deshabilitadas (lección 01, paso 3).

## Práctica guiada

### Paso 1. Imprimir el mapa de memoria

```rust
use bootloader::bootinfo::{MemoryMap, MemoryRegionType};

pub fn print_memory_map(map: &MemoryMap) {
    let mut usable = 0u64;
    for r in map.iter() {
        let (start, end) = (r.range.start_addr(), r.range.end_addr());
        serial_println!("{:#012x}-{:#012x} {:>8} KiB {:?}",
            start, end, (end - start) / 1024, r.region_type);
        if r.region_type == MemoryRegionType::Usable { usable += end - start; }
    }
    serial_println!("Utilizable: {} MiB", usable / (1024 * 1024));
}
```

Antes de seguir, anotá qué regiones aparecen y explicá cada una con la tabla de
la teoría. Es la mejor forma de entender qué te da el hardware.

### Paso 2. Asignador bump con estado

```rust
pub struct BumpFrameAllocator {
    map: &'static MemoryMap,
    region: usize,      // índice de la región actual
    next: u64,          // dirección física del siguiente frame candidato
}

unsafe impl FrameAllocator<Size4KiB> for BumpFrameAllocator {
    fn allocate_frame(&mut self) -> Option<PhysFrame> {
        while self.region < self.map.len() {
            let r = &self.map[self.region];
            let start = r.range.start_addr().max(MIN_ADDR);   // MIN_ADDR = 1 MiB
            if r.region_type == MemoryRegionType::Usable {
                self.next = self.next.max(start);
                if self.next + 4096 <= r.range.end_addr() {
                    let f = PhysFrame::containing_address(PhysAddr::new(self.next));
                    self.next += 4096;
                    return Some(f);
                }
            }
            self.region += 1;
        }
        None
    }
}
```

`MIN_ADDR = 0x10_0000` deja afuera el primer megabyte (ver errores típicos).
Alcanza para las lecciones 03 y 04.

### Paso 3. Asignador bitmap con liberación

Cuando el bump quede chico (al crear y destruir tareas en la lección 07):

```rust
pub struct BitmapFrameAllocator {
    bits: &'static mut [u64],   // 1 = usado
    total: usize,               // frames cubiertos
    free: usize,
    hint: usize,                // palabra donde empezar a buscar
}

impl BitmapFrameAllocator {
    fn find_free(&mut self) -> Option<usize> {
        let words = self.bits.len();
        for i in 0..words {
            let w = (self.hint + i) % words;
            if self.bits[w] != u64::MAX {
                let bit = (!self.bits[w]).trailing_zeros() as usize;
                let frame = w * 64 + bit;
                if frame < self.total {
                    self.bits[w] |= 1 << bit;
                    self.hint = w;
                    return Some(frame);
                }
            }
        }
        None
    }
}
```

Inicialización:

1. Marcar **todo** como usado.
2. Recorrer las regiones `Usable` (desde 1 MiB) y marcar como libres sus frames.
3. Marcar como usados los frames que ocupa el propio bitmap.
4. Marcar como usados los frames que ya entregó el bump, si lo usaste antes.

Implementar `FrameDeallocator` limpiando el bit, y con un `debug_assert!` que el
bit estaba en 1: detecta liberaciones dobles.

### Paso 4. Buddy (cuando necesites contigüidad)

Recomendación: no lo hagas todavía. Hacé el bitmap primero, por lo fácil de
depurar (podés imprimir el bitmap y verlo). El buddy entra cuando aparezcan
pedidos contiguos: páginas grandes (lección 03, paso 8) o DMA (lección 12).
Esqueleto:

```rust
const MAX_ORDER: usize = 11;              // órdenes 0..=10
struct Buddy {
    free_lists: [FreeList; MAX_ORDER],    // listas intrusivas
    // un bit por par de compañeros alcanza para saber si fusionar
}
fn buddy_of(frame: usize, order: usize) -> usize { frame ^ (1 << order) }
```

### Paso 5. API global y estadísticas

```rust
pub static FRAMES: Mutex<Option<BitmapFrameAllocator>> = Mutex::new(None);

pub fn alloc_frame() -> Option<PhysFrame> { FRAMES.lock().as_mut()?.allocate_frame() }
pub unsafe fn free_frame(f: PhysFrame) { /* ... */ }
pub fn stats() -> (usize, usize) { /* (total, libres) */ }
```

Comando `mem` en la shell: frames totales, libres, usados, y MiB de cada uno.

## Cómo probarlo

- La suma de las regiones utilizables coincide con el `-m` de QEMU (128 MiB por
  defecto, menos lo reservado). Probar con `-m 512M` y con `-m 4G` y ver que
  cambia; con 4 GiB vas a ver el agujero PCI partiendo la RAM.
- Test: pedir N frames, comprobar que son todos distintos (guardarlos en un
  arreglo, ordenarlos y buscar repetidos), que están alineados a 4 KiB y que
  caen dentro de una región `Usable`.
- Test con liberación: pedir, liberar, volver a pedir, y verificar que el
  contador de libres vuelve al valor inicial.
- Test de agotamiento: pedir hasta recibir `None` y verificar que la cantidad
  coincide con `stats()`.

## Errores típicos

- Entregar un frame que ya usa el kernel o el bootloader. Las regiones que el
  bootloader marca como `Usable` ya excluyen el kernel y las tablas de páginas
  iniciales; respetar los tipos y no "adivinar" memoria.
- Usar el primer megabyte: contiene estructuras del BIOS y más adelante vas a
  necesitar un frame por debajo de 1 MiB para el trampolín de arranque de los
  otros núcleos (lección 10). Dejarlo fuera del asignador general.
- Regiones cuyo inicio o fin no está alineado a 4 KiB: redondear el inicio hacia
  arriba y el fin hacia abajo.
- El asignador bump de la serie *Writing an OS in Rust* recalcula el iterador en
  cada llamada, con costo O(n). Sirve para aprender, no para quedarse.
- Para acceder a un frame recién asignado necesitás una dirección virtual que lo
  apunte. Eso es justamente la lección 03; hasta entonces, el asignador solo
  maneja números.
- En el buddy: olvidar que solo se fusionan compañeros **del mismo orden**, o
  calcular el compañero sobre la dirección en lugar del número de frame relativo
  al inicio de la zona (si la zona no está alineada a 2^MAX_ORDER).

## Ejercicios

### Básicos

1. Agregá al comando `mem` un desglose por tipo de región (`Usable`, `Reserved`,
   `Kernel`, etc.).
2. Medí con `rdtsc` cuántos ciclos tarda asignar 10 000 frames con el bump
   ingenuo (iterador reconstruido) y con el bump con estado. Explicá la diferencia.

### Intermedios

1. Implementá el bitmap y una versión con pila de frames libres. Compará tiempos
   de asignación con el heap casi vacío y casi lleno.
2. Agregá `allocate_contiguous(n)` al bitmap (buscar n bits libres seguidos) y
   medí su costo.
3. Escribí un *test de estrés aleatorio*: con un generador pseudoaleatorio
   simple (xorshift), alternar asignaciones y liberaciones, manteniendo un
   conjunto de frames vivos, y verificar invariantes cada 1000 operaciones.

### Avanzados

1. Implementá el buddy allocator completo con órdenes 0 a 10 y comparalo con el
   bitmap en el test de estrés.
2. Agregá zonas al estilo Linux: `DMA32` (debajo de 4 GiB) y `NORMAL`, con un
   asignador por zona, para los dispositivos que solo manejan direcciones de 32
   bits (lección 12).

## Autoevaluación

1. ¿Qué diferencia hay entre un frame y una página?
   <details><summary>Respuesta</summary>El frame es un bloque de memoria física; la
   página, de memoria virtual. Las tablas de páginas asocian páginas con
   frames.</details>

2. ¿Por qué `FrameAllocator` es un `unsafe trait`?
   <details><summary>Respuesta</summary>Porque su implementación debe garantizar
   que nunca entrega un frame en uso; el compilador no puede verificarlo y
   violarlo causa corrupción de memoria.</details>

3. ¿Cuánta memoria ocupa un bitmap para 16 GiB de RAM con frames de 4 KiB?
   <details><summary>Respuesta</summary>16 GiB / 4 KiB = 4 194 304 frames =
   4 194 304 bits = 512 KiB.</details>

4. En un buddy allocator, ¿cuál es el compañero del frame 12 en orden 2?
   <details><summary>Respuesta</summary>`12 ^ (1 << 2) = 12 ^ 4 = 8`. El bloque
   [8, 12) y el [12, 16) forman juntos el bloque de orden 3 que empieza en 8.</details>

5. ¿Por qué no hay que entregar frames del primer megabyte?
   <details><summary>Respuesta</summary>Contiene estructuras del BIOS (IVT, BDA,
   EBDA, video, ROMs), y conviene reservar frames bajos para el trampolín de los
   AP, que arranca en modo real y solo puede ejecutar debajo de 1 MiB.</details>

6. ¿Qué ventaja tiene la lista libre intrusiva sobre la pila de frames, y qué
   requisito agrega?
   <details><summary>Respuesta</summary>No usa memoria extra: el puntero al
   siguiente vive dentro del frame libre. Requiere poder escribir en el frame,
   es decir, una dirección virtual que lo mapee.</details>

7. ¿Qué tipo de fragmentación produce el buddy y por qué?
   <details><summary>Respuesta</summary>Interna: redondea cada pedido a la
   potencia de dos siguiente, así que pedir 5 frames consume 8.</details>

## Listo cuando

- [ ] El kernel imprime el mapa de memoria.
- [ ] Hay un `FrameAllocator` global que entrega frames válidos.
- [ ] (Puede esperar a la lección 07) Se pueden liberar frames.

## Bibliografía

### Esencial

- **Remzi y Andrea Arpaci-Dusseau, *Operating Systems: Three Easy Pieces***
  (v1.10, gratis en `ostep.org`), capítulo *Free-Space Management*. División,
  fusión, listas libres y buddy, con ejemplos numéricos.
- **Philipp Oppermann, *Writing an OS in Rust***, post *Paging Implementation*,
  sección *Allocating Frames*. El bump sobre `bootloader` 0.9.
- **Mel Gorman, *Understanding the Linux Virtual Memory Manager*** (Prentice
  Hall, 2004; PDF gratuito del autor), capítulos *Describing Physical Memory* y
  *Physical Page Allocation*. Nodos, zonas y el buddy de Linux.

### Complementaria

- **Donald Knuth, *The Art of Computer Programming*, Vol. 1** (3.ª ed., 1997),
  §2.5 *Dynamic Storage Allocation*. Presentación original y análisis del
  sistema buddy y de *boundary tags*.
- **OSDev Wiki**, *Detecting Memory (x86)*, *Memory Map (x86)* y *Page Frame
  Allocation*. E820 y un catálogo de asignadores.
- **ACPI Specification** (UEFI Forum, v6.5), capítulo *System Address Map
  Interfaces*. Define formalmente los tipos de E820 y su equivalente UEFI.
- **Andrew Tanenbaum y Herbert Bos, *Modern Operating Systems*** (4.ª ed.,
  2014), capítulo 3 *Memory Management*, sección sobre gestión de memoria libre
  con bitmaps y listas.

### Papers y artículos

- **Kenneth C. Knowlton, "A Fast Storage Allocator"**, *Communications of the
  ACM* 8(10), 1965. El paper que introdujo el sistema buddy.
- **Paul R. Wilson et al., "Dynamic Storage Allocation: A Survey and Critical
  Review"**, IWMM 1995. Taxonomía de asignadores y de la fragmentación;
  también base de la lección 04.

### Código para leer

- **Linux**, `mm/page_alloc.c`: funciones `__rmqueue_smallest` (partir) y
  `__free_one_page` (fusionar con el compañero).
- **Crate `buddy_system_allocator`**: buddy compacto en Rust `no_std`.
- **xv6** (RISC-V), `kernel/kalloc.c`: un asignador de páginas con lista libre
  intrusiva en ~80 líneas.
