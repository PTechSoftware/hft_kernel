# 04 — Heap del kernel

> **Prerrequisitos:** lecciones [02](02-memoria-fisica.md) y [03](03-paginacion.md) ·
> **Archivos que vas a tocar:** [.cargo/config.toml](../.cargo/config.toml),
> [main.rs](../src/main.rs), `src/memory/heap.rs`, `src/memory/allocator/*.rs`,
> `tests/heap_allocation.rs` · **Dificultad:** ★★☆

## Objetivos de aprendizaje

Al terminar vas a poder:

- Explicar qué aporta el crate `alloc` y qué contrato impone el trait `GlobalAlloc`.
- Reservar y mapear una región de memoria virtual para el heap del kernel.
- Implementar tres asignadores (bump, lista enlazada con fusión, bloques de
  tamaño fijo) y justificar la complejidad y la fragmentación de cada uno.
- Respetar el `Layout` (tamaño y alineación) en todos los caminos de código.
- Diagnosticar los problemas típicos: deadlock por asignar en interrupciones,
  corrupción por alineación, fragmentación.
- Escribir tests de integración que detecten asignadores incorrectos.

## Lectura previa

1. **Philipp Oppermann, *Writing an OS in Rust*, posts "Heap Allocation" y
   "Allocator Designs"** (`os.phil-opp.com`). Son la base directa de esta
   lección; leelos completos antes de empezar. El primero explica cómo enchufar
   un asignador global; el segundo implementa los tres diseños que vas a escribir.
2. **Arpaci-Dusseau, *Operating Systems: Three Easy Pieces*, capítulo
   "Free-Space Management"**. Explica la división y fusión de huecos, las
   políticas (*best fit*, *first fit*, *next fit*) y el *buddy allocator* con
   dibujos claros. Es corto.
3. **Documentación de `core::alloc::GlobalAlloc` y `core::alloc::Layout`**
   (`doc.rust-lang.org`). Leé las secciones *Safety*: definen qué podés asumir y
   qué tenés que garantizar.

## Teoría

### Qué es el heap y por qué el kernel lo necesita

Hasta ahora todo vive en memoria estática (`static`, `lazy_static!`) o en la
pila. Ambas tienen tamaño fijo en tiempo de compilación. El heap es una región
de la que se piden y devuelven bloques de tamaño arbitrario en tiempo de
ejecución. Sin él no hay `Vec<Task>`, `VecDeque` de paquetes ni `BTreeMap` de
dispositivos.

```
  memoria virtual del kernel (ver mapa de la lección 03)

  0xFFFF_9000_0000_0000                    0xFFFF_9000_0010_0000
  ┌──────────────────────────────────────────────┐
  │ HEAP: páginas mapeadas a frames cualesquiera │  ← 1 MiB al principio
  └──────────────────────────────────────────────┘
        ▲
        │ el asignador reparte esta región en bloques
```

Las páginas del heap son contiguas en memoria **virtual**, pero los frames que
las respaldan pueden estar dispersos por la RAM. Para el asignador eso no
importa: trabaja solo con direcciones virtuales.

### El crate `alloc` y el trait `GlobalAlloc`

`alloc` es la parte de la biblioteca estándar que solo necesita un asignador:
`Box`, `Vec`, `String`, `Rc`, `Arc`, `BTreeMap`, `VecDeque`, `BinaryHeap`.
(`HashMap` está en `std`, no en `alloc`, porque necesita una fuente de
aleatoriedad; usá `BTreeMap` o el crate `hashbrown`.)

Para habilitarlo en `no_std` hacen falta dos cosas: compilarlo con `build-std`
y declarar un `#[global_allocator]` que implemente:

```rust
pub unsafe trait GlobalAlloc {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8;
    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout);
    // Con implementación por defecto (se pueden sobrescribir):
    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 { ... }
    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 { ... }
}
```

El contrato, en resumen:

| Lado | Obligación |
|---|---|
| Asignador | Devolver un puntero alineado a `layout.align()` a un bloque de al menos `layout.size()` bytes, o `null` si no hay memoria. Nunca entrar en pánico. |
| Asignador | Bloques vivos no se solapan. |
| Llamador | `dealloc` recibe exactamente el mismo `Layout` que se usó en `alloc`. |
| Llamador | `layout.size()` nunca es 0 (las colecciones lo manejan solas). |

El segundo punto del llamador es una ventaja enorme: **el asignador no necesita
guardar el tamaño de cada bloque**, porque `dealloc` se lo vuelve a dar. `malloc`
de C sí tiene que guardarlo en una cabecera.

Si `alloc` devuelve `null`, `alloc` llama al manejador de error de asignación,
que en `no_std` (desde Rust 1.68) por defecto entra en pánico. Ya no hace falta
el viejo `#[alloc_error_handler]`.

Los métodos reciben `&self`, no `&mut self`: el asignador es un `static`
compartido. Por eso todo asignador necesita mutabilidad interior, normalmente un
`spin::Mutex`. Y como no podés implementar un trait ajeno (`GlobalAlloc`) para un
tipo ajeno (`spin::Mutex`) por la regla de huérfanos, se usa un envoltorio:

```rust
pub struct Locked<A> { inner: spin::Mutex<A> }

impl<A> Locked<A> {
    pub const fn new(inner: A) -> Self { Locked { inner: spin::Mutex::new(inner) } }
    pub fn lock(&self) -> spin::MutexGuard<'_, A> { self.inner.lock() }
}
```

### Layout y alineación

`Layout` tiene `size` y `align`; `align` siempre es potencia de dos. Alinear una
dirección hacia arriba es una operación de bits:

```rust
/// Requiere que `align` sea potencia de dos.
const fn align_up(addr: usize, align: usize) -> usize {
    (addr + align - 1) & !(align - 1)
}
```

```
  align = 16 (0b1_0000)       align - 1 = 0b0_1111     !(align-1) = ...1111_0000
  addr  = 0x1003  →  0x1003 + 0xF = 0x1012  →  & ...FFF0  =  0x1010
```

Tipos con alineación grande aparecen más de lo que parece: `#[repr(align(64))]`
para evitar *false sharing* (lección 08), descriptores de DMA alineados a 16 o
4096 bytes (lección 12). Un asignador que ignora `align` funciona con `u8` y
corrompe en silencio con lo demás.

### Fragmentación

- **Interna**: se entrega más de lo pedido (pedís 33 bytes, la clase de tamaño
  es 64: se desperdician 31).
- **Externa**: hay memoria libre suficiente en total, pero repartida en huecos
  demasiado chicos para el pedido.

```
  heap de 64 KiB, 40 KiB libres, pero ningún hueco mayor a 8 KiB:
  ┌──8──┬███┬──8──┬███┬──8──┬███┬──8──┬███┬──8──┬███┐
  pedido de 16 KiB → falla
```

Ningún asignador elimina las dos a la vez: es un compromiso entre velocidad,
desperdicio y complejidad. Wilson et al. (ver bibliografía) muestran que, con
cargas reales, la política de colocación importa mucho más que el mecanismo, y
que *first fit* ordenado por dirección y *best fit* fragmentan poco.

### Los diseños, en detalle

| Diseño | Asignar | Liberar | Fragmentación | Comentario |
|---|---|---|---|---|
| Bump | O(1) | Solo todo junto | Nula hasta que se libera; después todo se pierde | Para arrancar y para arenas |
| Lista enlazada de huecos | O(n) | O(n) con fusión | Externa, moderada | Flexible, lento, sirve de respaldo |
| Bloques de tamaño fijo | O(1) | O(1) | Interna (hasta ~50 %) | Una lista libre por clase |
| Buddy | O(log n) | O(log n) | Interna (potencias de 2) | Fusión barata por XOR |
| Slab | O(1) | O(1) | Baja para objetos de un tipo | Cachés por tipo, como en Linux y Solaris |

#### Bump (arena)

```
  heap_start                 next                     heap_end
  ┌───────────────────────────┬─────────────────────────┐
  │ asignado ███████████████  │        libre            │
  └───────────────────────────┴─────────────────────────┘
  alloc: next = align_up(next, align) + size
  dealloc: allocations -= 1; si llega a 0, next = heap_start
```

Un contador de asignaciones vivas permite reiniciar cuando todo fue liberado.
Un solo `Box` de vida larga impide reutilizar nada: es el caso que detecta el
cuarto test de esta lección.

#### Lista enlazada de huecos

La idea clave: **los nodos de la lista viven dentro de los propios huecos
libres**, así que no se necesita memoria extra.

```rust
struct ListNode {
    size: usize,
    next: Option<&'static mut ListNode>,
}
```

```
  head ──► [size=4K|next]──────────► [size=1K|next]────► [size=60K|next=None]
           @0x..1000                  @0x..3000           @0x..5000
```

- **Asignar** (*first fit*): recorrer la lista hasta el primer hueco donde
  `align_up(inicio, align) + size <= fin`. Si sobra espacio, el sobrante vuelve
  a la lista como hueco nuevo, **pero solo si alcanza para guardar un
  `ListNode`** (16 bytes en x86_64). Si no alcanza, ese hueco no sirve.
- **Tamaño mínimo**: todo bloque entregado debe poder volver a ser un nodo
  cuando se libere. Ajustá el layout antes de buscar:

  ```rust
  fn size_align(layout: Layout) -> (usize, usize) {
      let layout = layout
          .align_to(core::mem::align_of::<ListNode>()).expect("align")
          .pad_to_align();
      let size = layout.size().max(core::mem::size_of::<ListNode>());
      (size, layout.align())
  }
  ```

- **Liberar con fusión**: mantener la lista **ordenada por dirección**. Al
  insertar el bloque liberado, si termina justo donde empieza el siguiente, o
  empieza justo donde termina el anterior, se unen. Sin fusión el heap se
  convierte en polvo de bloques chicos.

```
  antes:  [A libre 1K][B usado 2K][C libre 1K]
  free B: [A libre 1K][B libre 2K][C libre 1K]  →  [A+B+C libre 4K]
```

#### Bloques de tamaño fijo (clases de tamaño)

Un arreglo de listas libres, una por clase: 8, 16, 32, 64, 128, 256, 512, 1024,
2048 bytes. Un pedido se redondea a la clase que lo contiene (usando
`max(size, align)`, porque si cada bloque de clase *k* está alineado a *k*, la
alineación sale gratis).

```
  list_heads[0] (8 B)   ──► □ ──► □ ──► □
  list_heads[1] (16 B)  ──► □□ ──► □□
  ...
  list_heads[8] (2048 B)──► (vacía: pedir bloque al respaldo)
  > 2048 B             ──► asignador de respaldo (lista enlazada)
```

- Asignar: sacar la cabeza de la lista: O(1). Si está vacía, pedir un bloque de
  esa clase al respaldo.
- Liberar: empujar al frente de la lista: O(1). Los bloques nunca vuelven al
  respaldo (simplificación: la memoria queda "comprometida" en esa clase).

#### Buddy

Bloques de tamaño 2ⁿ. Para asignar, se toma el bloque libre más chico que
alcance y se parte por la mitad hasta llegar al tamaño justo. Al liberar, se
busca al "compañero" (*buddy*) y, si está libre, se fusionan, recursivamente. La
dirección del compañero se calcula sin búsqueda:

```
  offset_del_buddy = offset ^ tamaño      (offset relativo al inicio de la región)
```

Es el asignador de frames de Linux (lección 02) y sirve para bloques contiguos
grandes. Como heap de objetos chicos desperdicia mucho (pedís 65 bytes, recibís 128).

#### Slab

Diseñado por Bonwick para Solaris. Cada tipo de objeto frecuente (por ejemplo,
`Task`) tiene su caché: páginas ("slabs") partidas en objetos de ese tamaño
exacto. Además puede conservar los objetos **ya construidos**, ahorrando la
inicialización. La extensión de 2001 (*magazines*) agrega cachés por CPU, que
eliminan el lock en el caso común: un tema que vas a valorar en la lección 10.

### Heap e interrupciones

El asignador global está detrás de un spinlock. Si una tarea está dentro de
`alloc` (lock tomado) y llega una interrupción cuyo handler hace `Box::new` o
deja caer un `Vec` (eso es `dealloc`), el handler gira para siempre esperando un
lock que nunca se va a soltar. Es exactamente el deadlock de `print!` de la
lección 01. Dos políticas posibles:

| Política | Cómo | Costo |
|---|---|---|
| Prohibir (recomendada) | Los handlers nunca asignan ni liberan; usan buffers preasignados y colas SPSC (lección 08) | Disciplina; se puede verificar en debug |
| Permitir | El lock del asignador deshabilita interrupciones mientras se tiene | Latencia de interrupción proporcional al tiempo de `alloc`, que en la lista enlazada es O(n) |

### Heap que crece y orden de locks

Cuando el heap se agota se pueden mapear más páginas en vez de devolver `null`.
Eso hace que el asignador llame al *mapper* (lección 03), que a su vez pide
frames al asignador de frames (lección 02). Dos reglas:

1. **El asignador de frames y el mapper no pueden usar el heap**, o hay
   recursión infinita (asignar → crecer → mapear → asignar...).
2. **Orden de locks fijo**: heap → mapper → frames. Si en algún otro lugar se
   toman en otro orden, hay deadlock.

## Práctica guiada

### 1. Compilar `alloc`

En [.cargo/config.toml](../.cargo/config.toml):

```toml
[unstable]
build-std = ["core", "compiler_builtins", "alloc"]
build-std-features = ["compiler-builtins-mem"]
```

En [main.rs](../src/main.rs) (o `lib.rs`, si ya partiste el crate en la lección 01):

```rust
extern crate alloc;
```

Si compilás ahora sin asignador, el linker se queja de que falta
`__rust_alloc`: es la señal de que `alloc` ya está enlazado.

### 2. Reservar y mapear la región

Las constantes salen del mapa de memoria virtual de la lección 03:

```rust
// src/memory/heap.rs
pub const HEAP_START: usize = 0xFFFF_9000_0000_0000;
pub const HEAP_SIZE: usize = 1024 * 1024; // 1 MiB

pub fn init_heap(
    mapper: &mut impl Mapper<Size4KiB>,
    frames: &mut impl FrameAllocator<Size4KiB>,
) -> Result<(), MapToError<Size4KiB>> {
    let start = Page::containing_address(VirtAddr::new(HEAP_START as u64));
    let end = Page::containing_address(VirtAddr::new((HEAP_START + HEAP_SIZE - 1) as u64));
    let flags = PageTableFlags::PRESENT | PageTableFlags::WRITABLE | PageTableFlags::NO_EXECUTE;

    for page in Page::range_inclusive(start, end) {
        let frame = frames.allocate_frame().ok_or(MapToError::FrameAllocationFailed)?;
        unsafe { mapper.map_to(page, frame, flags, frames)?.flush() };
    }
    unsafe { ALLOCATOR.lock().init(HEAP_START, HEAP_SIZE) };
    Ok(())
}
```

Por qué así: se mapea **todo** antes de inicializar el asignador, porque la
inicialización de la lista enlazada escribe un nodo en el primer byte del heap.
`NO_EXECUTE` porque en el heap no hay código (requiere `EFER.NXE`, ver lección 03).

### 3. Validar la infraestructura con un crate

Antes de escribir el tuyo, confirmá que el mapeo y el enganche funcionan con
`linked_list_allocator`:

```rust
use linked_list_allocator::LockedHeap;

#[global_allocator]
static ALLOCATOR: LockedHeap = LockedHeap::empty();

// después de mapear (en la versión 0.10 recibe un puntero):
unsafe { ALLOCATOR.lock().init(HEAP_START as *mut u8, HEAP_SIZE) };
```

Si `Box::new(41)` funciona con el crate y falla con el tuyo, el error está en tu
asignador y no en el mapeo. Por eso este paso va primero.

### 4. Asignador bump

```rust
pub struct BumpAllocator { start: usize, end: usize, next: usize, allocations: usize }

unsafe impl GlobalAlloc for Locked<BumpAllocator> {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let mut b = self.lock();
        let start = align_up(b.next, layout.align());
        let end = match start.checked_add(layout.size()) {
            Some(e) if e <= b.end => e,
            _ => return core::ptr::null_mut(),   // sin memoria: null, nunca panic
        };
        b.next = end;
        b.allocations += 1;
        start as *mut u8
    }
    unsafe fn dealloc(&self, _ptr: *mut u8, _layout: Layout) {
        let mut b = self.lock();
        b.allocations -= 1;
        if b.allocations == 0 { b.next = b.start; }
    }
}
```

Notá el `checked_add`: un `size` enorme no debe dar la vuelta y devolver un
puntero válido.

### 5. Asignador de lista enlazada

Esqueleto de las operaciones centrales:

```rust
impl LinkedListAllocator {
    /// Inserta un hueco manteniendo orden por dirección y fusionando vecinos.
    unsafe fn add_free_region(&mut self, addr: usize, size: usize) {
        debug_assert_eq!(align_up(addr, align_of::<ListNode>()), addr);
        debug_assert!(size >= size_of::<ListNode>());
        // 1. avanzar `cur` mientras cur.next esté antes de addr
        // 2. si cur termina en addr → agrandar cur
        // 3. si addr+size == cur.next → absorber al siguiente
        // 4. si no, escribir un ListNode en addr y enlazarlo
    }

    /// First fit: devuelve (inicio_alineado, región) y la saca de la lista.
    fn find_region(&mut self, size: usize, align: usize) -> Option<(usize, usize)> { /* ... */ }

    /// ¿Sirve esta región? Rechaza si el sobrante no alcanza para un nodo.
    fn alloc_from_region(region: &ListNode, size: usize, align: usize) -> Result<usize, ()> {
        let start = align_up(region.start_addr(), align);
        let end = start.checked_add(size).ok_or(())?;
        if end > region.end_addr() { return Err(()); }
        let rest = region.end_addr() - end;
        if rest > 0 && rest < size_of::<ListNode>() { return Err(()); }
        Ok(start)
    }
}
```

Cuidado con el espacio que queda **antes** del inicio alineado: si `align_up`
saltó bytes, ese prefijo también es un hueco y debe volver a la lista (o, más
simple al principio, quedar perdido y documentarlo).

### 6. Bloques de tamaño fijo con respaldo

```rust
const BLOCK_SIZES: &[usize] = &[8, 16, 32, 64, 128, 256, 512, 1024, 2048];

struct Node { next: Option<&'static mut Node> }

pub struct FixedSizeBlockAllocator {
    heads: [Option<&'static mut Node>; BLOCK_SIZES.len()],
    fallback: LinkedListAllocator,
}

fn class_index(layout: &Layout) -> Option<usize> {
    let need = layout.size().max(layout.align());
    BLOCK_SIZES.iter().position(|&s| s >= need)
}
```

En `alloc`: si hay clase, sacar de `heads[i]`; si está vacía, pedir al respaldo
un bloque de `Layout::from_size_align(BLOCK_SIZES[i], BLOCK_SIZES[i])`. En
`dealloc`: escribir un `Node` en el bloque y empujarlo a `heads[i]`. Los tamaños
mayores van y vuelven del respaldo.

Restricción: el bloque más chico (8) tiene que poder contener un `Node`
(8 bytes): por eso la tabla empieza en 8.

### 7. Heap que crece

Cuando el respaldo no encuentra hueco: pedir N páginas al mapper, mapearlas a
continuación del final actual (`HEAP_START + tamaño_actual`) y agregarlas como
región libre. Fijá un tope (`HEAP_MAX`) para que un error que asigna sin parar
termine en `null` y no en el consumo de toda la RAM.

### 8. Estadísticas y comando `heap`

Contadores: bytes asignados, bytes libres, cantidad de asignaciones vivas,
pico. Exponerlos en la shell. Son la primera herramienta para detectar fugas en
la lección 07 (pilas de tareas que nunca se liberan).

### 9. Política de interrupciones

Documentar en `src/memory/heap.rs` que los handlers no asignan. En debug, un
contador por CPU "dentro de handler" (incrementado al entrar a cada handler)
permite que `alloc` haga `assert!(!in_interrupt())`.

## Cómo probarlo

Tests de integración en `tests/heap_allocation.rs` (requieren el crate partido
en `lib.rs` + `main.rs`, lección 01):

```rust
#[test_case]
fn simple_allocation() {
    let a = Box::new(41);
    let b = Box::new(13);
    assert_eq!(*a, 41);
    assert_eq!(*b, 13);
}

#[test_case]
fn large_vec() {
    let n = 1000;
    let v: Vec<u64> = (0..n).collect();
    assert_eq!(v.iter().sum::<u64>(), (n - 1) * n / 2);
}

#[test_case]
fn many_boxes() {              // más asignaciones que el tamaño del heap
    for i in 0..HEAP_SIZE { let x = Box::new(i); assert_eq!(*x, i); }
}

#[test_case]
fn many_boxes_long_lived() {   // rompe al bump
    let long = Box::new(1);
    for i in 0..HEAP_SIZE { let x = Box::new(i); assert_eq!(*x, i); }
    assert_eq!(*long, 1);
}
```

Tests extra que conviene agregar:

- **Alineación**: asignar `#[repr(align(64))] struct A([u8; 64])` y
  `#[repr(align(4096))]` y verificar `ptr as usize % align == 0`.
- **Fusión**: llenar el heap con bloques de 1 KiB, liberarlos todos, y pedir
  un único bloque de casi el tamaño total.
- **Estadísticas**: después de cada test, bytes asignados vuelve al valor inicial.

## Errores típicos

- Ignorar la alineación del `Layout`: funciona con `u8` y corrompe con `u64` o
  con estructuras alineadas a 64 bytes.
- En la lista enlazada, no fusionar huecos vecinos al liberar: el heap se
  fragmenta hasta no poder servir pedidos grandes.
- Un hueco demasiado chico para guardar su propio nodo de lista: hay que imponer
  un tamaño mínimo de bloque.
- Inicializar el asignador antes de mapear las páginas: page fault en la primera
  asignación, con `CR2` apuntando a `HEAP_START`.
- Entrar en pánico dentro de `alloc` (un `unwrap`, un `expect`): el panic handler
  puede intentar asignar para formatear el mensaje, con el lock tomado. `alloc`
  devuelve `null`; nunca entra en pánico.
- Overflow en `start + size` sin `checked_add`.
- Asignar o liberar desde un handler de interrupción: deadlock intermitente.
- Asignador de frames que usa `Vec`: recursión cuando el heap crece.

## Ejercicios

### Básicos

1. Agregá el comando `heap` a la shell con las estadísticas del paso 8.
2. Agregá a los tests uno de alineación a 4096 bytes. ¿Lo pasa tu asignador de
   lista enlazada? ¿Y el de bloques fijos? Explicá por qué.
3. Hacé que el bump, al recibir `dealloc` del **último** bloque asignado,
   retroceda `next` (liberación en orden LIFO).

### Intermedios

4. **Envenenamiento**: en debug, llenar cada bloque liberado con `0xDE` y cada
   bloque asignado con `0xCD`. Escribí un test que use memoria después de
   liberarla y verificá que el patrón lo hace evidente.
5. **Zonas rojas**: agregá 16 bytes de canario antes y después de cada bloque
   (en debug) y verificalos en `dealloc`. Detecta escrituras fuera de rango.
6. Implementá `realloc` en el asignador de lista enlazada que crezca **en el
   lugar** si el hueco siguiente está libre y alcanza.
7. Medí (con `rdtsc`, lección 06) el costo de `alloc` + `dealloc` en los tres
   asignadores con 10 000 bloques de tamaños aleatorios. Graficá la distribución.

### Avanzados

8. Implementá un asignador buddy como respaldo, en lugar de la lista enlazada.
   Compará fragmentación con el mismo patrón de pedidos.
9. Implementá una caché slab tipada `SlabCache<T>` para un tipo concreto (por
   ejemplo, la futura `Task` de la lección 07).
10. Diseñá (por escrito, para la lección 10) cachés por CPU al estilo
    *magazines*: qué estructura, cuándo se vacían, qué pasa si un bloque se
    libera en otro CPU.

## Autoevaluación

1. ¿Por qué `GlobalAlloc::dealloc` recibe el `Layout`, y qué ventaja le da al asignador?
   <details><summary>Respuesta</summary>Porque Rust garantiza que el llamador
   pasa el mismo layout que en <code>alloc</code>. El asignador no necesita guardar
   el tamaño de cada bloque en una cabecera, como hace <code>malloc</code>, lo que
   ahorra memoria y simplifica las clases de tamaño.</details>

2. ¿Qué devuelve `align_up(0x2001, 0x1000)`?
   <details><summary>Respuesta</summary><code>0x3000</code>.
   <code>(0x2001 + 0xFFF) & !0xFFF = 0x3000</code>.</details>

3. ¿Por qué el bump falla el test `many_boxes_long_lived`?
   <details><summary>Respuesta</summary>Solo reutiliza memoria cuando el contador
   de asignaciones vivas llega a cero. El <code>Box</code> de vida larga lo mantiene en
   uno, así que <code>next</code> nunca vuelve al inicio y el heap se agota.</details>

4. En la lista enlazada, ¿por qué un hueco sobrante de 8 bytes es un problema?
   <details><summary>Respuesta</summary>Un hueco libre tiene que poder alojar su
   propio <code>ListNode</code> (16 bytes: tamaño y puntero). Con 8 bytes no hay
   dónde guardar el nodo, así que no puede volver a la lista: o se rechaza la
   región o se entrega el bloque completo.</details>

5. ¿Qué tipo de fragmentación produce el asignador de bloques fijos, y cuánta como máximo?
   <details><summary>Respuesta</summary>Interna. Con clases en potencias de dos,
   un pedido de 2ᵏ+1 bytes recibe 2ᵏ⁺¹: se desperdicia casi la mitad.</details>

6. ¿Cómo se calcula la dirección del compañero en un buddy allocator?
   <details><summary>Respuesta</summary>Con el offset relativo al inicio de la
   región: <code>offset ^ tamaño_del_bloque</code>.</details>

7. Describí el deadlock que aparece si un handler de interrupción hace `drop` de un `Vec`.
   <details><summary>Respuesta</summary><code>drop</code> llama a
   <code>dealloc</code>, que toma el spinlock del asignador. Si la tarea
   interrumpida estaba dentro de <code>alloc</code> con el lock tomado, el handler gira
   esperando, y la tarea no vuelve a ejecutar hasta que el handler termine.</details>

8. ¿Por qué `alloc` no debe entrar en pánico nunca?
   <details><summary>Respuesta</summary>Lo exige el contrato de
   <code>GlobalAlloc</code>; además el panic handler puede necesitar asignar (para
   formatear) mientras el lock del asignador está tomado, y se cuelga. La señal de
   error correcta es devolver <code>null</code>.</details>

9. ¿Por qué el asignador de frames no puede usar el heap si el heap crece solo?
   <details><summary>Respuesta</summary>Crecer el heap pide frames; si pedir
   frames asigna en el heap, y el heap está agotado, vuelve a intentar crecer:
   recursión infinita (o deadlock, si el lock del heap ya está tomado).</details>

## Listo cuando

- [ ] `Box`, `Vec` y `String` funcionan en el kernel.
- [ ] Hay al menos un asignador propio que pasa los cuatro tests.
- [ ] Está decidida y documentada la política de asignación en interrupciones.

## Bibliografía

### Esencial

- **Philipp Oppermann, *Writing an OS in Rust*, posts "Heap Allocation" y
  "Allocator Designs"** (`os.phil-opp.com`, 2ª edición). Implementación paso a
  paso de exactamente estos asignadores sobre el crate `x86_64`.
- **Remzi y Andrea Arpaci-Dusseau, *Operating Systems: Three Easy Pieces*,
  capítulo "Free-Space Management"** (gratuito en `ostep.org`). Políticas de
  colocación, división y fusión, buddy y listas segregadas.
- **Documentación de Rust: `core::alloc::GlobalAlloc`, `core::alloc::Layout` y
  el atributo `#[global_allocator]`** (`doc.rust-lang.org`). El contrato exacto.

### Complementaria

- **Donald Knuth, *The Art of Computer Programming*, Vol. 1, 3ª ed., sección
  2.5 "Dynamic Storage Allocation"**. Análisis clásico de *first fit*, *best
  fit*, etiquetas de frontera y el sistema buddy.
- **Robert Love, *Linux Kernel Development*, 3ª ed., capítulo "Memory
  Management"**. Cómo Linux separa el asignador de páginas, el slab y `kmalloc`,
  y las reglas de asignación en contexto de interrupción (`GFP_ATOMIC`).
- **Mel Gorman, *Understanding the Linux Virtual Memory Manager* (2004, gratuito),
  capítulos "Physical Page Allocation" y "Slab Allocator"**. El buddy y el slab
  de Linux explicados contra su código.
- **Doug Lea, "A Memory Allocator"** (artículo web, `gee.cs.oswego.edu`).
  Diseño de `dlmalloc`: *bins* por tamaño, etiquetas de frontera.

### Papers y artículos

- **Paul R. Wilson, Mark S. Johnstone, Michael Neely, David Boles, "Dynamic
  Storage Allocation: A Survey and Critical Review"** (IWMM, 1995). La revisión
  de referencia sobre fragmentación; leé las secciones de políticas y de
  resultados empíricos.
- **Jeff Bonwick, "The Slab Allocator: An Object-Caching Kernel Memory
  Allocator"** (USENIX Summer 1994). Origen del slab; corto y muy claro.
- **Jeff Bonwick, Jonathan Adams, "Magazines and Vmem: Extending the Slab
  Allocator to Many CPUs and Arbitrary Resources"** (USENIX ATC 2001). Cachés por
  CPU; relevante cuando llegues a SMP.
- **Jason Evans, "A Scalable Concurrent malloc(3) Implementation for FreeBSD"**
  (BSDCan 2006). Arenas por hilo y clases de tamaño: el diseño de jemalloc.
- **Daan Leijen, Benjamin Zorn, Leonardo de Moura, "Mimalloc: Free List
  Sharding in Action"** (APLAS 2019). Listas libres por página; muy buen
  rendimiento con un diseño simple.

### Código para leer

- **Crate `linked_list_allocator`** (`rust-osdev`). El asignador que usás en el
  paso 3; unas pocas centenas de líneas.
- **Crate `buddy_system_allocator`**. Buddy en Rust `no_std`, usado por rCore.
- **Linux, `mm/slub.c`** y **`mm/page_alloc.c`**. El slab actual y el buddy de
  páginas, para cuando quieras ver la versión industrial.

Bibliografía general del curso: [recursos.md](recursos.md).
