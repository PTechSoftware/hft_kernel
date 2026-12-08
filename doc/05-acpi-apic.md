# 05 — ACPI y APIC

> **Prerrequisitos:** lecciones [03](03-paginacion.md) (mapeo de MMIO) y
> [04](04-heap.md) (listas dinámicas de CPUs y handlers) ·
> **Archivos que vas a tocar:** `src/acpi/*.rs`, `src/processor/apic.rs`,
> `src/processor/ioapic.rs`, [idt.rs](../src/processor/idt.rs) ·
> **Dificultad:** ★★★

## Objetivos de aprendizaje

Al terminar vas a poder:

- Encontrar y validar las tablas ACPI (RSDP → RSDT/XSDT → MADT) leyendo memoria física.
- Interpretar cada entrada de la MADT, incluidas las *Interrupt Source Overrides*.
- Deshabilitar el PIC 8259 de forma segura y habilitar el Local APIC.
- Programar la tabla de redirección del I/O APIC (vector, destino, polaridad, disparo).
- Hacer funcionar el timer del LAPIC en modo periódico.
- Diseñar un asignador de vectores y un despacho genérico de interrupciones.

## Lectura previa

1. **OSDev Wiki, páginas "APIC", "IOAPIC", "MADT" y "RSDP"**. Resúmenes
   prácticos con los offsets que vas a usar. Leelas primero para tener el mapa.
2. **Intel SDM Vol. 3A, capítulo "Advanced Programmable Interrupt Controller
   (APIC)"**, secciones de introducción, *Local APIC* (registros, LVT, EOI,
   *spurious interrupt*) y *APIC timer*. No lo leas entero: es la referencia
   para cuando dudes de un bit.
3. **ACPI Specification (UEFI Forum), capítulo "ACPI Software Programming
   Model"**, secciones del RSDP, el *System Description Table Header*, la XSDT y
   la MADT. Hay que ver el formato oficial una vez.
4. **Intel 82093AA I/O APIC Datasheet**, sección de registros. Documento corto
   (unas 20 páginas) y es la descripción original de la tabla de redirección.

## Teoría

### Por qué abandonar el PIC 8259

El PIC que usa hoy [idt.rs](../src/processor/idt.rs) tiene 15 líneas útiles,
prioridades fijas, una sola salida hacia **un** CPU y no conoce MSI. Para
multiprocesador, timers por núcleo e interrupciones de placas PCIe hace falta el
APIC:

```
                ┌─────────────┐  mensajes por el bus del sistema   ┌──────────────┐
  dispositivos  │   I/O APIC  │ ─────────────────────────────────► │ LAPIC cpu 0  │──► núcleo 0
  ISA / PCI ──► │ 24 entradas │ ───────────────┐                   └──────────────┘
  (líneas)      └─────────────┘                │                   ┌──────────────┐
                                               └─────────────────► │ LAPIC cpu 1  │──► núcleo 1
  placa PCIe con MSI ── escritura a 0xFEEx_xxxx ─────────────────► └──────────────┘
                                                                       ▲  IPI  │
                                                                       └───────┘
```

- **Local APIC (LAPIC)**: uno por núcleo. Recibe las interrupciones dirigidas a
  ese núcleo, las prioriza, tiene un timer propio y envía IPI a otros núcleos.
- **I/O APIC**: traduce las líneas de los dispositivos en mensajes dirigidos a
  un LAPIC, con el vector que vos elijas.
- **MSI**: el dispositivo escribe directamente en la ventana de direcciones del
  LAPIC; no pasa por el I/O APIC (lección 12).

### Las tablas ACPI

El firmware deja en memoria un árbol de tablas que describen el hardware:

```
  RSDP ──► XSDT (o RSDT) ──┬──► FACP (FADT) ──► DSDT (AML)
                           ├──► APIC (MADT)
                           ├──► HPET
                           ├──► MCFG
                           └──► ...
```

| Tabla | Firma | Contenido | Para qué |
|---|---|---|---|
| MADT | `APIC` | CPUs, I/O APICs, redirecciones de IRQ | Esta lección y SMP |
| HPET | `HPET` | Dirección del timer de alta precisión | Lección 06 |
| MCFG | `MCFG` | Base del espacio de configuración PCIe | Lección 12 |
| FADT | `FACP` | Puertos de energía, reloj PM, puntero a la DSDT | Apagado, calibración |
| SRAT/SLIT | `SRAT`, `SLIT` | Topología NUMA | Lección 15 |

#### RSDP (*Root System Description Pointer*)

| Offset | Tamaño | Campo | Desde |
|---|---|---|---|
| 0 | 8 | Firma `"RSD PTR "` (con espacio final) | 1.0 |
| 8 | 1 | Checksum de los primeros 20 bytes | 1.0 |
| 9 | 6 | OEM ID | 1.0 |
| 15 | 1 | Revisión (0 = ACPI 1.0; 2 = ACPI 2.0+) | 1.0 |
| 16 | 4 | Dirección física de la RSDT (32 bits) | 1.0 |
| 20 | 4 | Longitud total de la estructura | 2.0 |
| 24 | 8 | Dirección física de la XSDT (64 bits) | 2.0 |
| 32 | 1 | Checksum extendido (estructura completa) | 2.0 |
| 33 | 3 | Reservado | 2.0 |

**Checksum** en ACPI: la suma de todos los bytes cubiertos, módulo 256, debe dar
cero. Se valida siempre antes de confiar en una tabla.

Arrancando por BIOS, el RSDP está alineado a 16 bytes en una de dos zonas: el
primer KiB de la EBDA (cuyo segmento está en la palabra de 16 bits de la
dirección física `0x40E`) o el rango `0xE0000`–`0xFFFFF`. Bajo UEFI no se busca:
viene en la tabla de configuración del sistema, y los bootloaders modernos te lo
entregan (lección 09). Si la revisión es ≥ 2, usá la XSDT (punteros de 64 bits);
si no, la RSDT (punteros de 32).

#### Cabecera común de las tablas (36 bytes)

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 4 | Firma (`APIC`, `HPET`, ...) |
| 4 | 4 | Longitud total, cabecera incluida |
| 8 | 1 | Revisión |
| 9 | 1 | Checksum (suma de `Longitud` bytes = 0) |
| 10 | 6 | OEM ID |
| 16 | 8 | OEM Table ID |
| 24 | 4 | OEM Revision |
| 28 | 4 | Creator ID |
| 32 | 4 | Creator Revision |

Después de la cabecera, la XSDT es un arreglo de `(Longitud − 36) / 8` punteros
físicos de 64 bits; la RSDT, de `(Longitud − 36) / 4` punteros de 32.

#### MADT (*Multiple APIC Description Table*)

Después de la cabecera:

| Offset | Tamaño | Campo |
|---|---|---|
| 36 | 4 | Dirección física del LAPIC (32 bits) |
| 40 | 4 | Flags (bit 0 `PCAT_COMPAT`: hay un par de 8259 que hay que enmascarar) |
| 44 | — | Entradas de longitud variable: `tipo (1 byte)`, `longitud (1 byte)`, datos |

Entradas que vas a encontrar:

| Tipo | Nombre | Long. | Campos |
|---|---|---|---|
| 0 | Processor Local APIC | 8 | UID de procesador ACPI (1), APIC ID (1), flags (4): bit 0 *Enabled*, bit 1 *Online Capable* |
| 1 | I/O APIC | 12 | I/O APIC ID (1), reservado (1), dirección (4), GSI base (4) |
| 2 | Interrupt Source Override | 10 | bus (1, 0 = ISA), IRQ origen (1), GSI (4), flags (2) |
| 4 | Local APIC NMI | 6 | UID de procesador (1, `0xFF` = todos), flags (2), LINT# (1) |
| 5 | Local APIC Address Override | 12 | reservado (2), dirección de 64 bits (8) |
| 9 | Processor Local x2APIC | 16 | Para APIC IDs mayores a 255 |

Un CPU con *Enabled* = 0 y *Online Capable* = 0 no existe: no intentes arrancarlo
en la lección 10.

**Flags de las overrides** (formato "MPS INTI"):

| Bits | Significado | Valores |
|---|---|---|
| 1:0 | Polaridad | `00` la del bus (ISA: activo en alto), `01` activo en alto, `11` activo en bajo |
| 3:2 | Modo de disparo | `00` el del bus (ISA: flanco), `01` flanco, `11` nivel |

#### GSI y overrides

Los I/O APIC numeran sus entradas globalmente: el que tiene `GSI base = 0` y 24
entradas cubre los GSI 0–23. Por defecto, la IRQ ISA *n* está en el GSI *n*,
**salvo que una override diga otra cosa**. El caso universal: el timer PIT
(IRQ 0) está cableado al GSI 2. En QEMU además suele aparecer una override para
la IRQ 9 (el SCI de ACPI) por nivel y activa en alto. El algoritmo es:

```
fn irq_to_gsi(irq) -> (gsi, polaridad, disparo):
    si hay override con source == irq: usar sus datos (resolviendo "00" con el default ISA)
    si no: (irq, activo en alto, flanco)
```

### El Local APIC

#### Dirección y modos

El MSR `IA32_APIC_BASE` (`0x1B`) controla al LAPIC:

| Bit | Campo |
|---|---|
| 8 | BSP: este núcleo es el que arrancó (solo lectura) |
| 10 | EXTD: modo x2APIC habilitado |
| 11 | EN: APIC habilitado globalmente |
| 12–(MAXPHYADDR−1) | Base física de los registros (por defecto `0xFEE0_0000`) |

- **xAPIC**: registros mapeados en memoria, una página de 4 KiB, cada registro
  de 32 bits alineado a 16 bytes. Se mapean **sin caché**.
- **x2APIC** (si `CPUID.01h:ECX` bit 21): registros como MSR, en
  `0x800 + (offset_xAPIC >> 4)`. Por ejemplo, EOI (`0xB0`) pasa a ser el MSR
  `0x80B`. Es más rápido (sin MMIO) y admite más de 255 CPUs. La presencia del
  APIC en sí se ve en `CPUID.01h:EDX` bit 9.

#### Registros principales (offsets xAPIC)

| Offset | Registro | Uso |
|---|---|---|
| `0x020` | ID | APIC ID de este núcleo (bits 31:24 en xAPIC) |
| `0x030` | Version | Versión y cantidad de entradas LVT |
| `0x080` | TPR | Prioridad de tarea: bloquea vectores de clase ≤ TPR |
| `0x0B0` | EOI | Escribir 0 = fin de interrupción |
| `0x0F0` | Spurious Interrupt Vector | Bit 8: habilitar el APIC por software; bits 7:0: vector espurio |
| `0x100`–`0x170` | ISR | Interrupciones en servicio (256 bits) |
| `0x200`–`0x270` | IRR | Interrupciones pendientes |
| `0x280` | ESR | Errores del APIC |
| `0x300` / `0x310` | ICR bajo / alto | Envío de IPI (lección 10) |
| `0x320` | LVT Timer | Vector, máscara y modo del timer |
| `0x350` / `0x360` | LVT LINT0 / LINT1 | Pines locales (ExtINT, NMI) |
| `0x370` | LVT Error | Vector para errores del APIC |
| `0x380` | Initial Count | Cuenta inicial del timer |
| `0x390` | Current Count | Cuenta actual (solo lectura) |
| `0x3E0` | Divide Configuration | Divisor de la frecuencia del timer |

#### Prioridades y vectores

La clase de prioridad de un vector es `vector >> 4`: el vector `0x41` tiene
prioridad 4. El LAPIC entrega primero la de mayor clase y no interrumpe una en
curso con otra de clase igual o menor. Consecuencias de diseño:

- Vectores 0–31: excepciones del CPU. Nunca para dispositivos.
- Repartir los vectores de dispositivos por clase según urgencia: el timer en
  una clase alta, el teclado en una baja.
- El vector espurio, por convención `0xFF`. (En procesadores P6 los 4 bits bajos
  del vector espurio debían ser `1111`; `0xFF` cumple.)

#### EOI y la interrupción espuria

Cada interrupción entregada queda marcada en el ISR hasta que el handler escribe
en EOI. Sin EOI, el LAPIC no entrega ninguna otra de clase igual o menor: "llega
una sola interrupción y nunca más". La **interrupción espuria** se genera cuando
una interrupción desaparece entre que el LAPIC la aceptó y la entregó; su
handler **no** envía EOI, porque no hay nada en el ISR.

#### LVT Timer

| Bits | Campo |
|---|---|
| 7:0 | Vector |
| 12 | Estado de entrega (solo lectura) |
| 16 | Máscara (1 = deshabilitado) |
| 18:17 | Modo: `00` un disparo, `01` periódico, `10` TSC-deadline (lección 06) |

Divide Configuration (bits 0, 1 y 3): `0b1011` divide por 1, `0b0000` por 2,
`0b0011` por 16. En modo periódico el contador baja desde *Initial Count* a la
frecuencia del bus dividida, dispara al llegar a cero y se recarga.

### El I/O APIC

Se accede con dos registros de 32 bits mapeados en memoria (base por defecto
`0xFEC0_0000`, pero siempre tomala de la MADT):

| Offset | Registro |
|---|---|
| `0x00` | `IOREGSEL`: índice del registro interno |
| `0x10` | `IOWIN`: ventana de datos del registro seleccionado |

Registros internos:

| Índice | Registro | Contenido |
|---|---|---|
| `0x00` | IOAPICID | ID (bits 27:24) |
| `0x01` | IOAPICVER | Versión (bits 7:0); **máxima entrada de redirección** (bits 23:16) = cantidad − 1 |
| `0x02` | IOAPICARB | Arbitraje |
| `0x10 + 2n` / `0x11 + 2n` | IOREDTBL[n] bajo / alto | Entrada de redirección *n* (64 bits) |

Formato de una entrada de redirección:

| Bits | Campo | Valores |
|---|---|---|
| 7:0 | Vector | 16–254 |
| 10:8 | Modo de entrega | `000` fijo, `001` menor prioridad, `100` NMI, `101` INIT, `111` ExtINT |
| 11 | Modo de destino | 0 físico (APIC ID), 1 lógico |
| 12 | Estado de entrega | Solo lectura |
| 13 | Polaridad | 0 activo en alto, 1 activo en bajo |
| 14 | Remote IRR | Solo lectura; para disparo por nivel |
| 15 | Disparo | 0 flanco, 1 nivel |
| 16 | Máscara | 1 = enmascarada |
| 63:56 | Destino | APIC ID (modo físico) |

**Disparo por nivel**: la línea queda activa hasta que el driver atiende al
dispositivo. El EOI del LAPIC se propaga al I/O APIC y limpia el *Remote IRR*.
Si el driver manda EOI sin haber atendido al dispositivo, la interrupción vuelve
inmediatamente: una tormenta.

### Despacho genérico

`extern "x86-interrupt" fn(InterruptStackFrame)` no recibe el número de vector.
Para tener un handler común (`dispatch(vector)`) que consulte una tabla de
drivers hay dos caminos:

- **Un stub por vector generado por el compilador**: una función genérica con
  parámetro constante, instanciada para cada vector.

  ```rust
  extern "x86-interrupt" fn stub<const V: u8>(frame: InterruptStackFrame) {
      dispatch(V, &frame);
  }
  // idt[48].set_handler_fn(stub::<48>); generar las 208 líneas con una macro
  ```

- **Stubs en ensamblador** que apilan el número de vector y saltan a una rutina
  común que guarda registros (así lo hacen Linux y xv6). Es más trabajo, pero lo
  vas a necesitar en la lección 11 para controlar el marco completo de registros.

## Práctica guiada

### 1. Acceso a memoria física y búsqueda del RSDP

Con el offset de la lección 03, leer memoria física es trivial:

```rust
fn phys_to_virt(p: u64) -> *const u8 { (PHYS_OFFSET + p) as *const u8 }

fn checksum_ok(ptr: *const u8, len: usize) -> bool {
    (0..len).fold(0u8, |s, i| s.wrapping_add(unsafe { *ptr.add(i) })) == 0
}

fn find_rsdp_bios() -> Option<u64> {
    let ebda = (unsafe { *(phys_to_virt(0x40E) as *const u16) } as u64) << 4;
    let zonas = [(ebda, ebda + 1024), (0xE0000, 0x100000)];
    for (ini, fin) in zonas {
        for p in (ini..fin).step_by(16) {
            let v = phys_to_virt(p);
            if unsafe { core::slice::from_raw_parts(v, 8) } == b"RSD PTR "
                && checksum_ok(v, 20) { return Some(p); }
        }
    }
    None
}
```

Después probá el crate `acpi`: le implementás `AcpiHandler` (mapear y desmapear
una región física, que con el offset es devolver `offset + p`) y te devuelve las
tablas parseadas. La API cambia entre versiones; seguí la documentación de la
versión que fijes en [Cargo.toml](../Cargo.toml). **Escribí el parser propio
primero**, aunque después uses el crate: es la única forma de entender el formato.

### 2. Parsear la MADT

Definir estructuras `#[repr(C, packed)]` para la cabecera y recorrer las
entradas por su campo de longitud (nunca por el tamaño de tu struct: futuras
revisiones agregan campos). Resultado:

```rust
pub struct MadtInfo {
    pub lapic_addr: u64,                 // aplicando la override de tipo 5, si existe
    pub pcat_compat: bool,
    pub cpus: Vec<CpuEntry>,             // { acpi_uid, apic_id, enabled }
    pub ioapics: Vec<IoApicEntry>,       // { id, addr, gsi_base }
    pub overrides: Vec<IsoEntry>,        // { irq, gsi, flags }
    pub lapic_nmis: Vec<LapicNmiEntry>,
}
```

Ojo con `packed`: tomar una referencia a un campo desalineado es un error de
compilación; copiá el valor (`let x = { e.gsi };`) o usá `read_unaligned`.

### 3. Deshabilitar el PIC

```rust
unsafe {
    PICS.lock().initialize();               // remapeo a 32–47 (ya lo hacés hoy)
    Port::<u8>::new(0x21).write(0xFF);      // enmascarar todo el maestro
    Port::<u8>::new(0xA1).write(0xFF);      // y el esclavo
}
```

Por qué remapear antes de enmascarar: el 8259 todavía puede generar una
interrupción espuria (IRQ 7 o 15). Si no está remapeado, llega en el vector 7 o
15 y parece una excepción (*Device Not Available*, reservado). Remapeado, cae en
39 o 47, donde un handler puede ignorarla.

### 4. Habilitar el LAPIC

```rust
pub struct LocalApic { base: *mut u32 }

impl LocalApic {
    unsafe fn read(&self, off: usize) -> u32 { self.base.byte_add(off).read_volatile() }
    unsafe fn write(&self, off: usize, v: u32) { self.base.byte_add(off).write_volatile(v) }

    pub unsafe fn enable(&self) {
        self.write(0x080, 0);                       // TPR = 0: aceptar todo
        self.write(0x0F0, 0x100 | 0xFF);            // habilitar + vector espurio 0xFF
    }
    pub fn eoi(&self) { unsafe { self.write(0x0B0, 0) } }
    pub fn id(&self) -> u8 { unsafe { (self.read(0x020) >> 24) as u8 } }
}
```

- Mapear la página con `PRESENT | WRITABLE | NO_CACHE | WRITE_THROUGH |
  NO_EXECUTE` usando la región MMIO del mapa de la lección 03.
- Verificar que `IA32_APIC_BASE` tiene EN (bit 11) en 1.
- Registrar el handler del vector `0xFF` vacío (sin EOI).
- Configurar LVT Error con un vector propio y, en su handler, leer ESR
  (escribir 0 antes de leer).

### 5. Configurar el I/O APIC

```rust
pub struct IoApic { base: *mut u32, gsi_base: u32 }

impl IoApic {
    unsafe fn read(&self, reg: u32) -> u32 {
        self.base.write_volatile(reg);
        self.base.byte_add(0x10).read_volatile()
    }
    unsafe fn write(&self, reg: u32, v: u32) {
        self.base.write_volatile(reg);
        self.base.byte_add(0x10).write_volatile(v);
    }
    pub fn entries(&self) -> u32 { unsafe { ((self.read(0x01) >> 16) & 0xFF) + 1 } }

    pub unsafe fn route(&self, gsi: u32, vector: u8, dest_apic: u8, low: bool, level: bool) {
        let n = gsi - self.gsi_base;
        let mut lo = vector as u32;                 // fijo, destino físico, no enmascarada
        if low   { lo |= 1 << 13; }
        if level { lo |= 1 << 15; }
        self.write(0x11 + 2 * n, (dest_apic as u32) << 24);   // alto primero
        self.write(0x10 + 2 * n, lo);                          // bajo: desenmascara
    }
}
```

Al inicializar: **enmascarar todas las entradas** (bit 16) antes de habilitar
interrupciones. Escribir la mitad alta antes que la baja evita que la entrada
quede activa un instante con un destino viejo.

Redirigir el teclado: `irq_to_gsi(1)` → `route(gsi, 33, bsp_apic_id, ...)` y en
el handler reemplazar el EOI del PIC por `lapic.eoi()`. Si la shell sigue
respondiendo con el PIC enmascarado, todo el camino funciona.

### 6. Timer del LAPIC en modo periódico

```rust
lapic.write(0x3E0, 0b0011);                 // dividir por 16
lapic.write(0x320, (1 << 17) | TIMER_VEC);  // periódico, sin máscara
lapic.write(0x380, 1_000_000);              // cuenta inicial: arbitraria por ahora
```

La frecuencia real depende del hardware: en la lección 06 la vas a calibrar.
Por ahora alcanza con que un contador de ticks avance. Enmascarar la entrada del
PIT en el I/O APIC (o no rutearla) para no tener dos timers.

### 7. Asignador de vectores y registro de handlers

```rust
pub type IrqHandler = fn(vector: u8);

static HANDLERS: IrqSpinLock<[Option<IrqHandler>; 256]> = /* ... */;

pub fn alloc_vector(class: u8) -> Option<u8>;        // busca libre dentro de la clase
pub fn register(vector: u8, h: IrqHandler);
fn dispatch(vector: u8, frame: &InterruptStackFrame) {
    match HANDLERS.lock()[vector as usize] { Some(h) => h(vector), None => log_unexpected(vector) }
    lapic().eoi();
}
```

Así el driver de red de la lección 14 pide un vector y lo programa en MSI sin
tocar [idt.rs](../src/processor/idt.rs). Mientras no tengas `IrqSpinLock`
(lección 08), deshabilitá interrupciones al registrar.

### 8. Stubs por vector

Reemplazá el bucle que hoy asigna `default_interrupt_handler` a los vectores
32–255 por los stubs genéricos de la sección de teoría. Ganás algo inmediato: el
log de "interrupción inesperada" dice **qué** vector llegó, y el EOI se envía siempre.

## Cómo probarlo

- Imprimir cantidad de CPUs e I/O APICs; comparar con `-smp 4` (deben aparecer 4
  entradas de tipo 0 habilitadas).
- Listar las overrides: en QEMU debe aparecer IRQ 0 → GSI 2.
- El teclado funciona con el PIC enmascarado.
- Un contador de ticks del timer del LAPIC avanza (comando `ticks` en la shell).
- Monitor de QEMU (`-monitor stdio`): `info lapic` muestra el estado de los
  registros del LAPIC; `info pic` el del 8259 y el I/O APIC. Comparar con lo que
  creés haber programado.
- Test: las sumas de verificación de RSDP, XSDT y MADT dan cero.

## Errores típicos

- Olvidar el EOI: llega una sola interrupción y nunca más.
- Enviar el EOI al PIC en lugar de al LAPIC.
- Enviar EOI desde el handler espurio.
- No aplicar las *Interrupt Source Overrides*: el timer PIT no llega porque está
  en el GSI 2, no en el 0.
- Polaridad o modo de disparo equivocados en la entrada del I/O APIC (los IRQ
  ISA son por flanco y activos en alto, salvo que la MADT diga otra cosa). Con
  nivel mal configurado: tormenta de interrupciones o ninguna.
- Mapear los registros del APIC con caché habilitada.
- Acceder a registros del APIC con lecturas o escrituras de 8 o 64 bits: deben
  ser de 32 bits exactos, alineadas.
- Usar referencias a campos de structs `packed`: comportamiento indefinido.
- Habilitar interrupciones (`sti`) antes de enmascarar todas las entradas del
  I/O APIC: llegan interrupciones a vectores sin handler.

## Ejercicios

### Básicos

1. Comando `acpi` en la shell que liste todas las firmas de la XSDT con su
   longitud y si el checksum es válido.
2. Comando `cpus` que muestre APIC ID, UID y flags de cada CPU de la MADT.
   Probalo con `-smp 1`, `-smp 4` y `-smp 4,maxcpus=8` (¿qué cambia en los flags?).
3. Imprimí la versión del LAPIC y la cantidad de entradas LVT (bits 23:16 del
   registro de versión, más uno).

### Intermedios

4. Detectá x2APIC por CPUID y, si está, activalo (bit 10 de `IA32_APIC_BASE`)
   y reimplementá `LocalApic` con `rdmsr`/`wrmsr` detrás del mismo trait. Probalo
   con `-cpu host,+x2apic` y KVM.
5. Dá prioridades a los vectores: timer en clase `0xE`, teclado en clase `0x3`.
   Usá TPR para bloquear temporalmente la clase del teclado y verificá que sus
   interrupciones se retrasan pero no se pierden.
6. Implementá los stubs en ensamblador (macro `global_asm!` con un stub por
   vector que apila el número y salta a una rutina común) y compará el código
   generado con la versión de genéricos.

### Avanzados

7. Mapeá un dispositivo por nivel (por ejemplo el SCI de ACPI, IRQ 9) y
   provocá una tormenta enviando EOI sin atender: medí cuántas interrupciones
   por segundo llegan. Después corregilo.
8. Leé el valor `\_S5` de la DSDT con un intérprete AML (el crate `aml`) y
   usalo para apagar la máquina escribiendo en `PM1a_CNT` de la FADT. Comando `poweroff`.
9. Escribí un test que lea `info lapic` comparando, a través del puerto serie,
   el estado esperado del LVT Timer.

## Autoevaluación

1. ¿Por qué el handler de la interrupción espuria no envía EOI?
   <details><summary>Respuesta</summary>Porque una interrupción espuria no se
   marca en el ISR: no hay ninguna interrupción "en servicio" que cerrar. Un EOI de
   más podría cerrar otra interrupción que sí está en curso.</details>

2. ¿Qué indica la revisión del RSDP y qué tabla usás en cada caso?
   <details><summary>Respuesta</summary>0 es ACPI 1.0: solo hay RSDT, con
   punteros de 32 bits. 2 o más es ACPI 2.0+: hay XSDT con punteros de 64 bits y
   se prefiere.</details>

3. El PIT está en la IRQ 0. ¿En qué GSI lo vas a encontrar normalmente y dónde lo dice?
   <details><summary>Respuesta</summary>En el GSI 2. Lo informa una entrada de
   tipo 2 (*Interrupt Source Override*) de la MADT.</details>

4. ¿Cuál es la clase de prioridad del vector `0x31` y qué pasa si TPR vale `0x40`?
   <details><summary>Respuesta</summary>Clase 3 (<code>0x31 >> 4</code>). Con
   TPR de clase 4, las clases ≤ 4 quedan bloqueadas: la interrupción queda pendiente
   en el IRR hasta que baje la TPR.</details>

5. ¿Por qué hay que remapear el PIC aunque lo vayas a enmascarar?
   <details><summary>Respuesta</summary>Porque puede generar interrupciones
   espurias (IRQ 7/15) aun enmascarado. Sin remapear llegarían en los vectores 7 o
   15, reservados para excepciones, y se confundirían con ellas.</details>

6. ¿Qué diferencia hay entre disparo por flanco y por nivel, y qué riesgo trae el de nivel?
   <details><summary>Respuesta</summary>Por flanco, la interrupción es un
   evento (una transición). Por nivel, se mantiene mientras la línea esté activa; si
   el driver no atiende al dispositivo antes del EOI, la interrupción vuelve a
   dispararse sin fin.</details>

7. En x2APIC, ¿qué MSR corresponde al registro EOI y cómo se calcula?
   <details><summary>Respuesta</summary><code>0x80B</code>:
   <code>0x800 + (0xB0 >> 4)</code>.</details>

8. ¿Por qué en el I/O APIC conviene escribir la mitad alta de la entrada antes que la baja?
   <details><summary>Respuesta</summary>La mitad baja contiene la máscara y el
   vector. Si se desenmascara primero, durante un instante la entrada queda activa
   con el destino anterior y una interrupción podría ir al núcleo equivocado.</details>

## Listo cuando

- [ ] Las tablas ACPI se leen y se listan los CPUs.
- [ ] El PIC está enmascarado y teclado y timer llegan por APIC.
- [ ] Los drivers pueden pedir un vector y registrar un handler.

## Bibliografía

### Esencial

- **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual*,
  Vol. 3A, capítulo "Advanced Programmable Interrupt Controller (APIC)"**.
  Registros del LAPIC, LVT, prioridades, EOI, interrupción espuria, timer y x2APIC.
- **UEFI Forum, *Advanced Configuration and Power Interface (ACPI)
  Specification*, versión 6.x, capítulo "ACPI Software Programming Model"**:
  secciones RSDP, System Description Table Header, XSDT y MADT (incluidos los
  formatos de cada entrada y los flags MPS INTI).
- **Intel, *82093AA I/O Advanced Programmable Interrupt Controller (IOAPIC)
  Datasheet*** (1996). Registros `IOREGSEL`/`IOWIN` y formato de la tabla de
  redirección.
- **OSDev Wiki: "APIC", "IOAPIC", "MADT", "RSDP", "XSDT", "8259 PIC"**.
  Resúmenes prácticos; verificá contra los manuales ante cualquier duda.

### Complementaria

- **AMD, *AMD64 Architecture Programmer's Manual*, Vol. 2 "System
  Programming", capítulo "Advanced Programmable Interrupt Controller (APIC)"**.
  La misma materia con otra redacción; a veces más clara.
- **Intel, *MultiProcessor Specification* 1.4** (1997). El antecesor de la MADT;
  explica el origen de los modos de interrupción (PIC, *virtual wire*, APIC) y
  los flags de polaridad y disparo.
- **Jonathan Corbet, Alessandro Rubini, Greg Kroah-Hartman, *Linux Device
  Drivers*, 3ª ed. (2005, gratuito), capítulo "Interrupt Handling"**. Registro de
  handlers, interrupciones compartidas y por nivel, desde el lado del driver.
- **Robert Love, *Linux Kernel Development*, 3ª ed., capítulo "Interrupts and
  Interrupt Handlers"**. Diseño de la capa genérica de interrupciones.

### Papers y artículos

- **Intel, *Intel 64 Architecture x2APIC Specification*** (documento 318148).
  Motivación del modo x2APIC, mapeo de registros a MSR y direccionamiento de más
  de 255 CPUs. Ya está integrada al SDM, pero el documento original es más corto.
- **Linux, `arch/x86/kernel/apic/vector.c`**. Cómo un kernel real reparte
  vectores por clase y por CPU (léelo después del ejercicio 5).

### Código para leer

- **Crate `acpi`** (`rust-osdev/acpi`). Parser de tablas en Rust `no_std`;
  compará con el tuyo. El crate hermano `aml` interpreta la DSDT.
- **Crate `x2apic`**. Abstracción de LAPIC (xAPIC y x2APIC) e I/O APIC en Rust.
- **xv6 (versión x86, MIT), archivos `lapic.c`, `ioapic.c` y `mp.c`**. La
  versión mínima de todo esto en unas 300 líneas de C (usa la tabla MP en lugar
  de ACPI, pero el resto es igual).
- **Linux, `arch/x86/kernel/apic/apic.c`, `io_apic.c` y `drivers/acpi/tables.c`**.

Bibliografía general del curso: [recursos.md](recursos.md).
