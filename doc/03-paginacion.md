# 03 — Paginación y memoria virtual

> **Prerrequisitos:** lecciones [01](01-base-debug-y-tests.md) y
> [02](02-memoria-fisica.md) · **Archivos que vas a tocar:**
> [Cargo.toml](../Cargo.toml), [memory/mod.rs](../src/memory/mod.rs),
> `src/memory/paging.rs` (nuevo), [idt.rs](../src/processor/idt.rs),
> [gdt.rs](../src/processor/gdt.rs) · **Dificultad:** ★★★

## Objetivos de aprendizaje

Al terminar vas a poder:

- Traducir a mano una dirección virtual de 48 bits a física, recorriendo los
  cuatro niveles de tablas, incluyendo páginas de 2 MiB y 1 GiB.
- Leer y escribir una entrada de tabla de páginas bit a bit y explicar cómo se
  combinan los permisos entre niveles.
- Explicar qué es el TLB, cuándo hay que invalidarlo y con qué instrucción.
- Elegir entre mapeo de memoria física con offset y paginación recursiva.
- Construir una API de mapeo propia y un mapa de memoria virtual del kernel.
- Decodificar un page fault a partir de `CR2` y del código de error.

## Lectura previa

1. **OSTEP**, capítulos *Address Spaces*, *Paging: Introduction*, *Paging:
   Faster Translations (TLBs)* y *Paging: Smaller Tables*. Los cuatro son
   cortos y construyen la intuición: por qué paginar, por qué en niveles, por
   qué hace falta un TLB.
2. **Oppermann, *Writing an OS in Rust***, posts *Introduction to Paging* y
   *Paging Implementation*. Es lo que vas a implementar, con el mismo crate
   `x86_64` y el mismo bootloader.
3. **Intel SDM Vol. 3A**, capítulo *Paging*, secciones sobre *4-Level Paging*
   (formato de las entradas), *Access Rights* y *Page-Fault Exceptions*. Para
   consultar las tablas de bits; no hace falta leer los modos de 32 bits ni PAE.

## Teoría

### De dirección virtual a física

En modo largo con paginación de 4 niveles, de una dirección virtual de 64 bits
solo se usan 48. Se parte así:

```
 63        48 47      39 38      30 29      21 20      12 11           0
┌────────────┬──────────┬──────────┬──────────┬──────────┬──────────────┐
│ copia del  │  índice  │  índice  │  índice  │  índice  │    offset    │
│   bit 47   │  nivel 4 │  nivel 3 │  nivel 2 │  nivel 1 │  en la página│
│ (16 bits)  │ (9 bits) │ (9 bits) │ (9 bits) │ (9 bits) │  (12 bits)   │
└────────────┴──────────┴──────────┴──────────┴──────────┴──────────────┘
                 PML4       PDPT        PD         PT
```

Cada tabla ocupa exactamente un frame: 512 entradas × 8 bytes = 4096 bytes, y
9 bits indexan 512 entradas. El recorrido (*page walk*) que hace el hardware:

```
 CR3 ──► PML4[idx4] ──► PDPT[idx3] ──► PD[idx2] ──► PT[idx1] ──► frame + offset
           │                 │              │
           │                 │ PS=1         │ PS=1
           │                 ▼              ▼
           │           página de 1 GiB  página de 2 MiB
           │           (offset 30 bits) (offset 21 bits)
```

Ejemplo: `0xFFFF_8000_0020_1ABC`.

| Campo | Bits | Valor |
|---|---|---|
| Nivel 4 | 47–39 | 256 |
| Nivel 3 | 38–30 | 0 |
| Nivel 2 | 29–21 | 1 |
| Nivel 1 | 20–12 | 1 |
| Offset | 11–0 | `0xABC` |

En Rust: `VirtAddr::p4_index()`, `p3_index()`, `p2_index()`, `p1_index()` y
`page_offset()` hacen exactamente esta partición.

Existe también paginación de 5 niveles (LA57, 57 bits), que agrega un nivel
arriba. El bootloader 0.9 no la usa; basta con saber que existe.

### Direcciones canónicas

Los bits 63–48 deben ser copia del bit 47. Si no, cualquier acceso produce `#GP`
(no `#PF`). Eso parte el espacio en dos mitades con un hueco enorme en el medio:

```
 0x0000_0000_0000_0000 ┐
                       │ mitad baja  (128 TiB) → usuario (lección 11)
 0x0000_7FFF_FFFF_FFFF ┘
        ... no canónico: #GP ...
 0xFFFF_8000_0000_0000 ┐
                       │ mitad alta  (128 TiB) → kernel
 0xFFFF_FFFF_FFFF_FFFF ┘
```

`VirtAddr::new()` hace panic con direcciones no canónicas;
`VirtAddr::new_truncate()` extiende el signo del bit 47.

### Formato de una entrada (PTE)

Las entradas de los cuatro niveles comparten formato, con algunas diferencias:

| Bit(s) | Nombre | Significado |
|---|---|---|
| 0 | P (*Present*) | La entrada es válida. Si es 0, el resto lo ignora el CPU (y lo podés usar vos) |
| 1 | R/W | 1 = se puede escribir |
| 2 | U/S | 1 = accesible desde ring 3 |
| 3 | PWT | *Write-through* (tipo de caché) |
| 4 | PCD | *Cache disable* (tipo de caché) |
| 5 | A (*Accessed*) | El CPU lo pone en 1 al usar la entrada |
| 6 | D (*Dirty*) | El CPU lo pone en 1 al escribir (solo en la entrada final) |
| 7 | PS / PAT | En niveles 3 y 2: página grande. En nivel 1: bit PAT |
| 8 | G (*Global*) | No se invalida al recargar `CR3` (requiere `CR4.PGE`; solo entrada final) |
| 9–11 | — | Libres para el sistema operativo |
| 12–51 | Dirección | Dirección física del frame (o de la tabla siguiente), alineada a 4 KiB |
| 52–58 | — | Libres para el sistema operativo |
| 59–62 | PK | *Protection key* (si `CR4.PKE`; solo entrada final) |
| 63 | XD / NX | 1 = no ejecutable (requiere `EFER.NXE`, bit 11) |

El límite real de la dirección física es `MAXPHYADDR` (lo informa `CPUID`
`0x8000_0008`); los bits entre `MAXPHYADDR` y 51 deben ser 0, o el CPU genera un
page fault con el bit RSVD del código de error.

En el crate `x86_64` esto es `PageTableFlags`: `PRESENT`, `WRITABLE`,
`USER_ACCESSIBLE`, `WRITE_THROUGH`, `NO_CACHE`, `ACCESSED`, `DIRTY`,
`HUGE_PAGE`, `GLOBAL`, `BIT_9`…`BIT_11`, `NO_EXECUTE`.

### Permisos efectivos

Los permisos se combinan a lo largo de los cuatro niveles:

| Permiso | Regla |
|---|---|
| Escribir | Solo si R/W = 1 en **todos** los niveles |
| Acceso desde usuario | Solo si U/S = 1 en **todos** los niveles |
| Ejecutar | Prohibido si XD = 1 en **cualquier** nivel |

Un matiz: el kernel (ring 0) puede escribir páginas de solo lectura **salvo**
que `CR0.WP` (bit 16) esté en 1. Conviene tenerlo activo: es lo que hace que
proteger el código del kernel como solo lectura sirva de algo, y es necesario
para *copy-on-write* (lección 11).

Por eso, al crear tablas intermedias conviene ponerles permisos amplios
(`PRESENT | WRITABLE`, y `USER_ACCESSIBLE` si alguna vez van a contener páginas
de usuario) y restringir en la entrada final.

### `CR3`, el TLB y su invalidación

`CR3` contiene la dirección física de la PML4 (bits 12–51); con `CR4.PCIDE` los
bits 0–11 son un identificador de contexto (PCID). Escribir `CR3` cambia de
espacio de direcciones.

Recorrer cuatro niveles en cada acceso costaría cuatro lecturas de memoria
extra. El **TLB** guarda traducciones recientes. El CPU **no** mantiene el TLB
coherente con las tablas: si cambiás una entrada existente, tenés que
invalidarla vos.

| Operación | Qué invalida |
|---|---|
| `invlpg [dir]` | La traducción de esa página (incluso si es global) |
| Escribir `CR3` | Todas las traducciones no globales (sin PCID) |
| Alternar `CR4.PGE` | Todas, incluidas las globales |

¿Cuándo hace falta? Al **quitar** permisos o desmapear, siempre. Al pasar una
entrada de no presente a presente, en teoría no (el CPU no cachea entradas no
presentes), pero hacerlo siempre es más simple y barato. Con varios núcleos,
cada uno tiene su TLB: eso es el *TLB shootdown* de la lección 10.

En el crate, `map_to` devuelve un `MapperFlush` marcado `#[must_use]`: el
compilador te avisa si te olvidás de llamar a `.flush()` (o `.ignore()`).

### Tipos de caché y MMIO

Los bits PWT, PCD y PAT forman un índice de 3 bits (`PAT·4 + PCD·2 + PWT`) en
el registro MSR `IA32_PAT`. Con el valor por defecto del PAT:

| PAT | PCD | PWT | Tipo |
|---|---|---|---|
| 0 | 0 | 0 | WB (*write-back*, normal) |
| 0 | 0 | 1 | WT (*write-through*) |
| 0 | 1 | 0 | UC- |
| 0 | 1 | 1 | UC (sin caché) |

Para registros de dispositivos (MMIO: APIC en la lección 05, BAR de PCI en la
12) se usa `NO_CACHE | WRITE_THROUGH` → UC. Para un framebuffer conviene WC
(*write-combining*), que requiere reprogramar el PAT.

### El problema del huevo y la gallina

Las entradas contienen **direcciones físicas**, pero el código del kernel solo
puede desreferenciar **direcciones virtuales**. Para modificar una tabla tenés
que poder llegar a ella. Soluciones:

| Técnica | Idea | Ventajas | Desventajas |
|---|---|---|---|
| Mapeo identidad | virtual = física para las tablas | Trivial | Ocupa la mitad baja, choca con usuario |
| Offset fijo | Toda la RAM física mapeada en `offset + p` | Simple; sirve también para DMA y para el asignador | Consume espacio virtual (no es problema en 64 bits) |
| Recursiva | Una entrada de la PML4 apunta a la propia PML4 | No requiere mapeo extra | Direcciones difíciles de calcular; solo ve la tabla activa |
| Mapeo temporal | Mapear cada tabla en una ventana fija al editarla | Mínimo espacio | Lento, propenso a errores |

Paginación recursiva: si la entrada 511 de la PML4 apunta a la PML4 misma, la
dirección `0xFFFF_FFFF_FFFF_F000` (índices 511, 511, 511, 511) da acceso a la
PML4 como si fuera una página de datos. Es ingeniosa y vale la pena entenderla,
pero **el offset fijo es lo que usa Linux** (el *direct map*) y lo que te
recomiendo: el asignador de frames (lección 02) y los drivers (lección 12) lo
necesitan de todos modos.

### Costo y páginas grandes

Para mapear 4 GiB con páginas de 4 KiB hacen falta 1 048 576 entradas de nivel 1
= 8 MiB de tablas, y 1 048 576 entradas de TLB para cubrirlo. Con páginas de
2 MiB: 2048 entradas de nivel 2 = 16 KiB, y 2048 entradas de TLB. Por eso el
mapeo de memoria física se hace con páginas grandes. Una página grande requiere
un frame físico **alineado a su tamaño**.

### Page faults

Al fallar una traducción, el CPU genera `#PF` (vector 14), deja en `CR2` la
dirección virtual que provocó el fallo y apila un código de error:

| Bit | Nombre | 0 | 1 |
|---|---|---|---|
| 0 | P | Página no presente | Violación de permisos en página presente |
| 1 | W/R | Lectura | Escritura |
| 2 | U/S | En ring 0 | En ring 3 |
| 3 | RSVD | — | Bit reservado en 1 en alguna entrada |
| 4 | I/D | — | Búsqueda de instrucción (NX) |
| 5 | PK | — | Violación de *protection key* |

Ejemplo: código `0b00010` = escritura en una página no presente, desde el
kernel. `0b10001` = intento de ejecutar una página presente marcada NX.

## Práctica guiada

### Paso 1. Activar el mapeo de memoria física

```toml
bootloader = { version = "0.9.23", features = ["map_physical_memory"] }
```

Con eso `boot_info.physical_memory_offset` indica dónde quedó mapeada toda la
RAM. Una dirección física `p` se accede en `offset + p`.

```rust
pub fn phys_to_virt(p: PhysAddr) -> VirtAddr {
    VirtAddr::new(p.as_u64() + PHYS_OFFSET.load(Ordering::Relaxed))
}
```

### Paso 2. Recorrer las tablas a mano

Antes de usar el crate, una vez a mano para entender:

```rust
pub unsafe fn translate_manual(addr: VirtAddr) -> Option<PhysAddr> {
    use x86_64::registers::control::Cr3;
    use x86_64::structures::paging::{PageTable, PageTableFlags as F};

    let (l4, _) = Cr3::read();
    let mut frame = l4.start_address();
    let idx = [addr.p4_index(), addr.p3_index(), addr.p2_index(), addr.p1_index()];

    for (level, &i) in idx.iter().enumerate() {
        let table = &*(phys_to_virt(frame).as_ptr::<PageTable>());
        let e = &table[i];
        if !e.flags().contains(F::PRESENT) { return None; }
        let huge = e.flags().contains(F::HUGE_PAGE);
        match (level, huge) {
            (1, true) => return Some(e.addr() + (addr.as_u64() & 0x3FFF_FFFF)), // 1 GiB
            (2, true) => return Some(e.addr() + (addr.as_u64() & 0x1F_FFFF)),   // 2 MiB
            _ => frame = e.addr(),
        }
    }
    Some(frame + u64::from(addr.page_offset()))
}
```

Imprimí también las entradas no vacías de la PML4: vas a ver dónde puso el
bootloader el kernel, la pila, el mapeo de memoria física y el `BootInfo`.

### Paso 3. Usar `OffsetPageTable`

```rust
pub unsafe fn init_mapper(phys_offset: VirtAddr) -> OffsetPageTable<'static> {
    let (l4_frame, _) = Cr3::read();
    let l4: &'static mut PageTable =
        &mut *(phys_offset + l4_frame.start_address().as_u64()).as_mut_ptr();
    OffsetPageTable::new(l4, phys_offset)
}
```

Es `unsafe` porque te obliga a garantizar que el offset es correcto y que no
existe otra referencia `&mut` a la misma tabla. Envolvelo en un `Mutex` global.

### Paso 4. API propia de mapeo

En `src/memory/paging.rs`, todo el kernel pasa por acá y nadie más toca el crate:

```rust
pub fn map_page(page: Page, frame: PhysFrame, flags: PageTableFlags) -> Result<(), MapError>;
pub fn unmap_page(page: Page) -> Result<PhysFrame, MapError>;
pub fn map_range(virt: VirtAddr, size: u64, flags: PageTableFlags) -> Result<(), MapError>; // pide frames
pub fn map_mmio(phys: PhysAddr, size: u64) -> Result<VirtAddr, MapError>;                  // UC, NX
pub fn translate(virt: VirtAddr) -> Option<PhysAddr>;
```

Dentro de `map_page`:

```rust
let mut mapper = MAPPER.lock();
let mut frames = FRAMES.lock();
unsafe { mapper.map_to(page, frame, flags, &mut *frames) }
    .map_err(MapError::from)?
    .flush();
```

Cuidado con el orden de los locks: definí uno (por ejemplo, primero `MAPPER`,
después `FRAMES`) y respetalo siempre (lección 08).

### Paso 5. Mapa de memoria virtual del kernel

Escribilo como constantes en `src/memory/layout.rs` y documentalo:

| Rango (inicio) | Tamaño | Uso |
|---|---|---|
| `0x0000_0000_0000_0000` | 128 TiB | Usuario (mitad baja) |
| el que entregue el bootloader | RAM física | Mapeo de toda la memoria física |
| `0xFFFF_9000_0000_0000` | hasta 1 TiB | Heap del kernel (lección 04) |
| `0xFFFF_A000_0000_0000` | hasta 1 TiB | Pilas de tareas, con guardas (lección 07) |
| `0xFFFF_B000_0000_0000` | hasta 1 TiB | MMIO de dispositivos (lecciones 05 y 12) |

Elegí rangos que caigan en entradas distintas de la PML4 (cada entrada cubre
512 GiB): así cada zona tiene sus propias tablas y es fácil compartir la mitad
alta entre procesos en la lección 11.

### Paso 6. Page fault útil

```rust
extern "x86-interrupt" fn page_fault_handler(
    frame: InterruptStackFrame, code: PageFaultErrorCode,
) {
    let addr = Cr2::read();
    panic!(
        "PAGE FAULT en {:?} — {} {} desde {}{}{}\nRIP = {:?}",
        addr,
        if code.contains(PageFaultErrorCode::CAUSED_BY_WRITE) { "escritura" } else { "lectura" },
        if code.contains(PageFaultErrorCode::PROTECTION_VIOLATION) { "con permisos insuficientes" } else { "en página no presente" },
        if code.contains(PageFaultErrorCode::USER_MODE) { "usuario" } else { "kernel" },
        if code.contains(PageFaultErrorCode::INSTRUCTION_FETCH) { " (ejecución)" } else { "" },
        if code.contains(PageFaultErrorCode::MALFORMED_TABLE) { " (bit reservado)" } else { "" },
        frame.instruction_pointer,
    );
}
```

Sumá una pista: si `CR2` está dentro de la página de guarda de una pila,
decirlo explícitamente ("desbordamiento de pila").

### Paso 7. Páginas de guarda

Dejar una página sin mapear debajo de cada pila. Un desbordamiento produce un
page fault claro en vez de corromper memoria en silencio:

```
 0xFFFF_A000_0001_0000 ┌─────────────┐  ← tope de la pila (RSP inicial)
                       │  pila 64 KiB│  mapeada
 0xFFFF_A000_0000_1000 ├─────────────┤
                       │   guarda    │  sin mapear → #PF
 0xFFFF_A000_0000_0000 └─────────────┘
```

Aplicalo también a la pila de double fault de [gdt.rs](../src/processor/gdt.rs),
que hoy es un arreglo estático en `.bss` sin guarda: reservala en la zona de
pilas con esta misma función.

Ojo: un desbordamiento contra la guarda en la pila **del kernel** termina en
`#PF` → el CPU intenta apilar el marco en la misma pila → `#DF`. Funciona
precisamente porque el double fault tiene su pila en la IST.

### Paso 8. Más adelante

No ahora, pero dejalo anotado:

- Mapeo con páginas de 2 MiB donde se pueda (requiere frames contiguos
  alineados: buddy de la lección 02).
- `CR0.WP = 1`, código del kernel solo lectura, datos y pila con `NO_EXECUTE`
  (W^X: ninguna página escribible y ejecutable a la vez).
- `GLOBAL` en todas las páginas del kernel (con `CR4.PGE`), para que sobrevivan
  a los cambios de `CR3`.
- Nuevas PML4 por proceso, copiando las entradas 256–511 (lección 11).

## Cómo probarlo

- Mapear una página virtual cualquiera (por ejemplo `0xDEAD_BEEF_000`) al frame
  `0xb8000` (el buffer VGA), escribir `0x_f021_f077_f065_f04e` por esa dirección
  y ver "New!" en blanco sobre la pantalla.
- `translate` devuelve `0xb8000` para la dirección virtual del buffer VGA y
  `None` para una dirección sin mapear; y coincide con `translate_manual`.
- Escribir en una dirección sin mapear produce un page fault con la dirección
  correcta en `CR2` y código "escritura, no presente, kernel".
- Escribir en el código del kernel (cuando sea solo lectura) produce un page
  fault con `PROTECTION_VIOLATION`.
- Test de desbordamiento de pila contra la página de guarda.
- En el monitor de QEMU, `info mem` e `info tlb` muestran los mapeos: comparalos
  con tu mapa del paso 5.

## Errores típicos

- Olvidar el `flush()` del TLB después de cambiar un mapeo: el cambio parece no
  aplicarse, o se aplica "a veces".
- Mapear dos veces la misma página: `map_to` devuelve `PageAlreadyMapped`.
  Manejar el error en lugar de usar `unwrap`.
- Crear dos referencias `&mut` a la misma tabla de páginas. Mantener una única
  instancia del mapper detrás de un lock.
- `NO_EXECUTE` requiere el bit `NXE` del registro `EFER`. El bootloader 0.9 lo
  activa; si cambiás de bootloader, verificarlo. Si está apagado, el bit 63 es
  reservado y produce un page fault con RSVD.
- Confundir `#GP` con `#PF`: una dirección **no canónica** da `#GP`, no page fault.
- Tablas intermedias creadas sin `WRITABLE` o `USER_ACCESSIBLE`: la entrada
  final tiene el permiso pero el acceso falla igual.
- Mapear MMIO con caché habilitada: lecturas que devuelven valores viejos o
  escrituras que nunca llegan al dispositivo.
- Liberar el frame de una página desmapeada antes de invalidar el TLB: otro
  código puede seguir escribiendo en él a través de la traducción vieja.

## Ejercicios

### Básicos

1. Calculá a mano los cuatro índices y el offset de `0xFFFF_9000_0000_1234` y
   verificalo con los métodos de `VirtAddr`.
2. Escribí un comando `pt <dirección>` en la shell que imprima las cuatro
   entradas recorridas con sus flags.
3. Contá cuántas tablas de páginas (frames) usa hoy tu kernel recorriendo la
   jerarquía completa.

### Intermedios

1. Implementá la paginación recursiva en paralelo (entrada 510, por ejemplo) y
   escribí `translate` con ella. Compará con el offset.
2. Implementá `unmap_range` que además libere las tablas intermedias que queden
   vacías.
3. Marcá las secciones del kernel con los permisos correctos (`.text` R+X,
   `.rodata` R, `.data`/`.bss` R+W+NX) leyendo los símbolos del linker, y
   verificá con tests que escribir en `.text` produce `#PF`.

### Avanzados

1. Mapeá toda la memoria física con páginas de 2 MiB (o de 1 GiB si
   `CPUID.80000001h:EDX[26]` lo permite) en tu propia PML4 y cambiá `CR3` a ella.
2. Medí con `rdtsc` el costo de un acceso con TLB caliente y después de un
   `invlpg`, para ver el costo del *page walk*.
3. Implementá asignación perezosa (*demand paging*) para el heap: la región
   está reservada pero sin mapear, y el handler de page fault mapea un frame
   nuevo y retorna (el fault se reintenta).

## Autoevaluación

1. ¿Cuántas entradas tiene una tabla de páginas y por qué ese número?
   <details><summary>Respuesta</summary>512: una tabla ocupa un frame de 4096 bytes y
   cada entrada mide 8 bytes. Por eso cada índice tiene 9 bits.</details>

2. ¿Qué tamaño de página mapea una entrada de nivel 2 con el bit PS en 1, y
   cuántos bits de offset quedan?
   <details><summary>Respuesta</summary>2 MiB, con 21 bits de offset (12 + 9).</details>

3. Una página tiene `USER_ACCESSIBLE` en la entrada final pero no en la PDPT.
   ¿Puede accederla ring 3?
   <details><summary>Respuesta</summary>No: U/S tiene que estar en 1 en todos los
   niveles.</details>

4. ¿Qué excepción produce acceder a `0x0000_8000_0000_0000`?
   <details><summary>Respuesta</summary>`#GP`: la dirección no es canónica (bit 47
   en 1 y bits 63–48 en 0).</details>

5. Un page fault con código `0b00011`. ¿Qué pasó?
   <details><summary>Respuesta</summary>P = 1 (página presente, violación de
   permisos), W = 1 (escritura), U = 0 (desde el kernel): el kernel escribió una
   página de solo lectura con `CR0.WP` activo.</details>

6. ¿Cuándo es obligatorio invalidar el TLB?
   <details><summary>Respuesta</summary>Al desmapear o quitar permisos a una página
   ya mapeada (o cambiar su frame). Pasar de no presente a presente no lo exige,
   porque el CPU no cachea entradas no presentes.</details>

7. ¿Qué dirección virtual da acceso a la PML4 si la entrada 511 es recursiva?
   <details><summary>Respuesta</summary>`0xFFFF_FFFF_FFFF_F000`: los cuatro índices
   en 511, con extensión de signo del bit 47.</details>

8. ¿Por qué el mapeo de memoria física conviene hacerlo con páginas grandes?
   <details><summary>Respuesta</summary>Para 4 GiB, con páginas de 4 KiB hacen falta
   8 MiB de tablas y un millón de entradas de TLB; con 2 MiB, 16 KiB de tablas y
   2048 entradas.</details>

9. ¿Por qué un desbordamiento contra la guarda en una pila de kernel termina en
   double fault y no en page fault?
   <details><summary>Respuesta</summary>Porque para invocar el handler de `#PF` el
   CPU necesita apilar el marco en la misma pila que acaba de fallar; esa segunda
   falla se convierte en `#DF`, que corre en su pila IST.</details>

## Listo cuando

- [ ] Hay una API de mapeo y traducción con tests.
- [ ] El mapa de memoria virtual del kernel está escrito como constantes.
- [ ] El page fault informa dirección y causa.
- [ ] Las pilas tienen página de guarda.

## Bibliografía

### Esencial

- **Remzi y Andrea Arpaci-Dusseau, *Operating Systems: Three Easy Pieces***
  (v1.10, `ostep.org`), capítulos *Address Spaces*, *Paging: Introduction*,
  *Paging: Faster Translations (TLBs)* y *Paging: Smaller Tables*. La
  intuición detrás de cada decisión del hardware.
- **Philipp Oppermann, *Writing an OS in Rust***, posts *Introduction to
  Paging* y *Paging Implementation*. Implementación con `OffsetPageTable` y las
  alternativas (identidad, offset, recursiva) comparadas.
- **Intel SDM Vol. 3A**, capítulo *Paging*: secciones *Hierarchical Paging
  Structures*, *4-Level Paging and 5-Level Paging*, *Access Rights*,
  *Page-Fault Exceptions* y *Caching Translation Information* (TLB). Formato
  exacto de cada entrada y reglas de invalidación.

### Complementaria

- **AMD, *AMD64 Architecture Programmer's Manual*, Vol. 2: System
  Programming**, capítulo *Page Translation and Protection*. Lo mismo que
  Intel, a menudo explicado con más claridad y mejores figuras.
- **Intel SDM Vol. 3A**, capítulo *Memory Cache Control*, sección *Page
  Attribute Table (PAT)*. Tipos de caché para MMIO y framebuffer.
- **Cox, Kaashoek y Morris, *xv6: a simple, Unix-like teaching operating
  system*** (RISC-V), capítulo *Page tables*. Otra arquitectura (Sv39, 3
  niveles), mismos conceptos, código muy breve.
- **Mel Gorman, *Understanding the Linux Virtual Memory Manager***, capítulos
  *Page Table Management* y *Process Address Space*. Cómo organiza Linux su
  mapa de memoria virtual.
- **Abhishek Bhattacharjee y Daniel Lustig, *Architectural and Operating System
  Support for Virtual Memory*** (Synthesis Lectures on Computer Architecture,
  Morgan & Claypool, 2017). Visión moderna: TLBs multinivel, cachés de *page
  walk*, páginas grandes, virtualización.
- **Linux kernel documentation**, `Documentation/arch/x86/x86_64/mm.rst`. El
  mapa de memoria virtual real de Linux en x86_64: un modelo para tu paso 5.

### Papers y artículos

- **Peter J. Denning, "Virtual Memory"**, *ACM Computing Surveys* 2(3), 1970.
  El texto clásico sobre por qué y cómo funciona la memoria virtual.
- **Juan Navarro, Sitaram Iyer, Peter Druschel y Alan Cox, "Practical,
  Transparent Operating System Support for Superpages"**, OSDI 2002. Cuándo y
  cómo usar páginas grandes sin que el programa se entere.
- **Moritz Lipp et al., "Meltdown: Reading Kernel Memory from User Space"**,
  USENIX Security 2018. Por qué los kernels actuales separan las tablas de
  usuario y de kernel (KPTI); relevante al diseñar la mitad alta en la
  lección 11.

### Código para leer

- **Crate `x86_64`**, módulos `structures::paging::page_table` (formato de
  entradas) y `structures::paging::mapper::offset_page_table`.
- **xv6** (RISC-V), `kernel/vm.c`: funciones `walk`, `mappages` y `uvmunmap`,
  la API de mapeo completa en ~400 líneas.
- **Linux**, `arch/x86/include/asm/pgtable_types.h`: definición de cada bit de
  las entradas.
