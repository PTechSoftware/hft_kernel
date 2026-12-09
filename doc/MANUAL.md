# kernel_ptechos — Curso guiado para construir un sistema operativo en Rust

> Manual generado automáticamente desde `doc/` el 2026-12-09 (commit `6089981`). No editar a mano: modificar las lecciones y volver a correr `python3 doc/build_manual.py`.

## Índice

- [Introducción y plan del curso](#intro)
- **Módulo I. Fundamentos**
  - [00 — Fundamentos: qué hace el kernel que ya tenés](#lec-00)
  - [01 — Base: puerto serie, logging, tests y correcciones](#lec-01)
- **Módulo II. Memoria**
  - [02 — Memoria física](#lec-02)
  - [03 — Paginación y memoria virtual](#lec-03)
  - [04 — Heap del kernel](#lec-04)
- **Módulo III. Interrupciones y tiempo**
  - [05 — ACPI y APIC](#lec-05)
  - [06 — Tiempo y timers](#lec-06)
- **Módulo IV. Concurrencia**
  - [07 — Tareas y scheduler](#lec-07)
  - [08 — Sincronización](#lec-08)
- **Módulo V. Plataforma**
  - [09 — Arranque moderno: UEFI y framebuffer](#lec-09)
  - [10 — Multiprocesador (SMP)](#lec-10)
- **Módulo VI. Procesos**
  - [11 — Modo usuario y syscalls](#lec-11)
- **Módulo VII. Entrada/salida**
  - [12 — PCI y modelo de drivers](#lec-12)
  - [13 — Almacenamiento y sistema de archivos](#lec-13)
  - [14 — Red](#lec-14)
- **Módulo VIII. Rendimiento**
  - [15 — Rendimiento y baja latencia (opcional)](#lec-15)
- [Apéndice A — Glosario](#glosario)
- [Apéndice B — Bibliografía y recursos](#recursos)


---

<a id="intro"></a>

# Introducción y plan del curso

Esta carpeta es a la vez el plan de desarrollo del kernel y un curso para
aprender a construirlo. Cada archivo es una lección: explica la teoría que hace
falta, guía la implementación paso a paso, propone ejercicios y preguntas de
autoevaluación, y cierra con la bibliografía para profundizar. Están numeradas
en el orden recomendado, porque cada una usa lo que dejó la anterior.

La lección [00](#lec-00) no agrega código: explica en detalle lo que el
kernel ya hace (arranque, GDT, IDT, PIC, VGA). Conviene empezar por ahí aunque el
código ya funcione.

## Manual integrado (Markdown y PDF)

Todas las lecciones, el glosario y la bibliografía están unidos en un solo
archivo, [MANUAL.md](MANUAL.md), y en un PDF con índice, marcadores y links
internos: [kernel_ptechos-manual.pdf](kernel_ptechos-manual.pdf). Los dos se
generan con un script; después de editar una lección hay que volver a correrlo:

```bash
pip install markdown-it-py mdit-py-plugins pygments   # una sola vez
python3 doc/build_manual.py            # MANUAL.md + PDF (usa Chrome/Chromium headless)
python3 doc/build_manual.py --md-only  # solo MANUAL.md
```

## Dónde está parado el proyecto hoy

| Componente | Estado | Dónde |
|---|---|---|
| Arranque con `bootloader` 0.9 (BIOS) | Hecho | [Cargo.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/Cargo.toml) |
| Salida por pantalla VGA en modo texto | Hecho | [vga.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/drivers/vga_drivers/vga.rs) |
| GDT + TSS con pila para double fault | Hecho | [gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs) |
| IDT con todas las excepciones | Hecho, con detalles a corregir | [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs) |
| PIC 8259, timer y teclado PS/2 | Hecho | [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs) |
| Shell mínima | Hecho, sin parser | [shell.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/shell.rs) |
| Puerto serie, logging, tests | Falta (`uart_16550` está en dependencias pero no se usa) | — |
| Memoria (frames, paginación, heap) | Falta, módulo vacío | [memory/mod.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/memory/mod.rs) |
| Tareas y scheduler | Falta, módulo vacío | [execution/mod.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/execution/mod.rs) |
| ACPI, APIC, timers de precisión | Falta | — |
| Multiprocesador (SMP) | Falta | — |
| Modo usuario y syscalls | Falta (la GDT ya tiene los segmentos de ring 3) | — |
| PCI, drivers de disco y de red | Falta | — |
| Stack de red | Falta | — |

En resumen: tenés lo que cubre la primera mitad de la serie *Writing an OS in Rust*
(hasta interrupciones de hardware). Lo que sigue es memoria, y casi todo lo demás
depende de ella.

## Orden recomendado

| # | Etapa | Por qué va acá |
|---|---|---|
| 00 | [Fundamentos: lo que ya está hecho](#lec-00) | Entender a fondo arranque, segmentación, interrupciones y PIC antes de seguir |
| 01 | [Base: serie, logging, tests y correcciones](#lec-01) | Sin salida serie ni tests, depurar todo lo demás es a ciegas |
| 02 | [Memoria física](#lec-02) | Todo lo que sigue necesita pedir frames |
| 03 | [Paginación y memoria virtual](#lec-03) | Necesaria para mapear heap, pilas y dispositivos |
| 04 | [Heap del kernel](#lec-04) | Habilita `Box`, `Vec`, `Arc`: sin esto no hay listas de tareas ni buffers de red |
| 05 | [ACPI y APIC](#lec-05) | El PIC no sirve para multiprocesador ni para MSI |
| 06 | [Tiempo y timers](#lec-06) | El scheduler y TCP necesitan un reloj confiable |
| 07 | [Tareas y scheduler](#lec-07) | Ya hay heap (pilas) y timer (preempción) |
| 08 | [Sincronización](#lec-08) | Aparece en cuanto hay más de una tarea |
| 09 | [Arranque moderno: UEFI y framebuffer](#lec-09) | Requisito práctico para SMP y hardware real |
| 10 | [Multiprocesador (SMP)](#lec-10) | Necesita APIC, scheduler y locks correctos |
| 11 | [Modo usuario y syscalls](#lec-11) | Procesos aislados: lo que lo convierte en un sistema de uso general |
| 12 | [PCI y modelo de drivers](#lec-12) | Puerta de entrada a placas de red y discos |
| 13 | [Almacenamiento y sistema de archivos](#lec-13) | Para cargar programas desde disco; el VFS además sirve de base a los sockets |
| 14 | [Red](#lec-14) | Driver de placa + protocolos + sockets |
| 15 | [Rendimiento y baja latencia](#lec-15) | Opcional: medir y afinar cuando lo anterior funciona |

Además: [recursos.md](#recursos) con la bibliografía completa del curso y
[glosario.md](#glosario).

## Módulos

Las lecciones se agrupan en módulos temáticos. Cada módulo tiene un texto de
cabecera que conviene leer en paralelo:

| Módulo | Lecciones | Tema | Texto de cabecera |
|---|---|---|---|
| I. Fundamentos | 00, 01 | Arranque, interrupciones, depuración | *Writing an OS in Rust* + Intel SDM Vol. 3A |
| II. Memoria | 02, 03, 04 | Frames, paginación, heap | OSTEP, parte *Virtualization* (memoria) |
| III. Interrupciones y tiempo | 05, 06 | APIC, ACPI, relojes y timers | OSDev Wiki + Intel SDM (APIC, TSC) |
| IV. Concurrencia | 07, 08 | Tareas, scheduler, locks | OSTEP, parte *Concurrency* + *Rust Atomics and Locks* |
| V. Plataforma | 09, 10 | UEFI, multiprocesador | Especificación de Limine + Intel SDM (MP) |
| VI. Procesos | 11 | Ring 3, syscalls, ELF | xv6 book + OSTEP (*Limited Direct Execution*) |
| VII. Entrada/salida | 12, 13, 14 | PCI, disco, sistema de archivos, red | *Linux Device Drivers* + VIRTIO spec + *TCP/IP Illustrated* |
| VIII. Rendimiento | 15 | Latencia y jitter (opcional) | Drepper + Gregg, *Systems Performance* |

## Método de estudio

Para cada lección:

1. **Leer la sección *Lectura previa*** antes de tocar código. Son pocas páginas
   y concretas; ahorran horas de depuración.
2. **Leer la *Teoría*** con el manual de referencia abierto al lado. Los formatos
   de bits y registros conviene verificarlos en la fuente (Intel SDM, la
   especificación correspondiente) al menos una vez.
3. **Hacer la *Práctica guiada*** en orden, con un commit por paso. Primero la
   versión más simple que funcione.
4. **Correr *Cómo probarlo*** y escribir esos tests antes de pasar de paso.
5. **Responder la *Autoevaluación*** sin mirar las respuestas. Si fallás más de
   dos, releer la teoría.
6. **Ejercicios**: los básicos son obligatorios; los intermedios, muy
   recomendables; los avanzados son para cuando quieras profundizar en el tema.
7. **Bibliografía**: la *esencial* se lee; la *complementaria* y los *papers* se
   consultan cuando un tema te interesa o te traba.

Una biblioteca mínima para todo el curso, toda gratuita en línea: *Writing an OS
in Rust*, *OSTEP*, el *xv6 book*, la *OSDev Wiki*, *Rust Atomics and Locks* y los
manuales de Intel o AMD. El resto está detallado en [recursos.md](#recursos).

## Mapa de dependencias

```
00 fundamentos ──► 01 base ──► 02 mem. física ──► 03 paginación ──► 04 heap ─┬─► 07 scheduler ──► 08 sync ─┬─► 10 SMP
                                                                            │         ▲                   │
                                                                            ├─► 05 ACPI/APIC ──► 06 tiempo│
                                                                            │         │                   └─► 11 userspace
                                                                            │         ▼
                                                                            └─► 12 PCI ──► 13 disco/FS
                                                                                      └──► 14 red
09 arranque moderno: en cualquier momento después de 04, pero antes de 10
15 rendimiento: opcional, al final
```

Lo único estrictamente lineal es 00 → 01 → 02 → 03 → 04. Después hay libertad. Dos
variantes razonables:

- **Llegar antes a programas de usuario**: saltear 09 y 10 por ahora e ir
  08 → 11 con un solo núcleo. Vas a tener que revisar el punto de entrada de las
  syscalls cuando agregues SMP, pero ves procesos corriendo mucho antes.
- **Llegar antes a red**: 04 → 05 → 06 → 12 → 14, con el stack de red sondeando
  desde el bucle principal, y volver al scheduler después.

## Tipo de kernel

El objetivo es un sistema operativo **de uso general**: un kernel monolítico con
procesos aislados en ring 3, syscalls, sistema de archivos y red, al estilo de un
Unix chico. Todas las etapas de la 01 a la 14 forman parte de ese objetivo. La 15
(afinación de rendimiento y latencia) es un extra para después.

Dos decisiones de diseño que conviene ir pensando, aunque recién pesan en la
etapa 11:

- **Interfaz de syscalls**: propia, o compatible con Linux. La compatible es más
  trabajo, pero permite correr programas ya compilados (con `musl` estático) sin
  portar nada. Se puede empezar con una propia y mínima.
- **"Todo es un archivo"**: si consola, archivos, tuberías y sockets comparten la
  misma interfaz de descriptores, el VFS de la etapa 13 pasa a ser la pieza
  central del kernel. Es el modelo Unix y el más documentado.

## Cómo usar cada documento

Todas las lecciones tienen la misma estructura:

1. **Cabecera**: prerrequisitos, archivos que se tocan y dificultad.
2. **Objetivos de aprendizaje**: qué vas a saber hacer al terminar.
3. **Lectura previa**: capítulos concretos para leer antes de empezar.
4. **Teoría**: formatos de registros y estructuras, algoritmos, diagramas.
5. **Práctica guiada**: el orden de implementación, de lo más simple a lo más completo.
6. **Cómo probarlo**: una verificación concreta.
7. **Errores típicos**: lo que suele salir mal.
8. **Ejercicios**: básicos, intermedios y avanzados.
9. **Autoevaluación**: preguntas con la respuesta oculta.
10. **Listo cuando**: criterio para pasar a la lección siguiente.
11. **Bibliografía**: esencial, complementaria, papers y código para leer.

Regla general: en cada etapa hacé primero la versión más tonta que funcione
(asignador que nunca libera, scheduler round-robin, red por polling) y recién
después la mejorás. La versión simple te sirve además como referencia para
comparar si más adelante medís rendimiento.


---

<a id="lec-00"></a>

# 00 — Fundamentos: qué hace el kernel que ya tenés

> **Prerrequisitos:** Rust intermedio (traits, `unsafe`, macros), nociones de C o
> ensamblador · **Archivos que vas a leer:** [main.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/main.rs),
> [gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs), [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs),
> [vga.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/drivers/vga_drivers/vga.rs), [shell.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/shell.rs),
> [x86_64-hft.json](https://github.com/PTechSoftware/hft_kernel/blob/main/x86_64-hft.json) · **Dificultad:** ★☆☆

Esta lección no agrega código. Explica con detalle lo que el kernel **ya hace**,
porque cada etapa siguiente se apoya en eso. Si alguna vez algo de la GDT, la IDT
o el PIC "funciona pero no sabés por qué", volvé acá.

## Objetivos de aprendizaje

Al terminar vas a poder:

- Contar qué pasa desde que la máquina se enciende hasta que se ejecuta `_start`.
- Justificar cada campo del target [x86_64-hft.json](https://github.com/PTechSoftware/hft_kernel/blob/main/x86_64-hft.json).
- Leer un descriptor de la GDT, una entrada de la IDT y el TSS a nivel de bits.
- Explicar qué apila el CPU cuando llega una interrupción y cómo vuelve con `iretq`.
- Explicar por qué el PIC se remapea a los vectores 32–47 y qué es un EOI.
- Encontrar los dos errores de concurrencia que tiene hoy el código (`print!` y
  la carrera del `hlt`).

## Lectura previa

1. **Writing an OS in Rust** (Oppermann), posts *A Freestanding Rust Binary*,
   *A Minimal Rust Kernel*, *VGA Text Mode*, *CPU Exceptions*, *Double Faults* y
   *Hardware Interrupts*. El proyecto sigue esa serie casi al pie de la letra; leé
   el post y después el archivo correspondiente del repositorio.
2. **OSTEP** (Arpaci-Dusseau), capítulo *Mechanism: Limited Direct Execution*.
   Explica, sin depender de x86, para qué existen las interrupciones, los modos
   de privilegio y las tablas de handlers.
3. **Intel SDM Vol. 3A**, capítulo *Interrupt and Exception Handling*, secciones
   sobre la IDT, los tipos de excepciones y la tabla *Exceptions and Interrupts*.
   Leer en diagonal: es para tenerlo ubicado, no para memorizarlo.
4. **xv6 book** (Cox, Kaashoek, Morris), capítulo *Operating system organization*:
   cómo se organiza un kernel chico completo, para tener el mapa general.

## Teoría

### 1. Del encendido a `_start`

```
 Encendido
   │
   ▼
 Firmware BIOS (SeaBIOS en QEMU)
   │  POST, inicializa chipset y RAM
   │  lee el sector 0 del disco (MBR, 512 bytes, firma 0x55 0xAA en el offset 510)
   │  lo copia a 0x7C00 y salta ahí, en modo real de 16 bits
   ▼
 bootloader 0.9 (etapas 1 y 2)
   │  habilita la línea A20
   │  pide el mapa de memoria al BIOS (int 0x15, eax=0xE820)
   │  pasa a modo protegido (32 bits) y después a modo largo (64 bits):
   │     CR4.PAE = 1 → CR3 = tabla de nivel 4 → EFER.LME = 1 → CR0.PG = 1
   │  lee el ELF del kernel, mapea cada segmento PT_LOAD
   │  mapea una pila para el kernel (con página de guarda) y la estructura BootInfo
   ▼
 _start (src/main.rs)  — modo largo, ring 0, paginación activa, interrupciones apagadas
```

`bootimage` es la herramienta que pega el bootloader y tu ELF en una sola imagen
de disco. `cargo run` la arma y lanza QEMU por el `runner` configurado en
[.cargo/config.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/.cargo/config.toml).

Cosas importantes que el bootloader **deja hechas** y que el kernel da por
sentadas:

| Estado | Consecuencia |
|---|---|
| Modo largo con paginación | Todas las direcciones que usás son virtuales |
| Primer MiB mapeado en identidad | Por eso funciona escribir en `0xb8000` |
| Una GDT mínima propia del bootloader | El kernel la reemplaza en `gdt::init()` |
| Sin IDT válida | Una excepción antes de `init_idt()` produce triple fault y reinicio |
| Interrupciones deshabilitadas (`IF = 0`) | Nada interrumpe hasta el `sti` de `interrupts::enable()` |

### 2. Rust sin sistema operativo

- `#![no_std]`: no se enlaza `std` (que necesita un SO para archivos, hilos,
  memoria). Queda `core`: tipos, traits, `fmt`, atómicos. En la etapa 04 se suma
  `alloc`.
- `#![no_main]`: no hay runtime de C que llame a `main`. El punto de entrada es
  el símbolo `_start`, marcado `#[no_mangle]` para que el linker lo encuentre con
  ese nombre exacto.
- `#[panic_handler]`: obligatorio en `no_std`. No hay a dónde "volver", así que
  devuelve `!`.
- `build-std` (en [.cargo/config.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/.cargo/config.toml)) recompila `core`
  y `compiler_builtins` para el target propio, que no viene precompilado.
  `compiler-builtins-mem` aporta `memcpy`, `memset`, `memmove` y `memcmp`, que el
  compilador llama implícitamente y que normalmente vendrían de la libc.

El target [x86_64-hft.json](https://github.com/PTechSoftware/hft_kernel/blob/main/x86_64-hft.json), campo por campo:

| Campo | Valor | Por qué |
|---|---|---|
| `llvm-target` | `x86_64-unknown-none` | Código x86_64 sin SO debajo |
| `linker` / `linker-flavor` | `rust-lld` / `ld.lld` | Linker incluido en el toolchain, sin depender del sistema |
| `panic-strategy` | `abort` | No hay soporte para desenrollar la pila |
| `disable-redzone` | `true` | Ver abajo |
| `features` | `-mmx,-sse,+soft-float` | El kernel no toca registros SIMD; ver abajo |
| `rustc-abi` | `x86-softfloat` | Le dice a `rustc` que la ABI de punto flotante es por software |

**Red zone.** La ABI System V permite que una función hoja use los 128 bytes
*debajo* de `rsp` sin moverlo. En espacio de usuario es seguro porque las
interrupciones llegan al kernel con otra pila. En el kernel, una interrupción
apila su marco justo debajo de `rsp` y pisaría esos 128 bytes. Por eso se
deshabilita.

**SIMD y soft-float.** Si el kernel usara registros SSE/AVX, cada interrupción y
cada cambio de contexto tendría que guardarlos (cientos de bytes con
`fxsave`/`xsave`). Compilando sin SSE, el compilador nunca los toca y los
handlers quedan baratos. El costo: `f32`/`f64` se emulan por software (lento,
pero el kernel casi no los usa).

### 3. El modelo de programación de x86_64 que vas a usar

Registros de propósito general: `rax rbx rcx rdx rsi rdi rbp rsp r8–r15`, más
`rip` y `rflags`. De `rflags` te importa sobre todo el bit 9, **IF**: si está en
0, el CPU no acepta interrupciones enmascarables (`cli` lo pone en 0, `sti` en 1).

Registros de control:

| Registro | Bits que importan en este curso |
|---|---|
| `CR0` | bit 0 `PE` (modo protegido), bit 16 `WP` (respeta solo-lectura en ring 0), bit 31 `PG` (paginación) |
| `CR2` | Dirección que causó el último page fault |
| `CR3` | Dirección física de la tabla de páginas de nivel 4 |
| `CR4` | bit 5 `PAE`, bit 7 `PGE` (páginas globales), bit 20 `SMEP`, bit 21 `SMAP` |
| `EFER` (MSR `0xC000_0080`) | bit 0 `SCE` (`syscall`), bit 8 `LME`, bit 10 `LMA`, bit 11 `NXE` |

Dos formas de hablar con dispositivos:

- **Puertos de E/S**: un espacio de 64 K direcciones separado de la memoria,
  accedido con `in`/`out`. Lo usan el PIC (`0x20`, `0xA0`), el teclado (`0x60`),
  el puerto serie (`0x3F8`). En Rust: `x86_64::instructions::port::Port`.
- **MMIO** (*memory-mapped I/O*): los registros del dispositivo aparecen en
  direcciones físicas. El buffer VGA en `0xb8000` es el primer ejemplo; el APIC,
  el HPET y las placas PCI usan lo mismo.

### 4. Segmentación y GDT en modo largo

En 64 bits la segmentación quedó casi muerta: la base y el límite de `CS`, `DS`,
`ES` y `SS` se ignoran (la memoria es plana). Lo que sobrevive:

- El **nivel de privilegio** actual (CPL) es el campo RPL del selector cargado en `CS`.
- El bit **L** del descriptor de código indica código de 64 bits.
- `FS` y `GS` conservan una base, fijada por MSR; se usa para datos por CPU
  (etapa 10) y para el TLS de los programas.
- El **TSS**, que se describe con un descriptor especial dentro de la GDT.

Un descriptor de segmento ocupa 8 bytes. Los bits relevantes en 64 bits:

| Bits | Campo | Significado |
|---|---|---|
| 41 | RW | Código: legible; datos: escribible |
| 43 | E | 1 = código, 0 = datos |
| 44 | S | 1 = segmento normal, 0 = de sistema (TSS) |
| 45–46 | DPL | Privilegio del descriptor (0 kernel, 3 usuario) |
| 47 | P | Presente |
| 53 | L | Código de 64 bits |
| 55 | G | Granularidad (irrelevante en 64 bits) |

Un **selector** (lo que se carga en `CS`, `SS`, etc.) es un índice dentro de la
GDT, no una dirección:

```
 15                         3   2   1  0
┌────────────────────────────┬────┬──────┐
│           índice           │ TI │ RPL  │   TI = 0: GDT, 1: LDT
└────────────────────────────┴────┴──────┘
```

La GDT que arma [gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs) queda así:

| Índice | Selector | Descriptor |
|---|---|---|
| 0 | — | Nulo (obligatorio) |
| 1 | `0x08` | Código de kernel, DPL 0, L = 1 |
| 2 | `0x10` | Datos de kernel, DPL 0 |
| 3 | `0x1B` (`0x18 \| 3`) | Datos de usuario, DPL 3 |
| 4 | `0x23` (`0x20 \| 3`) | Código de usuario, DPL 3, L = 1 |
| 5–6 | `0x28` | TSS (los descriptores de sistema ocupan 16 bytes en 64 bits) |

El orden datos-de-usuario antes que código-de-usuario no es casual: lo exige
`sysret` (etapa 11).

### 5. El TSS y la IST

En 64 bits el TSS ya no sirve para cambiar de tarea por hardware. Es solo una
tabla de pilas:

| Offset | Campo | Uso |
|---|---|---|
| `0x04` | `RSP0` | Pila que carga el CPU al pasar de ring 3 a ring 0 (etapa 11) |
| `0x0C`, `0x14` | `RSP1`, `RSP2` | Rings 1 y 2, no se usan |
| `0x24`–`0x54` | `IST1`–`IST7` | Siete pilas alternativas para interrupciones elegidas |
| `0x66` | Base del mapa de E/S | Permisos de puertos por proceso; no se usa |

Una entrada de la IDT puede pedir "usá la pila ISTn", y el CPU cambia de pila
**siempre**, aunque ya esté en ring 0. Para eso existe: si el kernel desborda su
pila, el page fault resultante no puede apilar su marco (la pila no sirve), eso
escala a double fault, y si el double fault también usara la pila rota, el
resultado sería un triple fault y el reinicio de la máquina. Con
`DOUBLE_FAULT_IST_INDEX`, el double fault corre sobre una pila sana de 20 KiB y
puede al menos informar.

Detalle: en el crate `x86_64` el índice 0 de `interrupt_stack_table`
corresponde a `IST1` del hardware (el valor 0 en la IDT significa "sin IST").

### 6. Interrupciones y excepciones

Hay 256 **vectores**. Los 0–31 los reserva Intel para excepciones del CPU; del 32
en adelante son libres (hardware, IPI, syscalls por `int`).

Las excepciones se clasifican según a dónde apunta el `rip` guardado:

| Clase | `rip` guardado | ¿Se puede retomar? | Ejemplos |
|---|---|---|---|
| **Fault** | La instrucción que falló | Sí, se reintenta | `#DE` (0), `#UD` (6), `#GP` (13), `#PF` (14) |
| **Trap** | La instrucción siguiente | Sí, se continúa | `#BP` (3, `int3`), `#OF` (4) |
| **Abort** | No confiable | No | `#DF` (8), `#MC` (18) |

Algunas apilan además un **código de error**: `#DF` (8, siempre 0), `#TS` (10),
`#NP` (11), `#SS` (12), `#GP` (13), `#PF` (14), `#AC` (17), `#CP` (21),
`#VC` (29), `#SX` (30). Por eso en [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs) esos
handlers tienen un segundo parámetro.

**Entrada de la IDT** (16 bytes):

```
 byte 0-1   offset del handler, bits 0-15
 byte 2-3   selector de código (0x08)
 byte 4     bits 0-2: índice IST (0 = ninguno)
 byte 5     bits 0-3: tipo (0xE interrupt gate, 0xF trap gate)
            bits 5-6: DPL (quién puede invocarla con `int n`)
            bit 7: presente
 byte 6-7   offset, bits 16-31
 byte 8-11  offset, bits 32-63
 byte 12-15 reservado
```

La diferencia entre *interrupt gate* y *trap gate*: la primera pone `IF = 0` al
entrar, la segunda no. El crate `x86_64` usa interrupt gates por defecto, así que
**todos tus handlers corren con las interrupciones deshabilitadas**.

**Qué hace el CPU cuando llega una interrupción** (en modo largo):

```
 1. Si la entrada tiene IST, o hay cambio de privilegio, cambia de pila.
 2. Alinea rsp a 16 bytes.
 3. Apila:                         ┌──────────────┐  ← rsp anterior (alineado)
                                   │ SS           │
                                   │ RSP          │
                                   │ RFLAGS       │
                                   │ CS           │
                                   │ RIP          │
                                   │ código error │  (solo algunas excepciones)
                                   └──────────────┘  ← rsp al entrar al handler
 4. Si es interrupt gate, IF = 0.
 5. Salta al handler.
```

El handler termina con `iretq`, que desapila `RIP`, `CS`, `RFLAGS`, `RSP` y `SS`
(y con eso restaura también `IF`). El código de error lo tiene que quitar el
handler antes del `iretq`. La convención `extern "x86-interrupt"` hace todo eso
por vos: guarda los registros que el handler use, recibe el marco como
`InterruptStackFrame` y emite el `iretq`.

**Double y triple fault.** Si mientras el CPU entrega una excepción ocurre otra
de ciertas combinaciones (por ejemplo, un page fault al intentar apilar el marco
de un page fault), se genera `#DF`. Si falla la entrega del `#DF`, es triple
fault: el CPU se reinicia. En QEMU, `-d int,cpu_reset -no-reboot` muestra la
secuencia exacta.

### 7. El PIC 8259

Dos chips en cascada: el maestro atiende IRQ 0–7 y el esclavo IRQ 8–15, colgado
de la línea IRQ 2 del maestro.

| IRQ | Dispositivo típico |
|---|---|
| 0 | PIT (timer) |
| 1 | Teclado PS/2 |
| 2 | Cascada al esclavo |
| 4 | COM1 |
| 8 | RTC |
| 12 | Mouse PS/2 |
| 14, 15 | IDE |

Por herencia del IBM PC, el BIOS deja el maestro en los vectores 8–15, que
**coinciden con excepciones** (el timer llegaría como un double fault). Por eso
se reprograma con la secuencia de inicialización (ICW1 a ICW4) para que use
32–47:

| Paso | Puerto maestro / esclavo | Valor | Significado |
|---|---|---|---|
| ICW1 | `0x20` / `0xA0` | `0x11` | Iniciar, habrá ICW4 |
| ICW2 | `0x21` / `0xA1` | `32` / `40` | Vector base |
| ICW3 | `0x21` / `0xA1` | `0x04` / `0x02` | Maestro: esclavo en IRQ 2. Esclavo: su identidad |
| ICW4 | `0x21` / `0xA1` | `0x01` | Modo 8086 |

Eso hace `ChainedPics::initialize()` en `main.rs`. Después:

- **EOI**: el handler escribe `0x20` en el puerto de comando. Si la IRQ vino del
  esclavo, hay que avisar a los dos. Sin EOI, el PIC no entrega más
  interrupciones de esa prioridad o menor.
- **Máscara** (IMR): escribir en `0x21`/`0xA1` un bit por IRQ para silenciarla.
- **IRQ espurias**: el PIC puede generar una IRQ 7 (o 15) falsa. No lleva EOI
  (o, si vino del esclavo, solo al maestro).

El PIT queda programado por el BIOS a su divisor máximo (65 536), es decir
1 193 182 / 65 536 ≈ 18,2 interrupciones por segundo. Lo vas a reprogramar en la
etapa 06.

### 8. Teclado PS/2

El controlador 8042 expone un puerto de datos (`0x60`) y uno de estado (`0x64`).
Con cada tecla genera IRQ 1, y el handler **debe** leer `0x60`: si no lo lee, el
controlador no envía la siguiente.

Lo que se lee es un *scancode* del set 1: una tecla apretada produce el código
*make* (por ejemplo `0x1E` para la A) y al soltarla el *break*, que es el mismo
con el bit 7 en 1 (`0x9E`). Las teclas extendidas llevan el prefijo `0xE0`. El
crate `pc-keyboard` arma esa máquina de estados y aplica la distribución del
teclado (`Us104Key`).

### 9. VGA en modo texto

`0xb8000` es una matriz de 80 × 25 celdas de 2 bytes:

```
 byte 0: código de carácter (página de códigos 437)
 byte 1: atributo   bit 7   | bits 6-4 | bits 3-0
                    parpadeo| fondo    | frente
```

El amarillo sobre negro del proyecto es el atributo `0x0E`. Las escrituras pasan
por `Volatile` porque, para el compilador, son escrituras a memoria que nunca se
lee y podría eliminarlas. `volatile` le prohíbe eliminarlas o reordenarlas entre
sí. Es la misma regla que vas a aplicar a todo registro MMIO.

### 10. Recorrido de `_start`

```rust
println!("{}", WELCOME);               // 1. VGA ya funciona: identidad en el primer MiB
processor::gdt::init();                // 2. GDT + TSS: la IST tiene que existir antes que la IDT la use
processor::idt::init_idt();            // 3. desde acá, una excepción tiene handler
unsafe { PICS.lock().initialize() };   // 4. remapear antes de habilitar, o el timer cae en el vector 8
interrupts::enable();                  // 5. sti
shell::run_shell();                    // 6. bucle principal
```

El orden importa: invertir 2 y 3 haría que la entrada del double fault apunte a
un índice IST que el CPU todavía no conoce; invertir 4 y 5 haría que el primer
tick del timer se interprete como double fault.

### 11. Dos errores de concurrencia que ya están en el código

**`print!` y el deadlock.** `_print` toma `WRITER.lock()` con las interrupciones
habilitadas. Si un handler imprime mientras la shell tiene ese lock, el handler
gira para siempre esperando un lock que su propio núcleo tiene tomado. Se
corrige en la etapa 01 envolviendo la escritura en `without_interrupts`.

**La carrera del `hlt`.** En [shell.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/shell.rs):

```rust
without_interrupts(|| c_opt = INPUT_BUFFER.lock().pop());  // (a) el buffer está vacío
// ← si la tecla llega justo acá, el handler la encola...
x86_64::instructions::hlt();                               // (b) ...y el CPU se duerme igual
```

La tecla queda esperando hasta la próxima interrupción, que con el PIT a 18 Hz
puede tardar hasta 55 ms. La solución clásica es revisar con las interrupciones
deshabilitadas y dormir con `sti; hlt` en una sola secuencia: `sti` recién tiene
efecto después de la instrucción siguiente, así que no hay ventana entre las
dos. En Rust: `x86_64::instructions::interrupts::enable_and_hlt()`. Es el mismo
problema que en la etapa 08 vas a llamar *despertar perdido*.

## Práctica guiada

No hay código nuevo, pero sí experimentos para ver la teoría funcionando:

1. **Mirar la máquina por dentro.** Correr con `-monitor stdio` (agregándolo a
   `run-args` en [Cargo.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/Cargo.toml), en lugar de `-serial stdio`) y
   ejecutar `info registers`: ubicar `CR0`, `CR3`, `CR4`, `EFER`, la `GDT` y la
   `IDT`, y verificar que los valores coinciden con lo explicado.
2. **Provocar cada clase de excepción**: `int3` (trap), una división por cero con
   `core::hint::black_box` para que el compilador no la detecte (fault), y una
   escritura en `0xdeadbeef000` (page fault). Observar el `rip` guardado en cada
   caso y compararlo con `objdump -d` del binario.
3. **Ver el triple fault**: comentar `init_idt()` y provocar un `int3`. Con
   `-d int,cpu_reset -no-reboot`, QEMU muestra la cadena de excepciones.
4. **Desbordar la pila** con una recursión infinita y verificar que entra el
   handler de double fault. Después quitar `set_stack_index` y ver el triple fault.
5. **Contar ticks**: un `AtomicU64` incrementado en `timer_interrupt_handler`,
   impreso cada 18 ticks: debería aparecer aproximadamente una vez por segundo.

## Cómo probarlo

Esta lección está aprobada si podés hacer los cinco experimentos y explicar cada
resultado sin mirar el texto.

## Errores típicos

- Pensar que en 64 bits la GDT "no sirve": sin ella no hay privilegios ni TSS.
- Creer que `cli` protege contra otro núcleo: solo afecta al núcleo que la ejecuta.
- Confundir IRQ (número de línea del PIC) con vector (índice de la IDT).
- Olvidar que los handlers del crate `x86_64` corren con `IF = 0`: un handler
  largo atrasa todas las demás interrupciones.

## Ejercicios

### Básicos

1. Decodificar a mano el selector `0x23`: índice, tabla y RPL.
2. Cambiar el color de la consola y explicar qué bits del atributo cambiaste.
3. Agregar un comando `ticks` a la shell que muestre el contador del experimento 5.

### Intermedios

4. Escribir una función que lea el registro IDTR con `sidt` y recorra la IDT
   imprimiendo, para los vectores 0–34, la dirección del handler, el tipo de
   compuerta y el índice IST.
5. Corregir la carrera del `hlt` en la shell con `enable_and_hlt` y explicar por
   qué ya no hay ventana.
6. Recargar también `SS` y `DS` con `data_selector` en `gdt::init()` y explicar
   qué valor tenían antes (lo deja el bootloader).

### Avanzados

7. Enmascarar el teclado en el PIC (IMR) desde la shell y volver a habilitarlo
   con un comando que llegue por otra vía (por ejemplo, después de N ticks).
8. Escribir un handler genérico que sepa qué vector se disparó, generando con una
   macro un stub por vector. Es lo que necesitará la etapa 05.

## Autoevaluación

1. ¿Por qué se deshabilita la *red zone* en el kernel y no en un programa de usuario?
   <details><summary>Respuesta</summary>Porque en el kernel las interrupciones
   llegan sobre la misma pila y el CPU apila su marco justo debajo de
   <code>rsp</code>, pisando los 128 bytes de la red zone. En usuario, la
   interrupción cambia a la pila de kernel (RSP0 del TSS) y la pila de usuario no se toca.</details>
2. ¿Qué diferencia hay entre el `rip` guardado en un fault y en un trap?
   <details><summary>Respuesta</summary>En un fault apunta a la instrucción que
   falló, que se reintenta al volver; en un trap, a la siguiente. Por eso un
   handler de fault que retorna sin corregir la causa entra en un bucle infinito.</details>
3. ¿Para qué sirve la IST si el kernel ya tiene una pila?
   <details><summary>Respuesta</summary>Para manejar excepciones cuando la pila
   actual no es utilizable (desbordamiento). El CPU cambia a la pila IST
   incondicionalmente, aun sin cambio de privilegio.</details>
4. ¿Qué pasaría si se habilitaran las interrupciones sin remapear el PIC?
   <details><summary>Respuesta</summary>El timer (IRQ 0) llegaría en el vector 8
   y se manejaría como un double fault; el teclado, en el 9, etc.</details>
5. ¿Qué pasa si el handler del timer no envía EOI?
   <details><summary>Respuesta</summary>El PIC considera que la IRQ 0 sigue en
   servicio y no entrega más interrupciones de esa prioridad ni de menor
   prioridad: el timer y el teclado dejan de llegar.</details>
6. ¿Por qué el buffer VGA se escribe con `volatile`?
   <details><summary>Respuesta</summary>Porque el compilador no sabe que esa
   memoria la lee el hardware de video; ve escrituras que nunca se leen y podría
   eliminarlas o combinarlas.</details>
7. ¿Por qué `sti; hlt` no tiene la carrera que tiene "revisar, después `hlt`"?
   <details><summary>Respuesta</summary>Porque <code>sti</code> habilita las
   interrupciones recién después de ejecutar la instrucción siguiente. Una
   interrupción pendiente se entrega ya con el CPU en <code>hlt</code>, y lo
   despierta.</details>
8. ¿Qué índice de la GDT y qué RPL tiene el selector `0x10`?
   <details><summary>Respuesta</summary>0x10 = 0b10000: índice 2, TI 0, RPL 0.
   Es el segmento de datos de kernel.</details>

## Listo cuando

- [ ] Podés dibujar de memoria la pila al entrar a un handler.
- [ ] Hiciste los cinco experimentos de la práctica guiada.
- [ ] Sabés dónde están y cómo se corrigen los dos errores de concurrencia.

## Bibliografía

### Esencial

- **Philipp Oppermann, *Writing an OS in Rust*** (2.ª edición, `os.phil-opp.com`).
  Posts *A Freestanding Rust Binary* a *Hardware Interrupts*. Es el texto del que
  deriva este código.
- **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual*, Vol. 3A**,
  capítulos *Protected-Mode Memory Management* (segmentación, descriptores),
  *Interrupt and Exception Handling* (IDT, tipos de excepción, marco de pila en
  64 bits) y *Task Management* (formato del TSS de 64 bits).
- **Remzi y Andrea Arpaci-Dusseau, *Operating Systems: Three Easy Pieces***
  (`ostep.org`, gratuito), capítulo *Mechanism: Limited Direct Execution*.

### Complementaria

- **AMD, *AMD64 Architecture Programmer's Manual*, Vol. 2: System Programming**,
  capítulos sobre segmentación, interrupciones y la entrada en modo largo. En
  varios puntos es más claro que el de Intel.
- **Russ Cox, Frans Kaashoek, Robert Morris, *xv6: a simple, Unix-like teaching
  operating system*** (MIT, gratuito), capítulos *Operating system organization*
  y *Traps and system calls*.
- **Intel, *8259A Programmable Interrupt Controller* (hoja de datos)**: la
  secuencia ICW/OCW completa.
- **OSDev Wiki** (`wiki.osdev.org`): páginas *8259 PIC*, *Interrupt Descriptor
  Table*, *Global Descriptor Table*, *Task State Segment*, *Exceptions*,
  *PS/2 Keyboard*, *Text Mode Cursor*.
- ***The Embedonomicon*** (`docs.rust-embedded.org/embedonomicon`): cómo se arma
  un binario Rust sin `std` desde cero, con el linker y el punto de entrada.
- **Michael Matz, Jan Hubička, Andreas Jaeger, Mark Mitchell (eds.), *System V
  Application Binary Interface, AMD64 Architecture Processor Supplement***:
  sección sobre la red zone y la convención de llamadas.

### Código para leer

- Repositorio `phil-opp/blog_os`, ramas `post-05` a `post-07`: la versión
  original de los archivos de este proyecto.
- Crate `x86_64` (`docs.rs/x86_64`): módulos `structures::idt`,
  `structures::gdt` y `structures::tss`. Leer cómo representa cada formato de
  bits explicado arriba.
- Crate `pic8259`: menos de 200 líneas con la secuencia de inicialización completa.


---

<a id="lec-01"></a>

# 01 — Base: puerto serie, logging, tests y correcciones

> **Prerrequisitos:** lección [00](#lec-00) · **Archivos que vas a tocar:**
> [main.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/main.rs), [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs),
> [vga.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/drivers/vga_drivers/vga.rs), `src/drivers/serial.rs` (nuevo),
> `src/lib.rs` (nuevo), [Cargo.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/Cargo.toml), `tests/` (nuevo) ·
> **Dificultad:** ★☆☆

## Objetivos de aprendizaje

Al terminar vas a poder:

- Programar un UART 16550 por puertos de E/S y explicar qué hace cada registro.
- Explicar por qué un spinlock compartido con un handler de interrupción produce
  deadlock, y cómo evitarlo.
- Clasificar las excepciones de x86_64 en *faults*, *traps* y *aborts*, y saber
  cuáles pueden retornar.
- Escribir tests que corren dentro de QEMU y terminan solos con un código de salida.
- Depurar el kernel con GDB y con las trazas de QEMU (`-d int`, `-no-reboot`).

## Lectura previa

1. **Oppermann, *Writing an OS in Rust***, posts *Testing* y *CPU Exceptions*.
   El primero es casi exactamente lo que vas a hacer en los pasos 5 y 2; el
   segundo explica el `InterruptStackFrame` que ya usás en
   [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs).
2. **Intel SDM Vol. 3A**, capítulo *Interrupt and Exception Handling*, secciones
   *Exception Classifications* y la tabla *Protected-Mode Exceptions and
   Interrupts*. Leer la clasificación, no todo el capítulo: es la fuente de la
   distinción fault/trap/abort.
3. **OSDev Wiki**, artículo *Serial Ports*. Una página; trae la secuencia de
   inicialización del UART y el significado de cada registro.
4. **The Rust Unstable Book**, entrada `custom_test_frameworks`. Corta, y
   explica qué genera el compilador para `#[test_case]`.

## Teoría

### El UART 16550

El puerto serie COM1 es un UART (*Universal Asynchronous Receiver/Transmitter*)
compatible con el 16550, mapeado en el espacio de E/S a partir de `0x3F8`. Se
habla con él usando las instrucciones `in`/`out` (en Rust, `x86_64::instructions::port::Port`).
Ocupa 8 puertos consecutivos:

| Offset | DLAB = 0 (lectura / escritura) | DLAB = 1 |
|---|---|---|
| +0 | RBR (dato recibido) / THR (dato a transmitir) | DLL: divisor, byte bajo |
| +1 | IER: habilitación de interrupciones | DLM: divisor, byte alto |
| +2 | IIR (identificación de interrupción) / FCR (control de FIFO) | — |
| +3 | LCR: control de línea (bit 7 = DLAB) | — |
| +4 | MCR: control de módem (DTR, RTS, OUT2, loopback) | — |
| +5 | LSR: estado de línea | — |
| +6 | MSR: estado de módem | — |
| +7 | Registro de uso libre (*scratch*) | — |

El bit **DLAB** (*Divisor Latch Access Bit*) del LCR cambia el significado de
los offsets 0 y 1: con DLAB = 1 se escribe el divisor de la velocidad. La
velocidad resultante es `115200 / divisor` baudios.

Del LSR importan dos bits:

| Bit | Nombre | Significado |
|---|---|---|
| 0 | DR (*Data Ready*) | Hay un byte para leer en RBR |
| 5 | THRE (*Transmitter Holding Register Empty*) | Se puede escribir el siguiente byte |

Secuencia de inicialización clásica (la que hace el crate `uart_16550`):

```
IER  ← 0x00   deshabilitar interrupciones del UART
LCR  ← 0x80   DLAB = 1
DLL  ← 0x03   divisor 3 → 38400 baudios
DLM  ← 0x00
LCR  ← 0x03   8 bits, sin paridad, 1 bit de parada (8N1), DLAB = 0
FCR  ← 0xC7   habilitar y limpiar FIFOs, umbral de 14 bytes
MCR  ← 0x0B   DTR + RTS + OUT2
```

Enviar un byte es esperar activamente a que `LSR.THRE == 1` y escribir en THR.
En QEMU la velocidad no importa (el byte llega al instante); en hardware real sí.

¿Por qué serie y no solo VGA? El texto por serie llega al host: no se pierde al
hacer scroll, se puede guardar con `> log.txt`, buscar con `grep` y comparar
entre ejecuciones. Es además la única salida que funciona antes de tener
consola gráfica y la que usan los tests.

### Deadlock con interrupciones

`spin::Mutex` es un spinlock: `lock()` gira hasta que el flag queda libre. Ahora
mirá esta secuencia en un único núcleo:

```
  shell (código normal)            CPU                 handler del timer
  ─────────────────────            ───                 ─────────────────
  WRITER.lock()  ✔ tomado
  escribiendo...
                                   ← IRQ 0 llega
                                                       WRITER.lock()
                                                       gira... gira...
                                                       (la shell nunca vuelve
                                                        a correr hasta que el
                                                        handler termine)
```

Es un deadlock con un único hilo involucrado. La regla general: **todo lock que
pueda tomar un handler de interrupción debe tomarse, en el código normal, con
las interrupciones deshabilitadas.** `without_interrupts` hace exactamente eso:
lee `RFLAGS.IF`, ejecuta `cli`, corre el cierre, y ejecuta `sti` solo si `IF`
estaba en 1 al entrar. Esa restauración condicional importa: si ya estabas con
interrupciones deshabilitadas, no las tiene que habilitar. En la lección 08 esto
se convierte en un tipo propio, `IrqSpinLock`.

### Excepciones: faults, traps y aborts

El CPU clasifica cada excepción según **qué dirección guarda** en el marco de
interrupción y si se puede continuar:

| Clase | RIP guardado | ¿Se puede retornar? | Ejemplos |
|---|---|---|---|
| Fault | La instrucción que falló | Sí, y se reintenta la misma instrucción | `#DE`, `#UD`, `#GP`, `#PF` |
| Trap | La instrucción siguiente | Sí, continúa después | `#BP` (`int3`), `#OF` (`into`) |
| Abort | No confiable | No | `#DF`, `#MC` |

Consecuencia directa: un handler de *fault* que solo imprime y retorna produce
un bucle infinito, porque el CPU vuelve a ejecutar la instrucción que falló, que
vuelve a fallar. Para un page fault eso es útil *si el handler arregló la causa*
(mapeó la página, lección 11); para una división por cero nunca hay nada que
arreglar. Hasta que haya procesos que matar, todo fault que no sea recuperable
termina en `panic!`.

Las excepciones que usa hoy [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs):

| Vector | Mnemónico | Clase | Código de error |
|---|---|---|---|
| 0 | `#DE` divide error | Fault | No |
| 1 | `#DB` debug | Fault o trap | No |
| 2 | NMI | Interrupción | No |
| 3 | `#BP` breakpoint | Trap | No |
| 4 | `#OF` overflow | Trap | No |
| 5 | `#BR` bound range | Fault | No |
| 6 | `#UD` invalid opcode | Fault | No |
| 7 | `#NM` device not available | Fault | No |
| 8 | `#DF` double fault | Abort | Sí (siempre 0) |
| 10 | `#TS` invalid TSS | Fault | Sí |
| 11 | `#NP` segment not present | Fault | Sí |
| 12 | `#SS` stack-segment fault | Fault | Sí |
| 13 | `#GP` general protection | Fault | Sí |
| 14 | `#PF` page fault | Fault | Sí |
| 16 | `#MF` x87 FP error | Fault | No |
| 17 | `#AC` alignment check | Fault | Sí |
| 18 | `#MC` machine check | Abort | No |
| 19 | `#XM` SIMD FP | Fault | No |
| 20 | `#VE` virtualization | Fault | No |

Los vectores con código de error tienen una firma distinta en Rust
(`extern "x86-interrupt" fn(InterruptStackFrame, u64)`); si te equivocás, el
crate `x86_64` no compila, porque la IDT tipa cada entrada.

### Qué pasa en la pila cuando llega una excepción

En modo largo, al entrar a un handler el CPU, en este orden: (opcionalmente)
cambia de pila (IST o `TSS.rsp0` si viene de ring 3), alinea `RSP` a 16 bytes y
apila:

```
           ┌────────────────────┐  ← RSP antes (alineado a 16)
           │ SS                 │
           │ RSP interrumpido   │
           │ RFLAGS             │
           │ CS                 │
           │ RIP                │  ← fault: instrucción que falló
           │ código de error    │  ← solo algunos vectores
           └────────────────────┘  ← RSP al entrar al handler
```

`iretq` desapila los cinco valores (el código de error lo tiene que descartar el
handler; la ABI `x86-interrupt` lo hace por vos). En 64 bits `SS:RSP` se apila
siempre, aunque no cambie el privilegio.

### Double fault y triple fault

Si mientras el CPU intenta invocar el handler de una excepción ocurre otra (por
ejemplo, la pila está desbordada y apilar el marco provoca un page fault), se
genera `#DF`. Si al invocar el handler de `#DF` ocurre otra excepción, es un
*triple fault*: el CPU se reinicia. Por eso el double fault usa una pila
separada de la IST (ya configurada en [gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs)). En
QEMU, `-no-reboot` convierte el reinicio en una detención, y `-d int` imprime
cada excepción con el estado de los registros, así ves cuál fue la primera.

### Tests en un kernel `no_std`

El *test harness* estándar de Rust depende de `std` (hilos, salida por consola,
`process::exit`). El feature `custom_test_frameworks` lo reemplaza: el
compilador junta todas las funciones marcadas con `#[test_case]` en un slice y
se las pasa a la función que indiques en `#![test_runner(...)]`. Con
`#![reexport_test_harness_main = "test_main"]` esa función generada queda
accesible con un nombre que podés llamar desde tu punto de entrada.

Para que QEMU termine solo con un resultado, se usa el dispositivo
`isa-debug-exit`: al escribir un valor `v` en su puerto, QEMU sale con código
`(v << 1) | 1`. Nunca puede devolver 0, por eso `bootimage` permite declarar
qué código cuenta como éxito:

| Valor escrito | Código de salida de QEMU | Significado elegido |
|---|---|---|
| `0x10` | 33 | Éxito |
| `0x11` | 35 | Fallo |

Los tests de integración (carpeta `tests/`) son crates separados que enlazan
contra tu kernel como biblioteca. Por eso hace falta partir el proyecto en
`lib.rs` (todo el kernel) + `main.rs` (solo el punto de entrada).

### Por qué `BootInfo`

El bootloader deja en memoria una estructura `BootInfo` y le pasa al kernel un
puntero en `rdi` (primer argumento según la System V ABI). `_start` sin
argumentos la ignora. La macro `entry_point!` define `_start` por vos, verifica
en tiempo de compilación que la función tenga la firma
`fn(&'static BootInfo) -> !`, y te da el mapa de memoria que necesita la
lección 02.

## Práctica guiada

### Paso 1. Punto de entrada con `BootInfo`

```rust
use bootloader::{entry_point, BootInfo};

entry_point!(kernel_main);

fn kernel_main(boot_info: &'static BootInfo) -> ! {
    kernel_ptechos::init();              // GDT, IDT, PIC, sti
    println!("{}", WELCOME);
    #[cfg(test)]
    test_main();
    shell::run_shell();
    kernel_ptechos::hlt_loop();
}
```

Quitá el `#[no_mangle] pub extern "C" fn _start()` actual: lo define la macro.

### Paso 2. Driver serie

`src/drivers/serial.rs`:

```rust
use lazy_static::lazy_static;
use spin::Mutex;
use uart_16550::SerialPort;

lazy_static! {
    pub static ref SERIAL1: Mutex<SerialPort> = {
        let mut port = unsafe { SerialPort::new(0x3F8) };
        port.init();
        Mutex::new(port)
    };
}

#[doc(hidden)]
pub fn _serial_print(args: core::fmt::Arguments) {
    use core::fmt::Write;
    x86_64::instructions::interrupts::without_interrupts(|| {
        SERIAL1.lock().write_fmt(args).expect("falló la escritura serie");
    });
}

#[macro_export]
macro_rules! serial_print {
    ($($arg:tt)*) => ($crate::drivers::serial::_serial_print(format_args!($($arg)*)));
}

#[macro_export]
macro_rules! serial_println {
    () => ($crate::serial_print!("\n"));
    ($($arg:tt)*) => ($crate::serial_print!("{}\n", format_args!($($arg)*)));
}
```

Como ejercicio de comprensión, escribí después tu propio `SerialPort` con
`Port<u8>` siguiendo la tabla de la teoría, y compará con el crate.

El panic handler escribe en los dos lados:

```rust
#[panic_handler]
fn panic(info: &PanicInfo) -> ! {
    x86_64::instructions::interrupts::disable();
    serial_println!("[PANIC] {}", info);
    println!("{}", info);
    hlt_loop();
}
```

Deshabilitar interrupciones primero evita que un handler intente imprimir
mientras el panic tiene el lock.

### Paso 3. Corregir el deadlock de `print!`

En [vga.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/drivers/vga_drivers/vga.rs):

```rust
pub fn _print(args: fmt::Arguments) {
    use core::fmt::Write;
    x86_64::instructions::interrupts::without_interrupts(|| {
        WRITER.lock().write_fmt(args).unwrap();
    });
}
```

Detalle: si un panic ocurre *mientras* `WRITER` está tomado (por ejemplo, un
fault dentro de `write_fmt`), el panic handler se cuelga intentando imprimir.
Una mejora posible es que el panic use `WRITER.try_lock()` o fuerce el
desbloqueo (`force_unlock`) sabiendo que ya nadie más va a correr.

### Paso 4. Corregir los handlers de excepciones

```rust
pub fn hlt_loop() -> ! {
    loop { x86_64::instructions::hlt(); }
}

extern "x86-interrupt" fn invalid_opcode_handler(frame: InterruptStackFrame) {
    panic!("EXCEPTION: INVALID OPCODE\n{:#?}", frame);
}

extern "x86-interrupt" fn general_protection_fault_handler(
    frame: InterruptStackFrame, error_code: u64,
) {
    // Para #GP el código de error es un selector de segmento, o 0.
    panic!("EXCEPTION: #GP, error = {:#x}\n{:#?}", error_code, frame);
}
```

- Pasar a `panic!` todos los faults: `#DE`, `#BR`, `#UD`, `#NM`, `#TS`, `#NP`,
  `#SS`, `#GP`, `#PF`, `#MF`, `#AC`, `#XM`, `#VE` y los de seguridad.
- Solo `#BP`, `#DB` y `#OF` (traps) retornan.
- Reemplazar todos los `loop {}` por `hlt_loop()`.
- `default_interrupt_handler` sin EOI se resuelve en la lección 05.

### Paso 5. Tests en QEMU

En `lib.rs`:

```rust
#![no_std]
#![cfg_attr(test, no_main)]
#![feature(custom_test_frameworks)]
#![test_runner(crate::test_runner)]
#![reexport_test_harness_main = "test_main"]

pub trait Testable { fn run(&self); }

impl<T: Fn()> Testable for T {
    fn run(&self) {
        serial_print!("{}...\t", core::any::type_name::<T>());
        self();
        serial_println!("[ok]");
    }
}

pub fn test_runner(tests: &[&dyn Testable]) {
    serial_println!("Corriendo {} tests", tests.len());
    for t in tests { t.run(); }
    exit_qemu(QemuExitCode::Success);
}

pub fn test_panic_handler(info: &PanicInfo) -> ! {
    serial_println!("[failed]\n{}", info);
    exit_qemu(QemuExitCode::Failed);
    hlt_loop();
}

#[repr(u32)]
pub enum QemuExitCode { Success = 0x10, Failed = 0x11 }

pub fn exit_qemu(code: QemuExitCode) {
    use x86_64::instructions::port::Port;
    unsafe { Port::<u32>::new(0xf4).write(code as u32); }
}
```

En [Cargo.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/Cargo.toml):

```toml
[package.metadata.bootimage]
run-args  = ["-serial", "stdio"]
test-args = ["-device", "isa-debug-exit,iobase=0xf4,iosize=0x04",
             "-serial", "stdio", "-display", "none"]
test-success-exit-code = 33   # (0x10 << 1) | 1
test-timeout = 60
```

Tests que *deben* hacer panic (por ejemplo, el de desbordamiento de pila) van
como test de integración con `harness = false` en Cargo.toml, de modo que el
propio archivo define `_start` y un panic handler que reporta **éxito**:

```toml
[[test]]
name = "stack_overflow"
harness = false
```

### Paso 6. Logging con niveles

```rust
#[derive(Clone, Copy, PartialEq, PartialOrd)]
pub enum Level { Error, Warn, Info, Debug, Trace }

pub static MAX_LEVEL: AtomicU8 = AtomicU8::new(Level::Info as u8);

#[macro_export]
macro_rules! log {
    ($lvl:expr, $($arg:tt)*) => {
        if ($lvl as u8) <= $crate::log::MAX_LEVEL.load(core::sync::atomic::Ordering::Relaxed) {
            $crate::serial_println!("[{:5}] {}", $crate::log::name($lvl), format_args!($($arg)*));
        }
    };
}
```

Alternativa: implementar el trait `log::Log` del crate `log` (que es `no_std`) y
usar `info!`, `warn!`, etc. del ecosistema. Más adelante el prefijo suma
timestamp (lección 06) y número de CPU (lección 10).

### Paso 7. Mejorar la shell (opcional)

Separar comando y argumentos con `split_whitespace` sobre un `&str` construido
desde el buffer, una tabla `&[(&str, fn(&[&str]))]` de comandos, y backspace que
borre en pantalla (el driver VGA necesita un método que retroceda la columna).
Con heap (lección 04) se simplifica mucho.

### Paso 8. Depuración con GDB

```bash
qemu-system-x86_64 -drive format=raw,file=target/x86_64-hft/debug/bootimage-kernel_ptechos.bin \
    -serial stdio -s -S -no-reboot -d int,cpu_reset
gdb target/x86_64-hft/debug/kernel_ptechos
(gdb) target remote :1234
(gdb) hbreak kernel_main
(gdb) continue
```

- `-s` abre el gdbstub en `:1234`; `-S` arranca con el CPU detenido.
- Usar `hbreak` (breakpoint por hardware) y no `break` al principio: cuando QEMU
  arranca detenido el kernel todavía no está en memoria, y el bootloader pisa el
  `int3` que GDB escribió.
- El proyecto ya trae una configuración de VS Code con LLDB que hace lo mismo
  (ver [README.md](https://github.com/PTechSoftware/hft_kernel/blob/main/README.md)).

## Cómo probarlo

- `cargo run` muestra los logs en la terminal del host.
- `cargo test` abre QEMU sin ventana, corre los tests y termina con código 0.
- Un test que ejecuta `x86_64::instructions::interrupts::int3()` y continúa.
- Un test de integración que provoca un desbordamiento de pila con recursión
  infinita y verifica que entra al handler de double fault.
- Mantener una tecla apretada mientras el kernel imprime en bucle: no debe colgarse.

## Errores típicos

- Triple fault (QEMU reinicia en bucle): casi siempre es una excepción sin
  handler válido o con la pila rota. `-d int -no-reboot` muestra cuál fue.
- Los tests se cuelgan en vez de fallar: falta `test-timeout` o el panic handler
  de test no llama a `exit_qemu`.
- El test de desbordamiento de pila no termina: la recursión fue optimizada a un
  bucle. Usar `volatile::Volatile::new(0).read()` después de la llamada recursiva
  para impedir la optimización de cola.
- Escribir en el puerto `0xf4` con tamaño distinto al declarado en `iosize`.
- Imprimir dentro de un handler con un `Mutex` que el código normal toma con
  interrupciones habilitadas (es el bug del paso 3, en otro lugar).

## Ejercicios

### Básicos

1. Escribí tu propio driver UART sin el crate `uart_16550`, usando la tabla de
   registros. Verificá con el bit 5 del LSR antes de cada escritura.
2. Agregá el comando `panic` a la shell, que provoque un panic a propósito, y
   verificá que el mensaje llega por serie.
3. Provocá una división por cero (con `core::hint::black_box` para que el
   compilador no la detecte) y mirá en `-d int` cuántas veces se repite la
   excepción *antes* de corregir el handler.

### Intermedios

1. Implementá la recepción por serie: habilitá la interrupción de dato recibido
   (IER bit 0), conectá IRQ 4 en el PIC y alimentá la shell también desde el
   puerto serie. Así podés usar la shell desde la terminal del host.
2. Escribí un test de integración que verifique que `#BP` retorna y que la
   ejecución sigue en la instrucción siguiente.
3. Hacé que el panic handler imprima un *backtrace* recorriendo la cadena de
   `rbp` (compilando con `-C force-frame-pointers=yes`).

### Avanzados

1. Implementá un *panic dentro de panic*: si el panic handler vuelve a entrar
   (un contador atómico), que no intente imprimir de nuevo y detenga el CPU.
2. Resolvé los símbolos del backtrace: embebé una tabla de direcciones y nombres
   generada en el build con `nm`, y buscá por búsqueda binaria.

## Autoevaluación

1. ¿Qué cambia al poner en 1 el bit 7 del LCR del UART?
   <details><summary>Respuesta</summary>Es el DLAB: los offsets 0 y 1 pasan a ser
   los bytes bajo y alto del divisor de velocidad, en lugar de RBR/THR e IER.</details>

2. ¿Por qué un spinlock puede producir deadlock con un solo hilo?
   <details><summary>Respuesta</summary>Porque un handler de interrupción que
   interrumpe al dueño del lock e intenta tomarlo gira para siempre: el dueño no
   puede volver a ejecutarse hasta que el handler termine.</details>

3. Un handler de `#UD` imprime y retorna. ¿Qué pasa?
   <details><summary>Respuesta</summary>`#UD` es un fault: el RIP guardado apunta
   a la instrucción inválida, `iretq` vuelve a ella y la excepción se repite
   indefinidamente.</details>

4. ¿Por qué `without_interrupts` no simplemente hace `cli` … `sti`?
   <details><summary>Respuesta</summary>Porque si las interrupciones ya estaban
   deshabilitadas al entrar, habilitarlas al salir rompería la sección crítica
   de quien lo llamó. Guarda `RFLAGS.IF` y restaura ese estado.</details>

5. Si escribís `0x10` en el puerto de `isa-debug-exit`, ¿con qué código sale QEMU?
   <details><summary>Respuesta</summary>`(0x10 << 1) | 1 = 33`.</details>

6. ¿Qué es un triple fault y cómo se manifiesta en QEMU?
   <details><summary>Respuesta</summary>Una excepción al intentar invocar el
   handler de double fault. El CPU se reinicia; en QEMU se ve como un reinicio en
   bucle, o una detención con `-no-reboot`.</details>

7. ¿Por qué el double fault tiene su propia pila en la IST?
   <details><summary>Respuesta</summary>Porque la causa típica es una pila de
   kernel desbordada: si el CPU intentara apilar el marco en esa misma pila,
   fallaría de nuevo y terminaría en triple fault.</details>

8. ¿Por qué conviene `hbreak` en lugar de `break` al empezar una sesión de GDB?
   <details><summary>Respuesta</summary>Un breakpoint de software escribe `int3`
   en memoria; si el kernel aún no se cargó, el bootloader lo pisa al copiar la
   imagen. Uno de hardware usa los registros de depuración del CPU y no toca la
   memoria.</details>

## Listo cuando

- [ ] `kernel_main` recibe `BootInfo`.
- [ ] Hay salida serie y el panic se ve en la terminal del host.
- [ ] `cargo test` corre al menos tres tests y sale solo.
- [ ] `print!` es seguro frente a interrupciones.
- [ ] Ningún fault retorna en silencio.

## Bibliografía

### Esencial

- **Philipp Oppermann, *Writing an OS in Rust*** (2.ª edición, `os.phil-opp.com`),
  posts *Testing*, *CPU Exceptions* y *Double Faults*. Implementación casi
  directa de esta lección sobre el mismo `bootloader` 0.9.
- **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual*,
  Vol. 3A**, capítulo *Interrupt and Exception Handling* (secciones *Exception
  Classifications*, *Exception and Interrupt Handling in 64-bit Mode* y
  *Exception and Interrupt Reference*). Fuente definitiva de cada vector, su
  clase y su código de error.
- **OSDev Wiki**, *Serial Ports* y *Exceptions*. Resumen práctico de los
  registros del UART y de la tabla de excepciones.

### Complementaria

- **Texas Instruments, *PC16550D Universal Asynchronous Receiver/Transmitter
  with FIFOs*** (datasheet). Descripción completa de cada registro del UART.
- **The Rust Unstable Book**, `custom_test_frameworks`. Qué genera el
  compilador para `#[test_case]`.
- **The Embedonomicon** (`docs.rust-embedded.org/embedonomicon`), capítulos
  sobre `#[panic_handler]`, el punto de entrada y el linker. Explica qué hace
  falta para un binario `no_std`/`no_main`.
- **QEMU User Documentation**, secciones *GDB usage*, *Invocation* (opciones
  `-d`, `-no-reboot`, `-s`, `-S`) y *QEMU Monitor*.
- **Richard Stallman et al., *Debugging with GDB*** (manual oficial),
  capítulos *Stopping and Continuing* y *Debugging Remote Programs*.
- **Cox, Kaashoek y Morris, *xv6: a simple, Unix-like teaching operating
  system*** (edición RISC-V), capítulo *Traps and system calls*. Otra
  arquitectura, misma idea: cómo se entra y se sale de un handler.

### Papers y artículos

- **Bryan Cantrill y Jeff Bonwick, "Real-world Concurrency"**, ACM Queue, 2008.
  Breve y muy citado; la sección sobre locks e interrupciones aplica tal cual.

### Código para leer

- **Crate `uart_16550`** (`src/port.rs`): ~150 líneas, la inicialización del paso 2.
- **Crate `x86_64`**, módulo `structures::idt`: cómo se tipan las entradas de la
  IDT y la ABI `x86-interrupt`.
- **Linux**, `drivers/tty/serial/8250/8250_early.c`: la consola serie temprana
  de Linux, mismo hardware.


---

<a id="lec-02"></a>

# 02 — Memoria física

> **Prerrequisitos:** lección [01](#lec-01) (necesitás `BootInfo`
> y tests) · **Archivos que vas a tocar:** [memory/mod.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/memory/mod.rs),
> `src/memory/frame.rs` (nuevo), [main.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/main.rs), [shell.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/shell.rs) ·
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


---

<a id="lec-03"></a>

# 03 — Paginación y memoria virtual

> **Prerrequisitos:** lecciones [01](#lec-01) y
> [02](#lec-02) · **Archivos que vas a tocar:**
> [Cargo.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/Cargo.toml), [memory/mod.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/memory/mod.rs),
> `src/memory/paging.rs` (nuevo), [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs),
> [gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs) · **Dificultad:** ★★★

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

Aplicalo también a la pila de double fault de [gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs),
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


---

<a id="lec-04"></a>

# 04 — Heap del kernel

> **Prerrequisitos:** lecciones [02](#lec-02) y [03](#lec-03) ·
> **Archivos que vas a tocar:** [.cargo/config.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/.cargo/config.toml),
> [main.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/main.rs), `src/memory/heap.rs`, `src/memory/allocator/*.rs`,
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

En [.cargo/config.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/.cargo/config.toml):

```toml
[unstable]
build-std = ["core", "compiler_builtins", "alloc"]
build-std-features = ["compiler-builtins-mem"]
```

En [main.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/main.rs) (o `lib.rs`, si ya partiste el crate en la lección 01):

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

Bibliografía general del curso: [recursos.md](#recursos).


---

<a id="lec-05"></a>

# 05 — ACPI y APIC

> **Prerrequisitos:** lecciones [03](#lec-03) (mapeo de MMIO) y
> [04](#lec-04) (listas dinámicas de CPUs y handlers) ·
> **Archivos que vas a tocar:** `src/acpi/*.rs`, `src/processor/apic.rs`,
> `src/processor/ioapic.rs`, [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs) ·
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

El PIC que usa hoy [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs) tiene 15 líneas útiles,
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
versión que fijes en [Cargo.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/Cargo.toml). **Escribí el parser propio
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
tocar [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs). Mientras no tengas `IrqSpinLock`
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

Bibliografía general del curso: [recursos.md](#recursos).


---

<a id="lec-06"></a>

# 06 — Tiempo y timers

> **Prerrequisitos:** lecciones [04](#lec-04) (cola de timers dinámica) y
> [05](#lec-05) (timer del LAPIC, tabla HPET) ·
> **Archivos que vas a tocar:** `src/time/{tsc,pit,hpet,rtc,clock,timer}.rs`,
> `src/processor/apic.rs`, el logger de la lección 01 · **Dificultad:** ★★☆

## Objetivos de aprendizaje

Al terminar vas a poder:

- Distinguir fuente de reloj (*clocksource*) de fuente de eventos (*clockevent*)
  y elegir el dispositivo adecuado para cada una.
- Programar el PIT, leer el HPET y el RTC a nivel de registros.
- Verificar si el TSC es invariante y calibrarlo contra un reloj de frecuencia conocida.
- Convertir ciclos a nanosegundos sin divisiones ni desbordamientos (multiplicador y desplazamiento).
- Calibrar el timer del LAPIC o usar el modo TSC-deadline.
- Implementar una cola de timers y `sleep`, y conocer las alternativas (heap, *timing wheel*).

## Lectura previa

1. **OSDev Wiki, páginas "Programmable Interval Timer", "HPET", "TSC" y
   "CMOS"**. Te dan el mapa de puertos y registros que vas a usar.
2. **Intel SDM Vol. 3B, sección "Time-Stamp Counter"** (dentro del capítulo de
   monitoreo de rendimiento / *Debug, Branch Profile, TSC, and Intel Resource
   Director Technology Features*) y la subsección de **TSC invariante**. Define
   qué garantiza el TSC y qué no.
3. **Thomas Gleixner, Douglas Niehaus, "Hrtimers and Beyond: Transforming the
   Linux Time Subsystems"** (Ottawa Linux Symposium 2006). De ahí vienen los
   conceptos de *clocksource* y *clockevent* que organizan esta lección. Leé las
   secciones de diseño; los detalles de Linux son opcionales.
4. **Robert Love, *Linux Kernel Development*, 3ª ed., capítulo "Timers and Time
   Management"**. Visión general de ticks, `jiffies`, tiempo real y timers.

## Teoría

### Dos preguntas distintas

| Concepto | Pregunta | Interfaz | Ejemplos |
|---|---|---|---|
| Fuente de reloj | ¿Cuánto tiempo pasó? | `read() -> u64` contador creciente | TSC, HPET, (PIT, mal) |
| Fuente de eventos | Avisame en el instante *t* | `program(t)` + interrupción | Timer del LAPIC, HPET, PIT |
| Reloj de pared | ¿Qué fecha y hora es? | Una lectura al arrancar | RTC (CMOS) |

Y dos relojes lógicos que el kernel expone:

- **Monotónico**: nanosegundos desde el arranque. Nunca retrocede. Lo usan los
  timers, el scheduler y TCP.
- **Tiempo real** (*wall clock*): fecha y hora. Puede saltar (si lo ajustás). Se
  calcula como `hora_al_arrancar + monotónico`.

Nunca uses el reloj de pared para medir intervalos.

### El hardware disponible

| Dispositivo | Sirve como | Resolución | Costo de lectura | Comentario |
|---|---|---|---|---|
| PIT (8254) | Evento, calibración | ~838 ns por tick, 1 193 182 Hz | Alto (E/S por puertos) | Siempre presente, contador de 16 bits |
| RTC (CMOS) | Fecha y hora | 1 s | Alto | Para saber la fecha al arrancar |
| HPET | Reloj y evento | ≤ 100 ns | Medio (MMIO sin caché) | Frecuencia informada por el propio dispositivo |
| Timer del LAPIC | Evento | Depende del bus | — | Uno por núcleo; hay que calibrarlo |
| TSC (`rdtsc`) | Reloj | Sub-nanosegundo | Muy bajo (~decenas de ciclos) | Hay que calibrarlo y verificar que sea invariante |

### PIT (Intel 8254)

Oscilador de 1 193 182 Hz (un tercio de la frecuencia de color NTSC; período
≈ 838,1 ns) que alimenta tres contadores descendentes de 16 bits:

| Puerto | Uso |
|---|---|
| `0x40` | Datos canal 0 (conectado a la IRQ 0) |
| `0x41` | Datos canal 1 (refresco de DRAM; no usar) |
| `0x42` | Datos canal 2 (parlante; su compuerta se controla por software) |
| `0x43` | Registro de modo/comando (solo escritura) |
| `0x61` | Bit 0: compuerta del canal 2; bit 1: parlante; bit 5 (lectura): salida del canal 2 |

Byte de comando (`0x43`):

| Bits | Campo | Valores usados |
|---|---|---|
| 7:6 | Canal | `00` canal 0, `10` canal 2 |
| 5:4 | Acceso | `11` byte bajo y después alto |
| 3:1 | Modo | `000` modo 0 (interrupción al llegar a cero), `010` modo 2 (generador de pulsos), `011` modo 3 (onda cuadrada) |
| 0 | BCD | `0` binario |

El canal 2 es ideal para calibrar: no genera interrupciones, y su salida se lee
en el bit 5 del puerto `0x61`. El máximo intervalo es 65 536 ticks ≈ 54,9 ms.

### HPET

Su dirección física está en la tabla ACPI `HPET` (lección 05), en una
*Generic Address Structure*. Registros (MMIO, 64 bits):

| Offset | Registro | Campos importantes |
|---|---|---|
| `0x000` | General Capabilities and ID | Bits 63:32 `COUNTER_CLK_PERIOD` (en **femtosegundos**); bit 13 contador de 64 bits; bits 12:8 índice del último comparador |
| `0x010` | General Configuration | Bit 0 `ENABLE_CNF`; bit 1 `LEG_RT_CNF` (modo de reemplazo de PIT/RTC) |
| `0x020` | General Interrupt Status | Un bit por comparador (para disparo por nivel) |
| `0x0F0` | Main Counter Value | El contador libre |
| `0x100 + 0x20·N` | Timer N Configuration and Capability | Habilitación, periódico, ruteo de interrupción |
| `0x108 + 0x20·N` | Timer N Comparator Value | Disparo cuando el contador lo alcanza |

Frecuencia = 10¹⁵ / `COUNTER_CLK_PERIOD`. La especificación exige un período de
a lo sumo 100 ns (10 MHz o más). En QEMU suele estar presente (`-machine
q35` o el `pc` por defecto); en hardware moderno a veces está deshabilitado por
el firmware. Tratalo como opcional.

### TSC (*Time Stamp Counter*)

Contador de 64 bits que `rdtsc` devuelve en `EDX:EAX`. En Rust:
`core::arch::x86_64::_rdtsc()`.

- **TSC invariante**: avanza a frecuencia constante sin importar estados P, C o
  T. Se verifica con `CPUID` hoja `0x8000_0007`, bit 8 de `EDX`. Sin eso, el TSC
  no es confiable como reloj.
- **Orden de ejecución**: `rdtsc` no está serializado; el CPU puede ejecutarlo
  antes o después de instrucciones vecinas. Para medir con precisión:
  - `lfence; rdtsc` asegura que las instrucciones anteriores terminaron.
  - `rdtscp` espera a que las anteriores se ejecuten y además devuelve
    `IA32_TSC_AUX` en `ECX` (que el kernel puede cargar con el número de CPU),
    pero no impide que las posteriores empiecen antes: se suele seguir de `lfence`.
- **Frecuencia informada**: `CPUID` hoja `0x15` da la relación TSC/cristal
  (`EBX/EAX`) y la frecuencia del cristal en `ECX`, así que
  `f_TSC = ECX · EBX / EAX`, pero muchos CPUs y QEMU dejan `ECX` en cero. La hoja
  `0x16` informa la frecuencia base en MHz, solo como orientación. No contés con
  ninguna: calibrá.
- **Modo TSC-deadline**: el timer del LAPIC dispara cuando el TSC alcanza el
  valor escrito en el MSR `IA32_TSC_DEADLINE` (`0x6E0`). Se detecta con `CPUID`
  hoja 1, bit 24 de `ECX`; se activa con el modo `10` en el LVT Timer
  (bits 18:17). Escribir 0 en el MSR desarma el timer. Evita calibrar el timer
  del LAPIC y da precisión de un ciclo.

### De ciclos a nanosegundos sin dividir

`ns = ciclos · 10⁹ / f` necesita una división (decenas de ciclos) en cada
lectura. Precalculando:

```
  mult  = (10⁹ << shift) / f          (una vez, al calibrar)
  ns    = (ciclos · mult) >> shift    (en cada lectura)
```

Con `f = 3 GHz` y `shift = 32`: `mult ≈ 1 431 655 765`. El producto
`ciclos · mult` en 64 bits desborda cuando `ciclos > 2⁶⁴ / mult ≈ 1,29·10¹⁰`, es
decir **a los 4,3 segundos de uptime**. Soluciones: producto de 128 bits (en
x86_64 `mul` ya da 128 bits, es barato), o restar una base que se actualiza
periódicamente.

```rust
#[inline]
fn cycles_to_ns(c: u64, mult: u64, shift: u32) -> u64 {
    ((c as u128 * mult as u128) >> shift) as u64
}
```

La precisión es `1/mult` relativa: con `shift = 32` el error es despreciable
frente al error de calibración.

### Calibración

Medir cuántos ciclos de TSC caben en un intervalo conocido:

```
  ┌─ leer TSC (t0)
  │  esperar 10 ms medidos por el PIT canal 2 (o el HPET)
  └─ leer TSC (t1)        f ≈ (t1 − t0) / 0,010
```

Fuentes de error: el tiempo de leer los puertos del PIT (microsegundos), una
interrupción en medio (deshabilitarlas durante la medición), el hipervisor
(robo de tiempo). Repetir varias veces y quedarse con la **mediana**, que
descarta las muestras contaminadas mejor que el promedio.

### Tick periódico vs. tickless

```
  periódico (HZ = 1000):   │ │ │ │ │ │ │ │ │ │ │ │    un tick por ms, haya o no trabajo
  tickless (one-shot):     │       │           │      solo cuando vence algo
                          t1      t2          t3
```

Un kernel clásico interrumpe HZ veces por segundo y en cada tick revisa los
timers vencidos: simple, pero la resolución es 1/HZ y el CPU nunca duerme
profundo. Uno *tickless* programa el evento en modo de un disparo para el
próximo vencimiento real. Empezá con tick periódico y pasá a tickless cuando la
cola de timers funcione: el cambio queda encapsulado en "reprogramar el hardware
para el siguiente vencimiento".

### Estructuras para la cola de timers

| Estructura | Insertar | Cancelar | Siguiente vencimiento | Uso |
|---|---|---|---|---|
| Lista ordenada | O(n) | O(n) | O(1) | Pocas decenas de timers |
| Heap binario (`BinaryHeap`) | O(log n) | O(n) o perezosa | O(1) | Bueno para empezar |
| `BTreeMap<(vence, id), Timer>` | O(log n) | O(log n) | O(log n) | Cancelación fácil |
| Árbol rojo-negro | O(log n) | O(log n) | O(1) con caché del mínimo | `hrtimers` de Linux |
| Timing wheel jerárquica | O(1) | O(1) | Amortizado | Miles de timeouts (TCP), Linux `timer_list` |

La *timing wheel* de Varghese y Lauck es un arreglo circular de listas donde cada
casilla representa un intervalo; los timers lejanos van a ruedas de menor
resolución y "caen" a la rueda fina cuando se acercan. Es ideal para timeouts
que casi nunca vencen (retransmisiones TCP), porque insertar y cancelar es O(1).

### RTC (CMOS)

Se accede por índice: escribir el número de registro en `0x70` y leer `0x71`.
(El bit 7 del puerto `0x70` deshabilita las NMI; mantenerlo en 0.)

| Registro | Contenido |
|---|---|
| `0x00` | Segundos |
| `0x02` | Minutos |
| `0x04` | Horas (bit 7 = PM en modo 12 h) |
| `0x07` | Día del mes |
| `0x08` | Mes |
| `0x09` | Año (dos dígitos) |
| `0x0A` | Estado A: bit 7 *update in progress* |
| `0x0B` | Estado B: bit 2 binario (1) o BCD (0); bit 1 modo 24 h (1) |

El siglo puede estar en otro registro (la FADT indica cuál); si no, asumí 20xx.
Leer cuando el bit 7 del estado A esté en 0, y leer dos veces seguidas hasta
obtener el mismo valor, porque una actualización puede ocurrir en medio. BCD a
binario: `(v & 0x0F) + (v >> 4) * 10`.

## Práctica guiada

### 1. Leer el TSC y verificar que sea invariante

```rust
use core::arch::x86_64::{__cpuid, _rdtsc};

pub fn tsc_invariant() -> bool {
    let max_ext = unsafe { __cpuid(0x8000_0000) }.eax;
    max_ext >= 0x8000_0007 && (unsafe { __cpuid(0x8000_0007) }.edx & (1 << 8)) != 0
}

#[inline(always)]
pub fn rdtsc() -> u64 { unsafe { _rdtsc() } }
```

Verificá primero que la hoja extendida existe (la `0x8000_0000` devuelve la
máxima). Bajo QEMU sin KVM el bit puede no estar: con `-cpu host` y KVM, sí.

### 2. Calibrar el TSC con el PIT canal 2

```rust
const PIT_HZ: u64 = 1_193_182;

/// Espera `ms` (≤ 50) usando el canal 2 en modo 0. Interrupciones deshabilitadas.
unsafe fn pit_wait_ms(ms: u64) {
    let count = (PIT_HZ * ms / 1000) as u16;
    let mut p61 = Port::<u8>::new(0x61);
    let v = p61.read();
    p61.write((v & !0x02) | 0x01);              // parlante apagado, compuerta encendida
    Port::<u8>::new(0x43).write(0b10_11_000_0); // canal 2, lo/hi, modo 0, binario (0xB0)
    let mut ch2 = Port::<u8>::new(0x42);
    ch2.write(count as u8);
    ch2.write((count >> 8) as u8);              // al escribir el byte alto empieza a contar
    while p61.read() & 0x20 == 0 {}             // esperar salida del canal 2 en alto
}

pub fn calibrate_tsc_hz() -> u64 {
    let mut samples = [0u64; 7];
    for s in samples.iter_mut() {
        without_interrupts(|| unsafe {
            let t0 = rdtsc();
            pit_wait_ms(10);
            *s = (rdtsc() - t0) * 100;          // ciclos en 10 ms → Hz
        });
    }
    samples.sort_unstable();
    samples[samples.len() / 2]                  // mediana
}
```

Con HPET disponible, repetí la calibración contra su contador principal
(esperar `10 ms · f_HPET` ticks) y compará: deberían coincidir en menos de 0,1 %.

### 3. Reloj monotónico

```rust
pub struct Clock { tsc0: u64, mult: u64, shift: u32 }

static CLOCK: Once<Clock> = Once::new();       // spin::Once: se escribe una vez

pub fn init(tsc_hz: u64) {
    let shift = 32;
    let mult = ((1_000_000_000u128 << shift) / tsc_hz as u128) as u64;
    CLOCK.call_once(|| Clock { tsc0: rdtsc(), mult, shift });
}

pub fn now_ns() -> u64 {
    let c = CLOCK.get().expect("reloj sin inicializar");
    cycles_to_ns(rdtsc() - c.tsc0, c.mult, c.shift)
}
```

Tipos `Instant(u64)` y `Duration` propios (o `core::time::Duration`, que existe
en `core`) evitan mezclar ns con ciclos.

### 4. Calibrar el timer del LAPIC (o usar TSC-deadline)

Si `CPUID.01h:ECX[24]` está en 1, saltá a TSC-deadline:

```rust
lapic.write(0x320, (0b10 << 17) | TIMER_VEC);      // modo TSC-deadline
wrmsr(0x6E0, rdtsc() + ns_to_cycles(delta_ns));    // armar
```

Si no, calibrá:

```rust
lapic.write(0x3E0, 0b0011);                        // dividir por 16
lapic.write(0x320, 1 << 16);                       // enmascarado, un disparo
lapic.write(0x380, u32::MAX);
pit_wait_ms(10);
let ticks_10ms = u32::MAX - lapic.read(0x390);
let lapic_hz = ticks_10ms as u64 * 100;
```

Igual que con el TSC: varias muestras y mediana. Después, el modo periódico de la
lección 05 se programa con `Initial Count = lapic_hz / HZ`.

### 5. Cola de timers

```rust
pub struct Timer { deadline: u64, id: u64, callback: fn(u64) }

static TIMERS: IrqSpinLock<BTreeMap<(u64, u64), fn(u64)>> = /* ... */;

pub fn add_timer(deadline_ns: u64, cb: fn(u64)) -> u64;   // devuelve id para cancelar
pub fn cancel(id: u64) -> bool;

fn on_timer_interrupt() {
    let now = now_ns();
    // sacar y ejecutar todos los vencidos (soltando el lock antes de llamar al callback)
    // reprogramar el hardware para el nuevo mínimo (modo tickless) o no hacer nada (periódico)
    lapic().eoi();
}
```

Soltá el lock antes de ejecutar cada callback: un callback que agrega otro timer
(muy común: timers periódicos) se colgaría si el lock sigue tomado. La clave
`(deadline, id)` permite dos timers con el mismo vencimiento.

Política de asignación (lección 04): agregar un timer asigna en el `BTreeMap`.
Si los handlers no pueden asignar, los timers se agregan solo desde tareas, y
el handler solo los saca.

### 6. `sleep`

Versión 1, ahora: espera activa.

```rust
pub fn spin_sleep(d: Duration) {
    let end = now_ns() + d.as_nanos() as u64;
    while now_ns() < end { core::hint::spin_loop(); }
}
```

Versión 2, en la lección 07: la tarea se bloquea y un timer la despierta. La
firma no cambia, así que el código que llama a `sleep` no se entera.

### 7. Fecha y hora

Leer el RTC una vez al arrancar, convertir a segundos desde 1970 (*Unix time*)
y guardar `boot_unix_ns`. `realtime_ns() = boot_unix_ns + now_ns()`. Con
`-rtc base=localtime` o `-rtc base=utc` en QEMU controlás qué ve el kernel.

### 8. Timestamps en el log

Prefijo `[segundos.microsegundos]` con `now_ns()` en cada línea del logger de la
lección 01. Si el reloj todavía no está inicializado, imprimir `[   ?   ]`.

## Cómo probarlo

- Imprimir la frecuencia calibrada del TSC y compararla con la del CPU del host
  (con `-enable-kvm -cpu host` debería coincidir con la frecuencia base,
  `grep MHz /proc/cpuinfo` o `lscpu` en el host).
- Comparar las calibraciones por PIT y por HPET.
- `sleep(1 s)` diez veces y comparar con los timestamps que agrega el host:
  `cargo run | ts '%.s'` (paquete `moreutils`).
- Test: `now_ns()` nunca retrocede en un millón de lecturas.
- Programar mil timers con vencimientos aleatorios y verificar que disparan en
  orden y no antes de su vencimiento.
- Test del desbordamiento: simular `ciclos` de una semana de uptime y comparar
  `cycles_to_ns` contra una división exacta en `u128`.

## Errores típicos

- Medir tiempos en QEMU sin KVM: la emulación por software hace que el TSC y los
  timers tengan un comportamiento poco realista. Para cualquier medición, usar
  `-enable-kvm -cpu host`.
- Desbordamiento en la conversión de ciclos a nanosegundos por multiplicar en
  64 bits (a los pocos segundos de uptime).
- Suponer que el TSC está sincronizado entre núcleos. En hardware moderno suele
  estarlo, pero hay que verificarlo al levantar cada núcleo (lección 10).
- Usar el PIT como reloj leyendo su contador: es lento (E/S por puertos) y tiene
  solo 16 bits.
- Calibrar con interrupciones habilitadas: una sola interrupción larga en medio
  arruina la muestra.
- Leer el RTC durante una actualización, o sin convertir de BCD.
- Ejecutar callbacks de timers con el lock de la cola tomado.
- Comparar instantes con `a < b` cuando pueden dar la vuelta: con 64 bits de
  nanosegundos no pasa en 584 años, pero sí con contadores de 32 bits (el del
  HPET puede ser de 32).

## Ejercicios

### Básicos

1. Comando `uptime` en la shell, con formato `hh:mm:ss.mmm`.
2. Comando `date` que muestre fecha y hora a partir del RTC más el monotónico.
3. Imprimí al arrancar todo lo que informa `CPUID` sobre tiempo: TSC invariante,
   TSC-deadline, hojas `0x15` y `0x16`. Compará QEMU sin KVM, con KVM y `-cpu host`.

### Intermedios

4. Medí el costo de leer cada fuente: un millón de lecturas de `rdtsc`, del
   contador del HPET y del canal 0 del PIT (comando *latch* + dos lecturas).
   Expresalo en ns por lectura.
5. Pasá del tick periódico a tickless: el handler programa el próximo
   vencimiento en modo de un disparo (o TSC-deadline) y, si la cola está vacía,
   no programa nada.
6. Medí el *jitter* de los timers: programá un timer cada 1 ms durante 10 s y
   armá un histograma del retraso real (`now_ns() − deadline`).

### Avanzados

7. Implementá una *timing wheel* jerárquica (por ejemplo 4 niveles de 64
   casillas) y comparala con el `BTreeMap` insertando y cancelando 100 000 timers.
8. Calibración continua: re-estimá la frecuencia del TSC contra el HPET cada
   segundo y ajustá `mult` sin que `now_ns()` retroceda (pista: cambiar también la
   base, y publicar `(tsc0, base_ns, mult)` con un *seqlock*, lección 08).
9. Implementá el modo de reemplazo de PIT del HPET (`LEG_RT_CNF`) o, mejor, un
   comparador del HPET ruteado por el I/O APIC como fuente de eventos alternativa.

## Autoevaluación

1. ¿Por qué el TSC es mejor fuente de reloj que el HPET, y por qué el HPET es útil igual?
   <details><summary>Respuesta</summary>Leer el TSC cuesta unas decenas de
   ciclos y no sale del núcleo; el HPET es MMIO sin caché, mucho más lento. Pero el
   HPET informa su frecuencia exacta, así que sirve para calibrar el TSC y como
   respaldo si el TSC no es invariante.</details>

2. ¿Qué bit de CPUID dice que el TSC es invariante y qué pasa si no lo es?
   <details><summary>Respuesta</summary>Hoja <code>0x8000_0007</code>, bit 8 de
   <code>EDX</code>. Si no lo es, la frecuencia del TSC puede cambiar con los
   estados de energía y de frecuencia, y deja de servir como reloj.</details>

3. ¿Por qué se usa la mediana y no el promedio de las calibraciones?
   <details><summary>Respuesta</summary>Las muestras contaminadas (por el
   hipervisor, una SMI) son valores extremos en una sola dirección. La mediana las
   descarta; el promedio las arrastra.</details>

4. Con `mult` calculado para 3 GHz y `shift = 32`, ¿cuándo desborda el producto en 64 bits?
   <details><summary>Respuesta</summary>Cuando ciclos × mult supera 2⁶⁴: unos
   1,29·10¹⁰ ciclos, alrededor de 4,3 segundos. Por eso se usa el producto de 128
   bits.</details>

5. ¿Qué diferencia hay entre `rdtsc` y `rdtscp`?
   <details><summary>Respuesta</summary><code>rdtscp</code> espera a que las
   instrucciones anteriores se ejecuten antes de leer y devuelve además
   <code>IA32_TSC_AUX</code> (útil para saber en qué CPU se leyó). Ninguna de las dos
   impide que instrucciones posteriores se adelanten; para eso se agrega
   <code>lfence</code>.</details>

6. ¿Por qué se calibra con el canal 2 del PIT y no con el 0?
   <details><summary>Respuesta</summary>El canal 2 tiene compuerta controlable
   por software y su salida se puede leer en el bit 5 del puerto <code>0x61</code>,
   sin interrupciones. El canal 0 está conectado a la IRQ 0 y su salida no es
   legible directamente.</details>

7. ¿Qué ventaja tiene el modo TSC-deadline sobre el modo un disparo del timer del LAPIC?
   <details><summary>Respuesta</summary>Se programa en la misma unidad que el
   reloj (ciclos de TSC), así que no hace falta calibrar el timer del LAPIC ni
   convertir unidades, y la precisión es de un ciclo.</details>

8. ¿Por qué se suelta el lock de la cola de timers antes de ejecutar cada callback?
   <details><summary>Respuesta</summary>Porque el callback puede querer agregar
   o cancelar timers (por ejemplo, rearmar uno periódico), lo que toma el mismo
   lock: con un spinlock no reentrante, deadlock.</details>

9. ¿Cuándo conviene una timing wheel en lugar de un árbol?
   <details><summary>Respuesta</summary>Cuando hay muchos timers que casi
   siempre se cancelan antes de vencer, como los timeouts de TCP: inserción y
   cancelación O(1), a costa de resolución menor en los timers lejanos.</details>

## Listo cuando

- [ ] `now_ns()` es monotónico y está calibrado.
- [ ] Se pueden programar timers de un disparo con precisión de microsegundos.
- [ ] Los logs llevan timestamp.

## Bibliografía

### Esencial

- **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual*,
  Vol. 3B, sección "Time-Stamp Counter"** (incluida la subsección *Invariant TSC*)
  y, en el capítulo del APIC (Vol. 3A), la sección del **timer del APIC y el modo
  TSC-deadline**.
- **Intel, *IA-PC HPET (High Precision Event Timers) Specification*, revisión
  1.0a** (2004). Registros, período en femtosegundos, comparadores y ruteo.
- **Intel, *8254 Programmable Interval Timer* (datasheet)**. Modos de operación
  y formato de la palabra de control.
- **OSDev Wiki: "Programmable Interval Timer", "HPET", "TSC", "APIC Timer",
  "CMOS" y "RTC"**.

### Complementaria

- **Robert Love, *Linux Kernel Development*, 3ª ed., capítulo "Timers and Time
  Management"**. Ticks, `HZ`, `jiffies`, tiempo real, timers del kernel y retardos.
- **Daniel P. Bovet, Marco Cesati, *Understanding the Linux Kernel*, 3ª ed.,
  capítulo "Timing Measurements"**. Recorrido por los dispositivos de tiempo de
  x86 (PIT, TSC, HPET, APIC) y cómo los usa Linux.
- **Documentación del kernel Linux: `Documentation/timers/` (en particular
  "hrtimers", "NO_HZ: Reducing Scheduling-Clock Ticks" y "Clock sources, Clock
  events, sched_clock() and delay timers")**. Diseño actual del subsistema de
  tiempo.
- **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual*,
  Vol. 2, entradas de `RDTSC`, `RDTSCP`, `LFENCE` y `CPUID`** (hojas `0x01`,
  `0x15`, `0x16`, `0x8000_0007`).

### Papers y artículos

- **Thomas Gleixner, Douglas Niehaus, "Hrtimers and Beyond: Transforming the
  Linux Time Subsystems"** (Ottawa Linux Symposium 2006). Origen de las
  abstracciones *clocksource* / *clockevent* y de los timers de alta resolución.
- **George Varghese, Anthony Lauck, "Hashed and Hierarchical Timing Wheels:
  Data Structures for the Efficient Implementation of a Timer Facility"**
  (SOSP 1987). La estructura de timers O(1) que usan Linux y muchos stacks TCP.
- **Gabriele Paoloni, "How to Benchmark Code Execution Times on Intel IA-32
  and IA-64 Instruction Set Architectures"** (Intel white paper, 2010). Cómo usar
  `rdtsc`/`rdtscp`/`cpuid`/`lfence` para medir sin errores de orden.

### Código para leer

- **Linux, `arch/x86/kernel/tsc.c`** (calibración del TSC contra PIT y HPET:
  `pit_calibrate_tsc` y sus vecinas), **`kernel/time/timer.c`** (timer wheel) y
  **`kernel/time/hrtimer.c`**.
- **xv6 (versión x86), `lapic.c`**: timer del LAPIC en modo periódico con
  cuenta fija, la versión más simple posible.
- **Crate `x86`**: envoltorios de `rdtsc`, `rdtscp` y MSR en Rust.

Bibliografía general del curso: [recursos.md](#recursos).


---

<a id="lec-07"></a>

# 07 — Tareas y scheduler

> **Prerrequisitos:** lecciones [04](#lec-04) (heap, para pilas y colas) y [06](#lec-06) (timer, para la preempción); conviene repasar la convención de llamadas en [00-fundamentos.md](#lec-00) · **Archivos que vas a tocar:** [execution/mod.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/execution/mod.rs), [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs), [shell.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/shell.rs), [main.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/main.rs) · **Dificultad:** ★★★

## Objetivos de aprendizaje

Al terminar vas a poder:

- Explicar qué es exactamente el "contexto" de una tarea en x86_64 y por qué
  alcanza con guardar seis registros para cambiar de una tarea a otra.
- Escribir un cambio de contexto en ensamblador y fabricar a mano la pila
  inicial de una tarea que todavía nunca corrió.
- Implementar un scheduler cooperativo y después uno preemptivo por timer,
  sabiendo en qué orden van el EOI, el lock del scheduler y el `switch`.
- Modelar los estados de una tarea y las transiciones entre ellos (bloquear,
  despertar, terminar) sin perder tareas ni liberar una pila en uso.
- Comparar políticas (round-robin, prioridades, MLFQ, CFS/EEVDF, EDF) por su
  complejidad, su equidad y su comportamiento con tareas interactivas.

## Lectura previa

1. **OSTEP**, capítulo *Mechanism: Limited Direct Execution* — explica de dónde
   sale el control que el kernel recupera (el timer) y qué es un cambio de
   contexto. Es corto y fija el vocabulario.
2. **OSTEP**, capítulos *Scheduling: Introduction* y *Scheduling: The
   Multi-Level Feedback Queue* — las métricas (turnaround, tiempo de respuesta) y
   la política que vas a implementar primero.
3. **xv6 book** (versión RISC-V), capítulo *Scheduling* — leé con atención cómo
   `swtch`, `sched` y `scheduler` se pasan el lock del proceso a través del
   cambio de contexto. Es el patrón que vas a copiar.
4. **System V AMD64 ABI**, sección 3.2 *Function Calling Sequence* — qué
   registros son *callee-saved* y la regla de alineación de la pila. Sin esto,
   el `switch` del paso 2 es magia.

## Teoría

### Qué es el contexto de una tarea

Una tarea (hilo de kernel) es un flujo de ejecución con su propia pila y su
propio conjunto de registros. Los hilos de kernel comparten el espacio de
direcciones, así que no hay que tocar `CR3`. Lo que distingue a una tarea de
otra en un instante dado es:

| Parte del estado | ¿Dónde queda guardado? |
|---|---|
| `rip` | En la pila, como dirección de retorno del `call switch` |
| `rsp` | En la estructura `Task` (`saved_rsp`) |
| `rbx`, `rbp`, `r12`–`r15` | En la pila, empujados por `switch` |
| `rax`, `rcx`, `rdx`, `rsi`, `rdi`, `r8`–`r11` | No se guardan: son *caller-saved*, el compilador ya asumió que `switch` los pisa |
| `RFLAGS` (incluido `IF`) | Implícito: ver "Interrupciones y cambio de contexto" |
| Registros SSE/AVX | No existen para el kernel (target *soft-float*); ver al final |

La clave es que `switch` es **una llamada a función normal**. El compilador, al
llamarla, ya guardó lo que le importa de los registros *caller-saved*. Por eso el
contexto mínimo son los seis *callee-saved* más `rsp`.

### El cambio de contexto paso a paso

```rust
#[unsafe(naked)]
unsafe extern "C" fn switch(prev_rsp: *mut u64, next_rsp: u64) {
    core::arch::naked_asm!(
        "push rbx", "push rbp", "push r12", "push r13", "push r14", "push r15",
        "mov [rdi], rsp",   // guardar el rsp de la tarea que sale
        "mov rsp, rsi",     // cargar el de la que entra
        "pop r15", "pop r14", "pop r13", "pop r12", "pop rbp", "pop rbx",
        "ret",
    );
}
```

`naked` significa que el compilador no genera prólogo ni epílogo: el cuerpo es
exactamente ese ensamblador. Por la convención System V, `rdi` es el primer
argumento y `rsi` el segundo.

Pila de la tarea A en el momento del `mov [rdi], rsp` (crece hacia abajo):

```
direcciones altas
 ┌──────────────────────────────┐
 │ ... marcos de A ...          │
 │ dirección de retorno (rip A) │ ← empujada por `call switch`
 │ rbx                          │
 │ rbp                          │
 │ r12                          │
 │ r13                          │
 │ r14                          │
 │ r15                          │ ← rsp de A, se guarda en A.saved_rsp
 └──────────────────────────────┘
direcciones bajas
```

Después de `mov rsp, rsi`, el CPU está parado sobre una pila de B con
exactamente la misma forma (porque B también entró por `switch` la última vez).
Los `pop` restauran los registros de B y el `ret` salta a donde B había llamado
a `switch`. Desde el punto de vista de B, `switch` "retornó".

### La pila inicial de una tarea nueva

Una tarea que nunca corrió no tiene marco de `switch`. Hay que fabricarlo para
que el primer `switch` hacia ella "retorne" a un trampolín:

```
tope de la pila T (alineado a 16)
 ┌──────────────────────────────┐ T
 │ 0 (relleno de alineación)    │ T-8
 │ &trampoline                  │ T-16  ← el `ret` salta acá
 │ rbx = 0                      │ T-24
 │ rbp = 0                      │ T-32  (rbp = 0 corta los backtraces)
 │ r12 = entry (fn ptr)         │ T-40
 │ r13 = arg                    │ T-48
 │ r14 = 0                      │ T-56
 │ r15 = 0                      │ T-64  ← saved_rsp inicial
 └──────────────────────────────┘
```

Detalle de alineación: la ABI exige `rsp % 16 == 0` **antes** del `call`, lo que
equivale a `rsp % 16 == 8` al entrar a la función (ya se empujó la dirección de
retorno). Después del `ret` del `switch`, `rsp = T-8`, que cumple esa condición.
Sin el relleno, el trampolín arranca con la pila desalineada y los síntomas
aparecen mucho después (típicamente un GPF en una instrucción con operando
alineado, si algún día habilitás SSE).

Pasar la función y su argumento en `r12`/`r13` es un truco común: `switch` los
restaura y un trampolín `naked` los mueve a los registros de argumento:

```rust
#[unsafe(naked)]
unsafe extern "C" fn trampoline() -> ! {
    core::arch::naked_asm!(
        "mov rdi, r12",     // entry
        "mov rsi, r13",     // arg
        "call {start}",
        "ud2",              // task_start nunca retorna
        start = sym task_start,
    );
}

extern "C" fn task_start(entry: fn(usize), arg: usize) -> ! {
    finish_switch();                          // soltar el lock del scheduler (ver abajo)
    x86_64::instructions::interrupts::enable();
    entry(arg);
    exit_current();                           // nunca retorna
}
```

### Estados y transiciones

```
              spawn
                │
                ▼
 wake()   ┌─────────┐   elegida por el scheduler   ┌──────────┐
 ───────► │  Ready  │ ───────────────────────────► │ Running  │
          └─────────┘ ◄─────────────────────────── └──────────┘
               ▲        yield / fin de quantum       │      │
               │                                     │      │ exit()
               │  wake()   ┌──────────┐   block()    │      ▼
               └────────── │ Blocked  │ ◄────────────┘  ┌────────┐
                           └──────────┘                 │  Dead  │ → reaper libera pila
                                                        └────────┘
```

Invariantes que conviene verificar con `debug_assert!`:

- En cada CPU hay exactamente una tarea `Running`.
- Una tarea `Ready` está en exactamente una cola de listas; una `Blocked` en
  ninguna (pero sí en alguna cola de espera).
- Ninguna tarea libera su propia pila.

### El lock del scheduler a través del cambio

El scheduler protege su cola con un lock. El problema: la tarea A lo toma, elige
a B y llama a `switch`. ¿Quién lo suelta? A no puede soltarlo antes del `switch`
(otro contexto podría ver el estado a medio cambiar), y después del `switch` ya
está corriendo B. La solución de xv6 y Linux es que **el lock cruza el cambio
de contexto**: lo toma la tarea que sale y lo suelta la que entra, sea al volver
de su propio `switch` o, si es nueva, en `task_start` (`finish_switch`).

En un solo núcleo, mientras no haya SMP, "el lock" puede ser simplemente tener
las interrupciones deshabilitadas durante toda la operación. Pero conviene
estructurar el código ya con esta forma para que la lección [10](#lec-10) no
obligue a reescribirlo.

### Interrupciones y cambio de contexto (preempción)

Cuando el timer interrumpe a A, el CPU empuja un marco (`SS`, `RSP`, `RFLAGS`,
`CS`, `RIP`) en la pila de A, limpia `IF` (es una *interrupt gate*) y entra al
handler. Si el handler llama a `schedule()` → `switch`, la pila de A queda así:

```
 │ marco de interrupción (rip/rflags de A en el código interrumpido) │
 │ registros guardados por el prólogo x86-interrupt                   │
 │ marcos de timer_handler → schedule                                 │
 │ dirección de retorno a schedule + 6 callee-saved                   │ ← A.saved_rsp
```

Cuando A vuelva a ser elegida, `switch` retorna dentro de `schedule`, se
deshacen las llamadas y el `iretq` final restaura el `RFLAGS` original de A, con
`IF` encendido. Por eso **una tarea preemptada recupera sus interrupciones
sola**, pero una tarea **nueva** no pasa por ningún `iretq`: su trampolín tiene
que ejecutar `sti` explícitamente.

Orden obligatorio dentro del handler del timer:

1. Actualizar contadores y vencer timers.
2. **Enviar EOI**. Si se envía después del `switch`, la tarea entrante corre
   sin que el controlador acepte otro tick del mismo nivel de prioridad.
3. Si se agotó el quantum y la preempción está habilitada, llamar a `schedule()`.

Variante más robusta (la de Linux): el handler solo pone una bandera
`need_resched`, y el código de salida de la interrupción la revisa. Así ningún
handler cambia de contexto en medio de su trabajo.

### Cooperativo, preemptivo y `async`

- **Cooperativo**: la tarea cede con `yield_now()`. Simple y sin carreras por
  preempción, pero una tarea en bucle congela el sistema.
- **Preemptivo**: el timer quita el CPU. Exige un contador de "preempción
  deshabilitada" (`preempt_count`) para las secciones donde no se puede cambiar
  de tarea (por ejemplo, mientras se tiene un spinlock).
- **`async`/`await`**: multitarea cooperativa donde el compilador transforma
  cada `async fn` en una máquina de estados (`Future`) y un *executor* las
  sondea. No hay una pila por tarea: el estado vive en el `Future`. La serie
  *Writing an OS in Rust* toma ese camino. Es excelente para E/S, pero no
  reemplaza entender el cambio de contexto, que hace falta para preempción, SMP
  y modo usuario. Se pueden tener las dos cosas: un executor async corriendo
  dentro de un hilo de kernel.

### Políticas de planificación

| Política | Estructura | Elegir siguiente | Propiedades |
|---|---|---|---|
| Round-robin | `VecDeque` | O(1) | Justa en turnos, ignora prioridades |
| Prioridades fijas | Arreglo de colas + bitmap | O(1) con `trailing_zeros` | Riesgo de inanición |
| MLFQ | Colas por nivel | O(1) | Favorece interactivas sin saber nada de ellas |
| Lotería / stride | Lista / heap | O(n) / O(log n) | Reparto proporcional |
| CFS (Linux ≤ 6.5) | Árbol rojo-negro por `vruntime` | O(log n) | Reparto equitativo ponderado |
| EEVDF (Linux ≥ 6.6) | Árbol aumentado | O(log n) | Equidad + plazos virtuales, mejor latencia |
| EDF | Heap por plazo | O(log n) | Óptimo en tiempo real con un núcleo |

**MLFQ** (de Corbató, CTSS, 1962), en la formulación de OSTEP:

1. Si prioridad(A) > prioridad(B), corre A.
2. Si son iguales, round-robin entre ellas.
3. Una tarea nueva entra en la prioridad más alta.
4. Cuando una tarea consume su asignación de tiempo en un nivel (sumando todas
   sus corridas, no solo la última), baja un nivel. La regla de "sumar todas"
   evita que una tarea engañe al scheduler cediendo justo antes del quantum.
5. Cada cierto período S, todas las tareas suben al nivel más alto (*priority
   boost*), lo que evita la inanición.

**CFS** mantiene por tarea un tiempo virtual: `vruntime += Δt · w₀ / w`, donde
`w` es el peso de la tarea (deriva de su `nice`) y `w₀` el peso de referencia.
Siempre corre la de menor `vruntime`. Una tarea de peso doble avanza su reloj
virtual a mitad de velocidad y por lo tanto recibe el doble de CPU.

**EEVDF** (Stoica y Abdel-Wahab, 1995; en Linux desde 6.6) agrega a cada tarea
un *lag* (cuánto servicio se le debe respecto del reparto ideal) y un plazo
virtual. Solo son elegibles las tareas con lag ≥ 0, y entre ellas corre la de
plazo virtual más temprano. Una tarea con quantum pedido más corto obtiene
plazos más cercanos: mejor latencia sin recibir más CPU total.

**EDF y RM** (Liu y Layland, 1973): para tareas periódicas con plazo igual al
período en un núcleo, EDF planifica cualquier conjunto con utilización
`U = Σ Cᵢ/Tᵢ ≤ 1`; prioridades fijas por tasa (RM) garantizan factibilidad si
`U ≤ n(2^{1/n} − 1)`, que tiende a ln 2 ≈ 0,693.

Para un sistema de uso general, MLFQ es lo más simple que da buen
comportamiento interactivo; un reparto por tiempo virtual es el paso siguiente.

### Terminación

Una tarea no puede liberar su propia pila mientras está ejecutando sobre ella
(el `free` mismo usa la pila). Se marca `Dead`, se hace el último `switch`, y
otra tarea (la idle, o una tarea *reaper* dedicada) libera la pila y la
estructura. Si hay `join`, el que espera se despierta al pasar a `Dead`.

## Práctica guiada

1. **Estructura `Task`**: identificador, estado, `saved_rsp`, la pila (al
   principio un bloque del heap; mejor, páginas mapeadas con una página de
   guarda debajo, usando la API de la lección [03](#lec-03)) y un
   nombre para depurar.

   ```rust
   pub struct Task {
       pub id: TaskId,
       pub name: &'static str,
       pub state: TaskState,
       saved_rsp: u64,
       stack: KernelStack,      // libera sus páginas en Drop
   }
   pub enum TaskState { Ready, Running, Blocked, Dead }
   ```

   Guardá las tareas como `Box<Task>` o `Arc<...>`: la dirección de `saved_rsp`
   no puede moverse mientras `switch` escribe en ella.

2. **Cambio de contexto** con la función `naked` de la sección de teoría. Ponela
   en `src/execution/switch.rs` y escribí un comentario con el diagrama de pila.

3. **Pila inicial**: función `KernelStack::prepare(entry, arg) -> u64` que
   escribe el marco descrito en teoría y devuelve el `saved_rsp`. Un test que
   verifique `saved_rsp % 16 == 0` y que `saved_rsp + 56` contenga `&trampoline`.

4. **Scheduler cooperativo**: una cola `VecDeque<Box<Task>>` de listas y
   `yield_now()`, que pone la actual al final y cambia a la primera. Probarlo
   con dos tareas que imprimen alternadamente.

   ```rust
   pub fn yield_now() {
       let (prev, next) = {
           let mut s = SCHED.lock();          // IrqSpinLock en la lección 08
           let Some(next) = s.ready.pop_front() else { return };
           let prev = s.current.replace(next).unwrap();
           s.ready.push_back(prev);
           // punteros crudos: el Box no se mueve, solo el puntero
           (ptr_a_saved_rsp(&s.ready.back()), saved_rsp_de(&s.current))
       };
       unsafe { switch(prev, next) };
       finish_switch();
   }
   ```

   El esqueleto ignora a propósito el detalle del lock cruzado; resolvelo con
   el patrón de `finish_switch` antes de pasar a la preempción.

5. **Tarea idle**: una por CPU, en bucle `sti; hlt`. Corre cuando la cola está
   vacía, así el scheduler nunca se queda sin candidato y no hace falta un
   caso especial "no hay nada para correr".

6. **Preempción**: el handler del timer descuenta el quantum (por ejemplo
   10 ms, usando el reloj de la lección [06](#lec-06)), envía EOI y, si
   corresponde y `preempt_count == 0`, llama a `schedule()`. Agregá
   `preempt_disable()` / `preempt_enable()`; este último, si el contador llega a
   cero y había `need_resched`, replanifica.

7. **Bloqueo y despertar**: `block_current()` marca la actual `Blocked` y
   cambia a otra sin ponerla en la cola; `wake(task)` la pasa a `Ready` y la
   encola. Sobre esto se construyen `sleep` (con la cola de timers), las colas de
   espera y los mutex que duermen ([08](#lec-08)).

8. **Terminación**: `exit_current()` marca `Dead`, la mueve a una lista
   `zombies` y hace el último `switch`. La idle (o un *reaper*) vacía `zombies`.
   `join(id)` bloquea hasta que la tarea objetivo termine.

9. **Políticas**: empezar con round-robin; después prioridades fijas con un
   arreglo de colas y un `u64` como bitmap de niveles no vacíos; después MLFQ.
   Dejá la política detrás de un trait para poder compararlas:

   ```rust
   trait Policy {
       fn enqueue(&mut self, t: Box<Task>);
       fn pick_next(&mut self) -> Option<Box<Task>>;
       fn on_tick(&mut self, current: &mut Task) -> bool; // ¿hay que desalojar?
   }
   ```

10. **Reemplazar el bucle de la shell**: que [shell.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/shell.rs) sea una
    tarea que se bloquea esperando teclas (el handler de teclado la despierta),
    en lugar de hacer `hlt` y sondear. Agregar el comando `ps` con id, nombre,
    estado y tiempo de CPU consumido.

### Sobre el punto flotante

El target [x86_64-hft.json](https://github.com/PTechSoftware/hft_kernel/blob/main/x86_64-hft.json) deshabilita SSE y usa
*soft-float*, de modo que el kernel no toca registros vectoriales y el cambio de
contexto no necesita guardarlos. Si más adelante habilitás SSE o AVX (para la
aplicación, o para modo usuario), cada tarea necesita un área `fxsave` (512
bytes, alineada a 16) o `xsave` (tamaño según `CPUID` hoja `0xD`, alineada a
64) y el cambio de contexto se vuelve más caro. Linux lo mitiga restaurando el
estado de la FPU de forma diferida, recién al volver a modo usuario.

## Cómo probarlo

- Dos tareas que imprimen `A` y `B`: con `yield` se alternan; sin `yield` y con
  preempción también.
- Mil tareas que incrementan un contador atómico y terminan: el total es correcto
  y la memoria libre vuelve al valor inicial (detecta fugas de pilas).
- Una tarea en bucle infinito sin `yield` no congela la shell.
- `sleep(100 ms)` en una tarea no frena a las demás.
- Test de alineación: una tarea que verifica `rsp % 16` al entrar a su función.
- Bajo MLFQ: una tarea de cómputo y una "interactiva" (duerme 1 ms, trabaja
  100 µs); medir con el reloj de la lección 06 el tiempo de respuesta de la
  interactiva y verificar que no empeora al agregar más tareas de cómputo.

## Errores típicos

- Cambiar de contexto con un spinlock tomado que no sea el del scheduler: la
  tarea siguiente intenta tomarlo y se cuelga. Regla: el único lock que cruza
  un `switch` es el del scheduler, y nunca se duerme con un spinlock.
- Pila desalineada: la ABI exige `rsp` alineado a 16 bytes antes de un `call`.
  Los síntomas aparecen lejos de la causa.
- Pilas demasiado chicas: el modo debug de Rust usa mucha pila. Empezar con
  64 KiB y página de guarda.
- Interrupciones deshabilitadas en la tarea nueva porque nació dentro del handler
  del timer y nadie las rehabilitó (falta el `sti` del trampolín).
- EOI después del `switch`: el sistema "anda" un rato y después deja de recibir
  ticks.
- Mover un `Task` después de pasar la dirección de su `saved_rsp` a `switch`
  (por ejemplo, guardarlo por valor en un `Vec` que se realoca).
- Liberar la pila de la tarea actual dentro de `exit`.

## Ejercicios

### Básicos

1. Agregá a `Task` un contador de veces que fue elegida y de tiempo de CPU, y
   mostralos en `ps`.
2. Escribí `spawn_closure(f: impl FnOnce() + Send + 'static)` usando `Box<dyn
   FnOnce()>` convertido a puntero crudo como `arg`.
3. Dibujá la pila de una tarea preemptada justo antes del `switch`, con los
   valores reales: imprimí `rsp` en cada marco y compará con tu dibujo.

### Intermedios

1. Implementá `join` y un *reaper*, y verificá con el test de las mil tareas
   que no hay fugas.
2. Implementá MLFQ con tres niveles, quantums 10/20/40 ms y *boost* cada 1 s.
   Reproducí el experimento de OSTEP de la tarea que "juega" con el quantum y
   mostrá que la regla 4 lo neutraliza.
3. Pasá la decisión de replanificar a una bandera `need_resched` revisada a la
   salida del handler.

### Avanzados

1. Implementá un scheduler de reparto proporcional (stride o `vruntime` con
   pesos) sobre un `BTreeMap<(u64, TaskId), Box<Task>>` y compará el reparto
   obtenido contra los pesos configurados.
2. Escribí un executor `async` que corra dentro de un hilo de kernel y cuyos
   `Waker` llamen a `wake` del scheduler.
3. Medí el costo de `yield_now()` ida y vuelta entre dos tareas con `rdtsc`
   (bajo KVM) y desglosá cuánto es el `switch` y cuánto la política.

## Autoevaluación

1. ¿Por qué `switch` no guarda `rax` ni `rcx`?
   <details><summary>Respuesta</summary>Porque son <i>caller-saved</i> en la ABI System V: el compilador, al llamar a cualquier función, asume que pueden cambiar y guarda antes lo que necesite. Como <code>switch</code> es una llamada normal, su contrato solo exige preservar los <i>callee-saved</i> (<code>rbx</code>, <code>rbp</code>, <code>r12</code>–<code>r15</code>) y <code>rsp</code>.</details>
2. ¿Dónde queda guardado el `rip` de una tarea que hizo `yield`?
   <details><summary>Respuesta</summary>En su propia pila, como dirección de retorno empujada por el <code>call switch</code>. El <code>ret</code> del <code>switch</code> que la reanude lo saca de ahí.</details>
3. ¿Por qué la pila inicial lleva una palabra de relleno encima de la dirección del trampolín?
   <details><summary>Respuesta</summary>Para que al entrar al trampolín <code>rsp % 16 == 8</code>, que es lo que la ABI garantiza al inicio de toda función (alineado a 16 antes del <code>call</code> más los 8 bytes de la dirección de retorno).</details>
4. Una tarea preemptada recupera las interrupciones habilitadas, pero una nueva no. ¿Por qué?
   <details><summary>Respuesta</summary>La preemptada vuelve deshaciendo el handler del timer, cuyo <code>iretq</code> restaura el <code>RFLAGS</code> original con <code>IF</code>=1. La nueva entra por el <code>ret</code> del <code>switch</code> al trampolín, sin ningún <code>iretq</code>, con <code>IF</code>=0 heredado del contexto que la eligió; el trampolín debe hacer <code>sti</code>.</details>
5. ¿Qué pasa si el EOI se envía después del `switch`?
   <details><summary>Respuesta</summary>La tarea entrante corre mientras el controlador sigue considerando la interrupción del timer "en servicio", así que no entrega más ticks de ese nivel hasta que la tarea original vuelva y mande el EOI. Si esa tarea no vuelve pronto, se pierde la preempción.</details>
6. ¿Quién suelta el lock del scheduler tomado antes de un `switch`?
   <details><summary>Respuesta</summary>La tarea que entra: al retornar de su propio <code>switch</code> o, si es nueva, en <code>task_start</code> vía <code>finish_switch</code>. El lock cruza el cambio de contexto.</details>
7. ¿Qué problema resuelve la regla 5 (boost) de MLFQ y cuál la regla 4 en su forma "acumulada"?
   <details><summary>Respuesta</summary>La 5 evita la inanición de tareas largas y permite que una tarea que cambió de comportamiento vuelva a ser tratada como interactiva. La 4 acumulada impide que una tarea engañe al scheduler cediendo el CPU justo antes de agotar el quantum para quedarse en el nivel alto.</details>
8. En CFS, ¿qué le pasa al `vruntime` de una tarea con el doble de peso?
   <details><summary>Respuesta</summary>Avanza a la mitad de velocidad por unidad de tiempo real, así que sigue siendo la de menor <code>vruntime</code> durante el doble de tiempo y recibe el doble de CPU.</details>
9. ¿Por qué una tarea no puede liberar su propia pila en `exit`?
   <details><summary>Respuesta</summary>Porque está ejecutando sobre ella: la propia función de liberación usa la pila, y después hay que hacer un último <code>switch</code> que también la usa. Otra tarea debe liberarla después.</details>

## Listo cuando

- [ ] Se pueden crear, bloquear, despertar y terminar hilos de kernel.
- [ ] La preempción por timer funciona.
- [ ] La shell es una tarea más y `ps` lista las tareas.

## Bibliografía

### Esencial

- Arpaci-Dusseau, R. y A. *Operating Systems: Three Easy Pieces* (OSTEP), v1.x,
  gratuito en `pages.cs.wisc.edu/~remzi/OSTEP`. Capítulos *Mechanism: Limited
  Direct Execution*, *Scheduling: Introduction*, *Scheduling: The Multi-Level
  Feedback Queue*, *Scheduling: Proportional Share* y *Multiprocessor Scheduling
  (Advanced)*. — Base conceptual de toda la lección.
- Cox, Kaashoek, Morris. *xv6: a simple, Unix-like teaching operating system*
  (libro, edición RISC-V). Capítulo *Scheduling*. — `swtch`, `sched`, el lock
  que cruza el cambio de contexto, `sleep`/`wakeup`.
- *System V Application Binary Interface, AMD64 Architecture Processor
  Supplement*, sección 3.2 *Function Calling Sequence*. — Registros preservados
  y alineación de la pila: el contrato que cumple `switch`.

### Complementaria

- Love, R. *Linux Kernel Development*, 3.ª ed. (2010), capítulos *Process
  Management* y *Process Scheduling*. — Cómo lo organiza un kernel real:
  `task_struct`, CFS, `need_resched`, preempción.
- Tanenbaum, A. y Bos, H. *Modern Operating Systems*, 4.ª ed. (2014), capítulo
  *Processes and Threads*, sección *Scheduling*. — Visión panorámica de
  políticas, incluidas las de tiempo real.
- Oppermann, P. *Writing an OS in Rust*, post *Async/Await*. — Futures,
  executors y wakers en un kernel `no_std`; la alternativa sin pila por tarea.
- Documentación del kernel Linux: `Documentation/scheduler/sched-design-CFS.rst`
  y, en kernels recientes, `sched-eevdf.rst`. — Definiciones precisas de
  `vruntime`, pesos, lag y plazo virtual.
- *The Rust Reference*, sección sobre funciones `naked` y `naked_asm!`. —
  Reglas que tiene que cumplir el cuerpo de `switch` y del trampolín.

### Papers y artículos

- Corbató, F. J., Merwin-Daggett, M., Daley, R. C. *An Experimental
  Time-Sharing System*, AFIPS Spring Joint Computer Conference, 1962. — CTSS,
  origen de la cola multinivel.
- Waldspurger, C. y Weihl, W. *Lottery Scheduling: Flexible
  Proportional-Share Resource Management*, OSDI 1994. — Reparto proporcional
  por tickets.
- Waldspurger, C. y Weihl, W. *Stride Scheduling: Deterministic
  Proportional-Share Resource Management*, MIT LCS TM-528, 1995. — La versión
  determinista; antecedente directo de los relojes virtuales.
- Stoica, I. y Abdel-Wahab, H. *Earliest Eligible Virtual Deadline First: A
  Flexible and Accurate Mechanism for Proportional Share Resource Allocation*,
  informe técnico, Old Dominion University, 1995. — El algoritmo que hoy usa
  Linux.
- Liu, C. L. y Layland, J. *Scheduling Algorithms for Multiprogramming in a
  Hard-Real-Time Environment*, Journal of the ACM, 1973. — EDF, RM y la cota
  de utilización.
- Lozi, J.-P. et al. *The Linux Scheduler: a Decade of Wasted Cores*, EuroSys
  2016. — Lectura obligada antes de la lección 10: qué sale mal al balancear.

### Código para leer

- xv6-riscv: `kernel/swtch.S` y `kernel/proc.c` (`sched`, `scheduler`,
  `yield`, `sleep`, `wakeup`). — El cambio de contexto más claro que existe.
- Linux: `arch/x86/entry/entry_64.S` (`__switch_to_asm`) y
  `arch/x86/kernel/process_64.c` (`__switch_to`). — La misma idea con todo lo
  que un kernel de producción agrega.
- Linux: `kernel/sched/fair.c`. — CFS/EEVDF; leer después de tener MLFQ.
- Tutorial de rCore, capítulo de multiprogramación y cambio de tareas. — Un
  kernel en Rust con el mismo enfoque de pila fabricada a mano.

Bibliografía general del curso: [recursos.md](#recursos).


---

<a id="lec-08"></a>

# 08 — Sincronización

> **Prerrequisitos:** lección [07](#lec-07) (tareas, bloqueo, preempción) · **Archivos que vas a tocar:** nuevo `src/sync/` (o dentro de [execution/](https://github.com/PTechSoftware/hft_kernel/blob/main/src/execution/mod.rs)), [shell.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/shell.rs), [vga.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/drivers/vga_drivers/vga.rs), [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs) · **Dificultad:** ★★★

## Objetivos de aprendizaje

Al terminar vas a poder:

- Identificar, para cada dato compartido, qué contextos compiten por él (otra
  tarea, un handler de interrupción, otro núcleo) y elegir la primitiva justa.
- Implementar un spinlock correcto con atómicos de Rust, entender por qué usa
  `Acquire`/`Release`, y extenderlo a las variantes *irqsave* y sin preempción.
- Construir colas de espera, mutex que duermen y variables de condición sin el
  problema del despertar perdido.
- Escribir una cola SPSC sin locks y justificar cada orden de memoria que usa.
- Razonar sobre deadlocks (condiciones de Coffman, orden de locks) e inversión
  de prioridades.

## Lectura previa

1. **Mara Bos, *Rust Atomics and Locks***, capítulos *Atomics*, *Memory
   Ordering* y *Building Our Own Spin Lock*. — Exactamente lo que vas a escribir
   en los pasos 1 y 2, en el mismo lenguaje.
2. **OSTEP**, capítulos *Locks* y *Condition Variables*. — Test-and-set, ticket
   locks, el porqué del `while` alrededor de `wait`.
3. **xv6 book**, capítulos *Locking* y, dentro de *Scheduling*, la sección
   *Sleep and wakeup*. — Spinlocks que deshabilitan interrupciones y la
   solución clásica al despertar perdido.

## Teoría

### Carreras y contextos

Una **condición de carrera** es cuando el resultado depende del orden en que se
intercalan dos ejecuciones. Un **data race** (en el sentido del modelo de memoria
de Rust/C++) es más específico: dos accesos concurrentes a la misma posición, al
menos uno escritura, sin sincronización; es comportamiento indefinido.

En un kernel hay tres fuentes de concurrencia, y cada una se neutraliza distinto:

| Quién puede interrumpir tu sección crítica | Qué lo impide |
|---|---|
| Otra tarea del mismo núcleo (preempción) | Deshabilitar preempción |
| Un handler de interrupción del mismo núcleo | Deshabilitar interrupciones |
| Otro núcleo | Un lock real (atómico) |

Hoy, con un núcleo y sin preempción, `without_interrupts` + `spin::Mutex`
alcanza. Con la preempción de la lección 07 deja de alcanzar, y con SMP
(lección [10](#lec-10)) deshabilitar interrupciones ya no da exclusión mutua.

### Atomicidad en x86_64

- Lecturas y escrituras alineadas de hasta 8 bytes son atómicas.
- Las operaciones de lectura-modificación-escritura usan el prefijo `lock`
  (`lock xadd`, `lock cmpxchg`, `lock or`); `xchg` con memoria es
  implícitamente `lock`. El núcleo toma la línea de caché en estado exclusivo
  durante la operación.
- En Rust: `AtomicBool::swap`, `compare_exchange`, `fetch_add`, etc. El compilador
  elige la instrucción.

### Órdenes de memoria

Dos reordenamientos distintos te pueden romper el código: el del **compilador** y
el del **procesador**. El orden de memoria que pasás a cada atómico restringe a
ambos.

| Orden | Garantía | Uso típico |
|---|---|---|
| `Relaxed` | Solo atomicidad de esa variable | Contadores estadísticos |
| `Acquire` (lecturas) | Nada posterior se adelanta a la lectura | Tomar un lock, leer un índice publicado |
| `Release` (escrituras) | Nada anterior se atrasa después de la escritura | Soltar un lock, publicar un índice |
| `AcqRel` | Ambas, en un RMW | `compare_exchange` en estructuras lock-free |
| `SeqCst` | Además, un orden total único entre todas las operaciones `SeqCst` | Algoritmos tipo Dekker/Peterson; en caso de duda |

Patrón base (*message passing*): si una escritura `Release` es leída por una
lectura `Acquire`, todo lo que el escritor hizo antes es visible para el lector
después. Eso establece una relación *happens-before*.

```rust
// productor                         // consumidor
DATA.store(42, Relaxed);             while !READY.load(Acquire) {}
READY.store(true, Release);          assert_eq!(DATA.load(Relaxed), 42); // garantizado
```

**x86-TSO**: el modelo de x86 es fuerte. El único reordenamiento visible que hace
el hardware es que una lectura puede adelantarse a una escritura anterior a otra
dirección (por el *store buffer*). Consecuencias:

- `Acquire` y `Release` compilan a `mov` normales: no cuestan nada en hardware,
  pero **sí** le prohíben reordenar al compilador.
- Un store `SeqCst` compila a `xchg` (o `mov` + `mfence`), porque es el único
  caso que el hardware no garantiza.
- Usar `Relaxed` "porque en x86 anda" esconde errores que el compilador puede
  explotar al optimizar, y que reaparecen si algún día portás a ARM o RISC-V.

Para MMIO y anillos compartidos con dispositivos (lecciones 12 y 14) aparece un
caso más: el otro lado no es un núcleo sino un dispositivo, y hacen falta
barreras explícitas (`fence`) además de accesos volátiles.

### Spinlocks: de lo ingenuo a lo escalable

**Test-and-set** (TAS):

```rust
pub struct SpinLock<T> { locked: AtomicBool, data: UnsafeCell<T> }

fn lock(&self) {
    while self.locked.swap(true, Acquire) {
        core::hint::spin_loop();          // emite `pause`
    }
}
fn unlock(&self) { self.locked.store(false, Release); }
```

Problema: cada `swap` exige la línea en exclusivo, así que N núcleos esperando
se pasan la línea de caché entre sí sin parar.

**Test-and-test-and-set** (TTAS): esperar con lecturas, que pueden quedar en
caché compartida, y recién intentar el `swap` cuando parece libre:

```rust
fn lock(&self) {
    loop {
        if !self.locked.swap(true, Acquire) { return; }
        while self.locked.load(Relaxed) { core::hint::spin_loop(); }
    }
}
```

**Ticket lock**: dos contadores, `next` y `serving`. Cada uno toma
`fetch_add(1)` de `next` y espera a que `serving` sea su número. Da orden FIFO
(no hay inanición), pero todos siguen leyendo la misma línea.

**MCS** (Mellor-Crummey y Scott, 1991): cada esperador gira sobre un flag en su
propio nodo de una lista enlazada; el que suelta solo toca la línea del
siguiente. Escala a muchos núcleos. El *qspinlock* de Linux es una variante.

`pause` (`spin_loop`) reduce el consumo, cede recursos al hilo hermano de
hyperthreading y evita una costosa penalización por violación de orden de
memoria al salir del bucle.

### Spinlocks en un kernel: irqsave y preempción

Un spinlock correcto en un kernel no es solo el atómico:

```
IrqSpinLock::lock():                       Drop del guard:
  1. flags = leer RFLAGS                   1. locked.store(false, Release)
  2. cli                                   2. si flags.IF: sti
  3. preempt_disable()                     3. preempt_enable()
  4. girar hasta tomar `locked`
```

El orden importa: si tomaras el lock **antes** del `cli`, una interrupción
podría llegar entre ambos y su handler girar para siempre sobre un lock que tiene
el código interrumpido. Y al soltar se **restaura** el estado anterior en vez de
habilitar sin más: el lock pudo haberse tomado con las interrupciones ya
deshabilitadas (por ejemplo, desde un handler, o anidado dentro de otro
`IrqSpinLock`).

Variante sin `cli` (solo `preempt_disable`): sirve para datos que nunca toca un
handler, y no aumenta la latencia de interrupciones.

### Dormir: colas de espera y el despertar perdido

Un mutex que duerme bloquea a la tarea en vez de girar. El ladrillo es la
**cola de espera**. El error clásico:

```
tarea consumidora                  productor (o IRQ)
if cola.is_empty() {
                                   cola.push(x);
                                   wq.wake_one();   // nadie esperando todavía
    wq.wait();                     
}                                  → el consumidor duerme para siempre
```

La solución es que **revisar la condición y pasar a `Blocked` sea atómico
respecto de `wake`**: ambos se hacen con el lock de la cola de espera tomado, y
el scheduler suelta ese lock recién cuando la tarea ya está marcada como
bloqueada.

```rust
pub fn wait_until<F: FnMut() -> bool>(&self, mut cond: F) {
    loop {
        let g = self.lock.lock();               // IrqSpinLock
        if cond() { return; }
        self.waiters_push(current_task());
        block_current_and_release(g);           // marca Blocked, suelta el lock, switch
    }
}
```

**Semántica Mesa vs. Hoare**: en Hoare (1974) el despertado corre inmediatamente
y la condición sigue valiendo; en Mesa (Lampson y Redell, 1980), `signal` solo
lo marca listo, y para cuando corre la condición puede haber cambiado. Casi todos
los sistemas reales (incluido el que vas a escribir) son Mesa: por eso el
`while` (o el `loop`) alrededor de la espera es obligatorio.

Un **mutex que duerme** combina un camino rápido atómico (`compare_exchange` de
0 a 1, sin tocar el scheduler) con un camino lento que encola y bloquea. Un
**semáforo** (Dijkstra, 1965) es un contador con `down` (espera si es 0) y
`up`. Una **variable de condición** es una cola de espera asociada a un mutex:
`wait(guard)` suelta el mutex y duerme atómicamente, y lo vuelve a tomar al
despertar.

### Deadlock e inversión de prioridades

Condiciones de Coffman (1971); hay deadlock solo si se dan las cuatro:
exclusión mutua, retener y esperar, sin desalojo, y espera circular. En un
kernel la que se ataca es la espera circular: **un orden global de adquisición
de locks**, documentado y verificado en debug (Linux lo hace con *lockdep*).

**Inversión de prioridades**: una tarea alta espera un lock que tiene una baja,
que no corre porque hay una media ocupando el CPU. El caso famoso es el Mars
Pathfinder (1997), que se reiniciaba por esto; se arregló activando herencia de
prioridades en VxWorks. Soluciones (Sha, Rajkumar y Lehoczky, 1990): **herencia**
(el dueño hereda la prioridad del esperador más alto) o **techo de prioridad**.

### Lock-free: la cola SPSC

Un productor y un consumidor sobre un buffer circular de `N` posiciones (N
potencia de dos). Los índices son contadores que solo crecen (con `wrapping_add`)
y se reducen con `& (N-1)`; así "lleno" es `tail - head == N` y no se desperdicia
una posición.

```
          head (lo escribe solo el consumidor)
           │
   ┌───┬───▼───┬───┬───┬───┬───┬───┐
   │   │ x │ x │ x │ x │   │   │   │
   └───┴───┴───┴───┴───▲───┴───┴───┘
                       │
                      tail (lo escribe solo el productor)
```

```rust
#[repr(align(64))] struct Padded(AtomicUsize);

pub struct Spsc<T, const N: usize> {
    head: Padded,                       // consumidor
    tail: Padded,                       // productor
    buf: [UnsafeCell<MaybeUninit<T>>; N],
}

fn push(&self, v: T) -> Result<(), T> {
    let t = self.tail.0.load(Relaxed);          // propio: nadie más lo escribe
    let h = self.head.0.load(Acquire);          // ver lo que liberó el consumidor
    if t.wrapping_sub(h) == N { return Err(v); }
    unsafe { (*self.buf[t & (N - 1)].get()).write(v); }
    self.tail.0.store(t.wrapping_add(1), Release); // publicar el dato
    Ok(())
}

fn pop(&self) -> Option<T> {
    let h = self.head.0.load(Relaxed);
    let t = self.tail.0.load(Acquire);          // ver el dato publicado
    if h == t { return None; }
    let v = unsafe { (*self.buf[h & (N - 1)].get()).assume_init_read() };
    self.head.0.store(h.wrapping_add(1), Release); // devolver la posición
    Some(v)
}
```

Cada `Release` se empareja con el `Acquire` del otro lado: el del `tail`
publica el dato escrito; el del `head` garantiza que el consumidor terminó de
leer la posición antes de que el productor la pise. `head` y `tail` van en
líneas de caché distintas para evitar *false sharing* (crossbeam usa 128 bytes en
x86_64 porque el *prefetcher* de líneas adyacentes de Intel trae pares de
líneas). Es seguro que el productor sea un handler de interrupción: nunca gira
ni espera.

Cuidado con generalizar: con más de un productor aparecen el problema ABA y la
reclamación de memoria, y la dificultad sube un orden de magnitud.

### Muchos lectores

- **RwLock**: varios lectores o un escritor. Riesgo de inanición de escritores.
- **Seqlock**: el escritor incrementa un contador a impar, escribe, lo
  incrementa a par. El lector lee el contador, copia los datos, relee el
  contador y reintenta si cambió o era impar. Lectores sin escrituras: ideal para
  el reloj (lección 06).
- **RCU**: los lectores no hacen nada; el escritor publica una copia nueva y
  libera la vieja recién cuando todos los núcleos pasaron por un punto de
  reposo. Potente, para más adelante.

### Qué primitiva usar en cada caso

| Quiénes comparten el dato | Primitiva |
|---|---|
| Un contador o una bandera | `AtomicU64`, `AtomicBool` |
| Tareas, sección corta | Spinlock que deshabilita preempción |
| Tareas e interrupciones | Spinlock que deshabilita interrupciones (*irqsave*) |
| Tareas, sección larga o que bloquea | Mutex que duerme |
| Un productor y un consumidor (IRQ → tarea, tarea → tarea) | Cola SPSC sin locks |
| Muchos lectores, escrituras raras | `RwLock`, seqlock o RCU |
| Datos de un solo núcleo | Variable por CPU, sin lock |

## Práctica guiada

1. **`IrqSpinLock<T>`** con guard RAII según el esquema de la teoría. Reemplaza
   todos los `without_interrupts(|| X.lock())` dispersos en
   [shell.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/shell.rs), en [vga.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/drivers/vga_drivers/vga.rs) y
   en los drivers. Implementá `Deref`/`DerefMut` en el guard y
   `unsafe impl<T: Send> Sync for IrqSpinLock<T>`.

2. **`SpinLock<T>` sin `cli`**, que solo incrementa el `preempt_count` de la
   lección 07 al tomar y lo decrementa al soltar.

3. **`WaitQueue`**: `VecDeque<TaskId>` protegida por un `IrqSpinLock`, con
   `wait_until(cond)`, `wake_one()` y `wake_all()`. Necesitás en el scheduler
   una operación `block_current_and_release(guard)` que marque la tarea
   bloqueada antes de soltar el lock.

4. **`Mutex<T>` que duerme**, `Semaphore` y `Condvar`, sobre la cola de espera.
   El mutex: estado atómico 0 = libre, 1 = tomado, 2 = tomado con esperadores;
   solo el que suelta un 2 llama a `wake_one` (el mismo truco que el *futex* de
   Linux, explicado en el libro de Bos).

5. **Cola SPSC** según la teoría, con tests. Reemplaza al `ShellBuffer` del
   teclado: el handler hace `push` y despierta a la tarea de la shell; la shell
   hace `pop` y, si está vacía, espera en la `WaitQueue`. Será la base de las
   colas de paquetes de red.

6. **Canales** `send`/`recv` entre tareas, combinando una cola (con lock al
   principio; SPSC cuando aplique) y una cola de espera.

7. **Detección de errores en debug**: registrar qué tarea tiene cada lock;
   `panic!` con un mensaje claro si una tarea toma dos veces el mismo, si
   alguien intenta dormir con `preempt_count > 0` o desde un handler, o si se
   viola el orden de locks documentado (asigná a cada lock una "clase" numérica
   y exigí que se tomen en orden creciente).

## Cómo probarlo

- N tareas que incrementan un contador protegido un millón de veces cada una: el
  resultado es exacto con el lock y falla sin él (verificar que el test detecta
  el error cuando el lock se quita: si no lo detecta, el test no sirve).
- Productor y consumidor sobre la cola SPSC transfiriendo una secuencia numerada:
  sin pérdidas ni repetidos, también con el productor en un handler.
- Test del despertar perdido: un productor que hace `wake` inmediatamente
  después de que el consumidor comprobó la condición (forzarlo con un
  `yield_now()` en el lugar justo, solo en el build de test).
- Mantener una tecla apretada con la shell imprimiendo en bucle: nada se cuelga.
- Los mismos tests de nuevo después de la etapa 10, con varios núcleos. Muchos
  errores de concurrencia son invisibles con un solo CPU.

## Errores típicos

- Tomar dos locks en distinto orden en dos lugares del código: deadlock. Definir
  y documentar un orden global de adquisición.
- Mantener un spinlock mientras se llama a algo que puede bloquear o asignar memoria.
- Usar `lazy_static` + `spin::Mutex` para datos que toca un handler sin
  deshabilitar interrupciones.
- Tomar el lock antes de deshabilitar interrupciones, o habilitarlas
  incondicionalmente al soltar.
- `if` en lugar de `while` alrededor de una espera en variable de condición.
- `Relaxed` en el índice que publica datos: funciona en las pruebas hasta que el
  compilador reordena la escritura del dato.
- Creer que una estructura sin locks es automáticamente más rápida: bajo poca
  contención, un spinlock bien usado suele rendir igual y es mucho más fácil de
  verificar.

## Ejercicios

### Básicos

1. Escribí el `IrqSpinLock` y un test que lo tome anidado (dos locks distintos)
   y verifique que el estado de `IF` al final es el mismo que al principio.
2. Escribí un ticket lock y mostrá con un test de varias tareas que el orden de
   adquisición es FIFO.
3. Convertí el `ShellBuffer` a SPSC y eliminá todo `without_interrupts` de
   [shell.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/shell.rs).

### Intermedios

1. Implementá `Condvar` y resolvé con ella el problema del buffer acotado
   (productor/consumidor con capacidad fija) con varios productores y consumidores.
2. Implementá un seqlock y usalo para el par (multiplicador, desplazamiento) del
   reloj de la lección 06.
3. Agregá la verificación de orden de locks del paso 7 y provocá
   intencionalmente una violación.

### Avanzados

1. Implementá herencia de prioridades en el mutex y reproducí el escenario del
   Mars Pathfinder con tres tareas.
2. Implementá un lock MCS. Después de la lección 10, compará TAS, TTAS, ticket
   y MCS con 1, 2, 4 y 8 núcleos (bajo KVM) midiendo adquisiciones por segundo.
3. Escribí un test de estrés para la SPSC basado en `loom` corriéndolo en el
   host (sacando la estructura a un crate que compile con `std`).

## Autoevaluación

1. ¿Por qué deshabilitar interrupciones no es exclusión mutua en SMP?
   <details><summary>Respuesta</summary>Porque solo afecta al núcleo que ejecuta <code>cli</code>. Otro núcleo sigue corriendo y puede entrar a la misma sección crítica; hace falta un lock atómico.</details>
2. ¿Por qué `IrqSpinLock` deshabilita interrupciones antes de tomar el lock y no después?
   <details><summary>Respuesta</summary>Si las deshabilitara después, una interrupción podría llegar justo con el lock tomado e interrupciones habilitadas; si su handler pide el mismo lock, gira para siempre porque el dueño no vuelve a ejecutar hasta que el handler termine.</details>
3. En x86, un load `Acquire` es un `mov` común. ¿Entonces para qué sirve?
   <details><summary>Respuesta</summary>Le prohíbe al compilador adelantar lecturas o escrituras posteriores por encima de esa lectura. El hardware ya da esa garantía en x86-TSO, pero el compilador no la daría.</details>
4. ¿Cuál es el único reordenamiento que el hardware x86 hace visible, y qué orden lo evita?
   <details><summary>Respuesta</summary>Una lectura puede completarse antes que una escritura anterior a otra dirección (por el store buffer). Lo evita <code>SeqCst</code> (que genera <code>xchg</code> o <code>mfence</code>) o una <code>fence(SeqCst)</code>.</details>
5. ¿Qué es el despertar perdido y cómo se evita?
   <details><summary>Respuesta</summary>El <code>wake</code> ocurre entre que la tarea comprueba la condición y se bloquea, así que no despierta a nadie y la tarea duerme para siempre. Se evita comprobando la condición y marcando la tarea como bloqueada con el lock de la cola tomado, el mismo que toma <code>wake</code>.</details>
6. ¿Por qué con semántica Mesa la espera va dentro de un `while`?
   <details><summary>Respuesta</summary>Porque <code>signal</code> solo marca lista a la tarea; entre ese momento y que efectivamente corra, otra pudo cambiar la condición. Hay que volver a verificarla.</details>
7. En la SPSC, ¿qué se rompe si el consumidor guarda `head` con `Relaxed`?
   <details><summary>Respuesta</summary>El productor podría ver la posición como libre y sobrescribirla antes de que la lectura del dato por parte del consumidor sea efectiva (en el modelo abstracto, la lectura podría reordenarse después del store). El <code>Release</code> garantiza que la lectura terminó antes de liberar la posición.</details>
8. ¿Por qué `head` y `tail` van en líneas de caché distintas?
   <details><summary>Respuesta</summary>Porque los escriben núcleos distintos; en la misma línea, cada escritura invalidaría la copia del otro (false sharing) aunque no compartan datos lógicos.</details>
9. ¿Cuál de las cuatro condiciones de Coffman ataca un orden global de locks?
   <details><summary>Respuesta</summary>La espera circular: si todos toman los locks en el mismo orden, no puede formarse un ciclo.</details>

## Listo cuando

- [ ] Existen `IrqSpinLock`, mutex que duerme, cola de espera y cola SPSC.
- [ ] El buffer de teclado usa la cola SPSC.
- [ ] Hay un orden de locks documentado.

## Bibliografía

### Esencial

- Bos, M. *Rust Atomics and Locks*, O'Reilly, 2023 (gratuito en
  `marabos.nl/atomics`). Capítulos *Atomics*, *Memory Ordering*, *Building Our
  Own Spin Lock*, *Building Our Own Channels*, *Understanding the Processor*,
  *Operating System Primitives* y *Building Our Own Locks*. — Prácticamente toda
  la lección, en Rust, incluida la compilación a x86.
- Arpaci-Dusseau, R. y A. *OSTEP*, capítulos *Concurrency: An Introduction*,
  *Locks*, *Lock-based Concurrent Data Structures*, *Condition Variables*,
  *Semaphores* y *Common Concurrency Problems*. — La parte conceptual, con
  ejemplos de errores reales.
- Cox, Kaashoek, Morris. *xv6 book* (RISC-V), capítulo *Locking* y sección
  *Sleep and wakeup* del capítulo *Scheduling*. — Spinlocks con interrupciones
  y el despertar perdido en un kernel real.

### Complementaria

- McKenney, P. *Is Parallel Programming Hard, And, If So, What Can You Do About
  It?* (perfbook), gratuito. Capítulos *Locking* y *Deferred Processing* (seqlock,
  RCU), y el apéndice *Why Memory Barriers?*. — La referencia profunda.
- Herlihy, M. y Shavit, N. *The Art of Multiprocessor Programming*, 2.ª ed.
  (2020), capítulo *Spin Locks and Contention*. — TAS, TTAS, backoff, colas,
  MCS y CLH con análisis.
- Documentación del kernel Linux: `Documentation/memory-barriers.txt` y
  *Unreliable Guide To Locking* (Rusty Russell). — Cómo se aplica todo en un
  kernel de producción, incluidos los locks irqsave.
- Love, R. *Linux Kernel Development*, 3.ª ed., capítulos *An Introduction to
  Kernel Synchronization* y *Kernel Synchronization Methods*.
- Preshing, J. Serie de artículos en `preshing.com` sobre *acquire/release
  semantics* y *memory reordering*. — Explicaciones cortas y muy claras.

### Papers y artículos

- Dijkstra, E. W. *Cooperating Sequential Processes*, 1965 (EWD123). —
  Exclusión mutua y semáforos.
- Hoare, C. A. R. *Monitors: An Operating System Structuring Concept*, CACM,
  1974.
- Lampson, B. y Redell, D. *Experience with Processes and Monitors in Mesa*,
  CACM, 1980. — Por qué el `while`.
- Coffman, E., Elphick, M., Shoshani, A. *System Deadlocks*, Computing Surveys,
  1971. — Las cuatro condiciones.
- Mellor-Crummey, J. y Scott, M. *Algorithms for Scalable Synchronization on
  Shared-Memory Multiprocessors*, ACM TOCS, 1991. — Lock MCS.
- Sha, L., Rajkumar, R., Lehoczky, J. *Priority Inheritance Protocols: An
  Approach to Real-Time Synchronization*, IEEE Transactions on Computers, 1990.
- Sewell, P. et al. *x86-TSO: A Rigorous and Usable Programmer's Model for x86
  Multiprocessors*, CACM, 2010. — El modelo de memoria de tu procesador.

### Código para leer

- Crate `spin` — el que usa hoy el proyecto; leé `Mutex` y `Once`.
- Crate `heapless`, módulo `spsc` — una cola SPSC `no_std` lista para comparar
  con la tuya.
- Crate `crossbeam-utils` (`CachePadded`) y `crossbeam-queue` (`ArrayQueue`).
- xv6-riscv: `kernel/spinlock.c` y `kernel/sleeplock.c`.
- Linux: `kernel/locking/qspinlock.c` (MCS en producción) y
  `kernel/locking/mutex.c`.

Bibliografía general del curso: [recursos.md](#recursos).


---

<a id="lec-09"></a>

# 09 — Arranque moderno: UEFI y framebuffer

> **Prerrequisitos:** lecciones [03](#lec-03) y [04](#lec-04); conviene haber hecho la [05](#lec-05) para valorar recibir el RSDP · **Archivos que vas a tocar:** [main.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/main.rs), [Cargo.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/Cargo.toml), [x86_64-hft.json](https://github.com/PTechSoftware/hft_kernel/blob/main/x86_64-hft.json), [.cargo/config.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/.cargo/config.toml), [rust-toolchain.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/rust-toolchain.toml), nuevo script de linker, [vga.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/drivers/vga_drivers/vga.rs), [README.md](https://github.com/PTechSoftware/hft_kernel/blob/main/README.md), tareas de [.vscode/](https://github.com/PTechSoftware/hft_kernel/blob/main/.vscode/tasks.json) · **Dificultad:** ★★☆

## Objetivos de aprendizaje

Al terminar vas a poder:

- Describir qué hace el firmware antes de llegar a tu kernel, tanto en BIOS
  como en UEFI, y en qué estado (modo, paginación, pila) te entrega el CPU.
- Explicar el modelo de UEFI: aplicaciones PE32+, *boot services* frente a
  *runtime services*, `ExitBootServices` y el mapa de memoria.
- Arrancar el kernel con Limine: enlazarlo en la mitad alta, declarar
  *requests* y leer las respuestas.
- Aislar todo lo que depende del bootloader detrás de una estructura propia.
- Escribir una consola de texto sobre un framebuffer de píxeles.

## Lectura previa

1. **OSDev Wiki**, páginas *UEFI* y *Higher Half Kernel*. — Panorama corto del
   firmware moderno y de por qué el kernel vive en `0xFFFF_FFFF_8000_0000`.
2. **Protocolo de arranque de Limine** (`PROTOCOL.md` en el repositorio de
   Limine), secciones generales, *Base Revision*, y los requests de memoria,
   HHDM, framebuffer, RSDP y MP. — Es el contrato con el que vas a programar.
3. **UEFI Specification**, capítulo *Services — Boot Services*, entradas de
   `GetMemoryMap` y `ExitBootServices`. — Aunque uses Limine, conviene saber qué
   hace por vos.

## Teoría

### Por qué hace falta

El proyecto usa `bootloader` 0.9 con `bootimage`. Es la combinación ideal para
aprender, pero tiene límites:

- Solo arranca por BIOS. Las máquinas actuales son UEFI, muchas sin modo de
  compatibilidad (CSM).
- El modo texto VGA en `0xb8000` no existe bajo UEFI: hay un framebuffer de
  píxeles y el texto lo dibuja el kernel.
- No entrega el RSDP de ACPI (hay que buscarlo en memoria, lo que solo funciona
  en BIOS) ni arranca los demás núcleos.
- Está atado a una versión vieja del toolchain; por eso el proyecto fija
  `nightly-2026-01-14` y `bootimage 0.10.3` en
  [rust-toolchain.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/rust-toolchain.toml).

No es urgente: las etapas 01 a 08 se hacen sin problema con lo actual. Conviene
migrar antes de SMP (etapa 10) y obligatoriamente antes de probar en una máquina
real.

### El camino por BIOS (lo que hace hoy `bootloader` 0.9)

```
encendido → firmware BIOS (POST) → lee el sector 0 del disco (MBR, 512 bytes,
firma 0x55AA) → lo carga en 0x7C00 y salta, en modo real de 16 bits
  → el bootloader carga el resto de sí mismo y el kernel
  → modo protegido (CR0.PE) → arma tablas de páginas → CR4.PAE, EFER.LME,
    CR3, CR0.PG → modo largo de 64 bits → salta a `_start`
```

Toda esa transición la escribió el autor del crate `bootloader`. Tu kernel
recibe un CPU en modo largo, con paginación y una pila.

### El camino por UEFI

UEFI es un firmware con su propio entorno de ejecución:

- El firmware ya está en modo largo (en x86_64) con un mapeo identidad de la
  memoria. No hay modo real que atravesar.
- Ejecuta **aplicaciones UEFI**: binarios PE32+ (formato de Windows) que lee de
  la *EFI System Partition*, una partición FAT. El cargador por defecto en medios
  removibles es `\EFI\BOOT\BOOTX64.EFI`.
- La aplicación recibe un puntero a la *System Table*, desde donde accede a:
  - **Boot services**: asignar memoria, leer archivos, protocolos como GOP
    (*Graphics Output Protocol*, el framebuffer). Solo existen hasta que se
    llama a `ExitBootServices`.
  - **Runtime services**: hora, variables NVRAM, reinicio. Siguen disponibles
    después, con restricciones.
  - **Configuration tables**: entre ellas, el RSDP de ACPI identificado por un
    GUID. Por eso bajo UEFI no hace falta buscarlo en memoria.
- Para tomar el control, el cargador pide el mapa de memoria (`GetMemoryMap`,
  que devuelve una `MapKey`) y llama a `ExitBootServices` con esa clave. Si el
  mapa cambió en el medio (por ejemplo, porque asignaste memoria para imprimir),
  la llamada falla y hay que repetir. A partir de ahí el firmware ya no maneja
  ni la memoria ni los dispositivos.

### Las opciones

| Opción | Ventajas | Contras |
|---|---|---|
| `bootloader` 0.11 | Mismo ecosistema, BIOS y UEFI, `BootInfo` con framebuffer y RSDP | No arranca los otros núcleos; cambia la forma de compilar (crate aparte con `build.rs`) |
| Limine | BIOS y UEFI, entrega mapa de memoria, framebuffer, RSDP, mapeo de memoria física, **y arranca los demás núcleos** | Bootloader externo, hay que armar la imagen ISO o de disco |
| UEFI directo (crate `uefi`) | Control total, sin intermediarios | Tenés que hacer todo: salir de los servicios de arranque, armar las tablas de páginas, saltar al kernel |
| Multiboot2 (GRUB) | Estándar maduro | Entrega el CPU en modo protegido de 32 bits: el paso a modo largo es tuyo |

**Recomendación: Limine.** La razón principal es SMP: arrancar los núcleos
secundarios a mano exige un trampolín en modo real de 16 bits, y Limine te los
entrega ya en modo largo, con su propia pila, esperando una dirección a la cual
saltar. Podés escribir el trampolín después, como ejercicio, sin que bloquee el
resto del proyecto.

### El protocolo de Limine

El kernel es un ELF de 64 bits. En lugar de recibir una estructura como
argumento, **declara pedidos** (*requests*): estructuras estáticas con un
identificador mágico que el bootloader busca en la imagen, y en las que escribe un
puntero a la respuesta antes de saltar al kernel.

```rust
use limine::request::{FramebufferRequest, HhdmRequest, MemoryMapRequest, RsdpRequest, MpRequest};
use limine::BaseRevision;

#[used] #[unsafe(link_section = ".requests")]
static BASE_REVISION: BaseRevision = BaseRevision::new();

#[used] #[unsafe(link_section = ".requests")]
static MEMMAP: MemoryMapRequest = MemoryMapRequest::new();

#[used] #[unsafe(link_section = ".requests")]
static HHDM: HhdmRequest = HhdmRequest::new();
// ... FramebufferRequest, RsdpRequest, MpRequest

#[unsafe(no_mangle)]
extern "C" fn kmain() -> ! {
    assert!(BASE_REVISION.is_supported());
    let offset = HHDM.get_response().unwrap().offset();
    // ...
}
```

Los nombres exactos de tipos y métodos dependen de la versión del crate
`limine`; tomalos de su documentación. `#[used]` impide que el enlazador los
descarte por no estar referenciados.

Lo que conviene pedir:

| Request | Te da | Reemplaza a |
|---|---|---|
| Memory map | Regiones con tipo (usable, reservada, ACPI reclamable, ACPI NVS, defectuosa, reclamable del bootloader, kernel y módulos, framebuffer) | `boot_info.memory_map` |
| HHDM (*higher half direct map*) | Offset donde está mapeada toda la memoria física | `physical_memory_offset` de la lección 03 |
| Framebuffer | Dirección, ancho, alto, *pitch*, bits por píxel, máscaras de color | El buffer VGA |
| RSDP | Dirección del RSDP | La búsqueda en `0xE0000`–`0xFFFFF` |
| MP | Lista de núcleos y un campo donde escribir a dónde saltar | El trampolín INIT–SIPI–SIPI |
| Module | Archivos adicionales cargados en memoria | `include_bytes!` del initrd (lección 13) |

Estado al entrar al kernel: modo largo, interrupciones deshabilitadas, una pila
válida, la HHDM y el kernel mapeados según el protocolo. La GDT y la IDT son las
del bootloader: hay que cargar las tuyas cuanto antes (ya lo hacés en
[gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs) e [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs)). La
memoria marcada como *bootloader reclamable* contiene las respuestas y las
tablas de páginas actuales: no se puede reutilizar hasta haberlas copiado o
reemplazado.

### Kernel en la mitad alta

Se enlaza el kernel en los 2 GiB superiores del espacio (`0xFFFF_FFFF_8000_0000`).
Así queda toda la mitad baja libre para procesos de usuario (lección 11) y la
mitad alta es idéntica en todos los espacios de direcciones. Requisitos:

- **Script de linker** que fije la dirección base y separe secciones con
  permisos distintos (`.text` ejecutable, `.rodata` solo lectura, `.data`/`.bss`
  lectura y escritura), cada una alineada a página, más la sección `.requests`.
  Limine mapea cada segmento `PT_LOAD` con los permisos del ELF.
- **Modelo de código `kernel`** en el target (`"code-model": "kernel"`): le dice
  al compilador que todo el código y los datos estáticos están en los 2 GiB
  superiores, donde las direcciones caben en un inmediato de 32 bits con signo.
  Con el modelo por defecto el enlazador falla con errores de *relocation
  truncated*. Se suele acompañar con `"relocation-model": "static"`.

### Framebuffer

Un framebuffer lineal es una matriz de píxeles en memoria. Para el píxel
`(x, y)` con 32 bits por píxel:

```
offset = y * pitch + x * 4        // pitch: bytes por fila, puede ser > ancho*4
```

El formato del color sale de las máscaras (posición y tamaño de R, G y B); no
asumas BGR. Para texto, una fuente bitmap de 8×16 (por ejemplo en formato PSF,
*PC Screen Font*) embebida con `include_bytes!`: cada carácter son 16 bytes y
cada bit es un píxel encendido o apagado.

Rendimiento: el framebuffer suele mapearse como memoria no cacheable (o
*write-combining* si se configura el PAT), y **leer** de él es muy lento. Por eso
el scroll no se hace copiando el framebuffer sobre sí mismo: se mantiene una
grilla de caracteres en RAM (o un *back buffer*) y se redibuja, o se escribe
siempre desde RAM hacia el framebuffer.

### Firmware para QEMU

QEMU usa SeaBIOS por defecto. Para UEFI se usa **OVMF**, la compilación de EDK2
para máquinas virtuales (paquete `ovmf` en Ubuntu). Según la versión del paquete
viene como un archivo único (`/usr/share/ovmf/OVMF.fd`, se pasa con `-bios`) o
dividido en código y variables (`OVMF_CODE*.fd` y `OVMF_VARS*.fd` bajo
`/usr/share/OVMF/`, que se pasan como dos `-drive if=pflash`, el de variables
copiado a un archivo escribible).

## Práctica guiada

1. **Abstraer lo que hoy viene de `BootInfo`**. Definí una estructura propia en
   `src/boot.rs`:

   ```rust
   pub struct BootData {
       pub memory_map: &'static [MemoryRegion],   // tipo propio, no del bootloader
       pub phys_offset: u64,
       pub rsdp: Option<PhysAddr>,
       pub framebuffer: Option<FramebufferInfo>,
       pub cpus: &'static [CpuInfo],
   }
   ```

   Hacelo **antes de cambiar de bootloader**, con una implementación que
   traduzca desde `bootloader` 0.9. Así el cambio de bootloader toca un único
   archivo y podés comparar ambos arranques.

2. **Consola abstracta**: un trait `Console` con `write_str`, implementado por
   el driver VGA actual y por el puerto serie. `print!` escribe en la consola
   activa (o en todas). Cuando llegue el framebuffer será una implementación más.

3. **Migrar el arranque**:
   - Agregar el crate `limine` y quitar `bootloader` y `bootimage`.
   - Script de linker propio (por ejemplo `linker-x86_64.ld`) con base en
     `0xFFFF_FFFF_8000_0000`, pasado en [.cargo/config.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/.cargo/config.toml)
     con `-C link-arg=-T...`.
   - En [x86_64-hft.json](https://github.com/PTechSoftware/hft_kernel/blob/main/x86_64-hft.json): `"code-model": "kernel"` y
     `"relocation-model": "static"`.
   - Punto de entrada nuevo, `kmain`, con los requests.
   - Configuración de Limine (`limine.conf`; en versiones anteriores,
     `limine.cfg`) con la ruta del kernel y el protocolo `limine`.
   - Script que arme la imagen: ISO con `xorriso` y los binarios de Limine para
     BIOS y UEFI, siguiendo el ejemplo del repositorio de Limine. Reemplazá el
     runner de `bootimage` por ese script.
   - Actualizar [README.md](https://github.com/PTechSoftware/hft_kernel/blob/main/README.md), los scripts de setup y las tareas de
     VS Code.

4. **Probar bajo UEFI en QEMU** con OVMF, y también con SeaBIOS: la misma ISO
   debe arrancar en ambos.

5. **Consola sobre framebuffer**: fuente PSF 8×16 embebida, `draw_char(x, y,
   c, fg, bg)` píxel a píxel respetando `pitch` y máscaras, grilla de caracteres
   en RAM y scroll redibujando desde la grilla. Postergá cualquier otra
   optimización.

6. **Actualizar el toolchain**: sin `bootloader` 0.9 ya no hace falta fijar un
   nightly viejo. Actualizá [rust-toolchain.toml](https://github.com/PTechSoftware/hft_kernel/blob/main/rust-toolchain.toml) y
   revisá los cambios que arrastre en `x86_64` y en el target JSON.

## Cómo probarlo

- El mismo kernel arranca en QEMU con SeaBIOS y con OVMF.
- El mapa de memoria impreso por Limine suma una cantidad coherente con `-m`, y
  el asignador de frames de la lección 02 solo usa regiones *usable*.
- El RSDP recibido coincide con el que encontrabas buscando en memoria (en BIOS).
- `-smp 4`: la respuesta MP lista cuatro núcleos.
- La shell funciona sobre el framebuffer.
- Arranca desde un pendrive en una máquina real. El puerto serie no suele estar
  disponible ahí, así que la consola de framebuffer es la única salida de
  depuración: probarla bien antes.

## Errores típicos

- Código que asume direcciones del arranque anterior: el buffer VGA, la búsqueda
  del RSDP en la zona del BIOS, el offset de memoria física.
- Regiones del mapa de memoria con tipos nuevos (memoria reclamable del
  bootloader, del framebuffer, de ACPI) tratadas como libres o ignoradas.
  Reclamar la memoria del bootloader mientras sus tablas de páginas siguen en
  `CR3` es un triple fault garantizado.
- Requests sin `#[used]`, o fuera de la sección que el bootloader escanea: la
  respuesta queda en nulo y el `unwrap` hace panic sin salida visible.
- Olvidar `code-model = kernel`: errores de *relocation* al enlazar.
- Asumir que `pitch == ancho * 4`, o un orden de colores fijo.
- Leer del framebuffer para hacer scroll: la consola se vuelve inutilizable.
- En hardware real no hay teclado PS/2 garantizado: los teclados USB necesitan un
  driver xHCI, que es un proyecto grande. Para depurar en una máquina real, lo
  práctico es una placa con puerto serie.
- Secure Boot activado en la máquina real: el firmware rechaza el cargador sin
  firmar. Desactivalo para las pruebas.

## Ejercicios

### Básicos

1. Imprimí el mapa de memoria de Limine con los tipos y compará con el de
   `bootloader` 0.9 en la misma configuración de QEMU.
2. Escribí `FramebufferInfo` y una función que pinte un degradé usando las
   máscaras de color, para verificar que el formato se interpreta bien.
3. Usá `readelf -l` sobre el kernel y verificá que cada segmento tiene los
   permisos que esperás.

### Intermedios

1. Agregá un módulo de Limine (un archivo de texto) y mostralo con un comando
   `cat-mod` de la shell: es el embrión del initrd de la lección 13.
2. Implementá la consola de framebuffer con cursor, colores ANSI básicos y
   scroll desde la grilla.
3. Hacé que el kernel funcione arrancando con `bootloader` 0.9 **o** con Limine
   seleccionando una *feature* de Cargo, solo cambiando la implementación de
   `BootData`.

### Avanzados

1. Escribí un cargador UEFI mínimo con el crate `uefi`: leer el kernel ELF de la
   ESP, mapearlo, obtener GOP y RSDP, `ExitBootServices` (con reintento si
   cambió la `MapKey`) y saltar al kernel.
2. Configurá el PAT para mapear el framebuffer como *write-combining* y medí la
   diferencia al redibujar la pantalla completa.
3. Arrancá el kernel en una máquina real desde un pendrive y documentá qué tuviste
   que cambiar.

## Autoevaluación

1. ¿En qué modo está el CPU cuando el firmware UEFI ejecuta una aplicación en x86_64?
   <details><summary>Respuesta</summary>En modo largo de 64 bits, con paginación activa y un mapeo identidad de la memoria. No hay que pasar por modo real.</details>
2. ¿Qué pasa si asignás memoria entre `GetMemoryMap` y `ExitBootServices`?
   <details><summary>Respuesta</summary>El mapa cambia y la <code>MapKey</code> deja de ser válida, así que <code>ExitBootServices</code> falla. Hay que pedir el mapa de nuevo y reintentar sin hacer asignaciones en el medio.</details>
3. ¿Por qué bajo UEFI no se busca el RSDP en `0xE0000`–`0xFFFFF`?
   <details><summary>Respuesta</summary>Porque el firmware lo publica en la tabla de configuración de la System Table, identificado por un GUID; la zona de la BIOS no está garantizada. Limine lo entrega en su request RSDP.</details>
4. ¿Cómo se entera el kernel de lo que le dejó Limine si no recibe argumentos?
   <details><summary>Respuesta</summary>Declara requests estáticos con identificadores mágicos; Limine los encuentra en la imagen y, antes de saltar, escribe en cada uno un puntero a su respuesta.</details>
5. ¿Para qué sirve `code-model = kernel`?
   <details><summary>Respuesta</summary>Le indica al compilador que el código y los datos estáticos están en los 2 GiB superiores del espacio, donde sus direcciones se pueden codificar como inmediatos de 32 bits con signo. Sin eso, las relocaciones no caben y el enlace falla.</details>
6. ¿Por qué no se puede reutilizar enseguida la memoria "bootloader reclamable"?
   <details><summary>Respuesta</summary>Contiene las respuestas de los requests y las tablas de páginas activas, entre otras cosas. Hay que copiar lo que se necesite y cargar tablas propias antes de devolverla al asignador.</details>
7. ¿Por qué el scroll de la consola no copia el framebuffer sobre sí mismo?
   <details><summary>Respuesta</summary>Porque el framebuffer no es cacheable (o es write-combining) y leer de él es extremadamente lento. Se redibuja desde una copia en RAM.</details>
8. ¿Qué ventaja concreta da Limine para la lección 10?
   <details><summary>Respuesta</summary>Arranca los núcleos secundarios y los deja en modo largo, cada uno con su pila, esperando una dirección de entrada; evita escribir el trampolín de 16 bits y la secuencia INIT–SIPI–SIPI.</details>

## Listo cuando

- [ ] El kernel no depende de ningún tipo del crate `bootloader` fuera de un módulo.
- [ ] Arranca por UEFI con consola de framebuffer.
- [ ] El bootloader entrega el RSDP y la lista de núcleos.

## Bibliografía

### Esencial

- Repositorio de Limine, documento `PROTOCOL.md` (*The Limine Boot Protocol*).
  — Requests, respuestas, estado de la máquina al entrar y tipos del mapa de
  memoria. Leelo entero: es corto.
- OSDev Wiki, páginas *UEFI*, *Limine*, *Limine Bare Bones*, *Higher Half
  Kernel* y *PC Screen Font*. — Guías prácticas para cada paso de esta lección.
- UEFI Forum. *Unified Extensible Firmware Interface (UEFI) Specification*
  (versión 2.10 o posterior), capítulos *Boot Manager*, *Services — Boot
  Services* (`GetMemoryMap`, `ExitBootServices`) y la sección del *Graphics
  Output Protocol*. — La fuente definitiva; se consulta, no se lee de corrido.

### Complementaria

- Zimmer, V., Rothman, M., Marisetty, S. *Beyond BIOS: Developing with the
  Unified Extensible Firmware Interface*, 3.ª ed., De Gruyter, 2017. — Cómo
  está organizado UEFI por dentro (fases SEC, PEI, DXE, BDS).
- Intel. *Intel 64 and IA-32 Architectures Software Developer's Manual*, vol.
  3A, capítulo *Processor Management and Initialization*, sección sobre la
  inicialización del modo IA-32e. — Lo que hace un bootloader BIOS para llegar
  a modo largo.
- *Multiboot2 Specification* (GNU). — La alternativa estándar de GRUB y la
  forma de su estructura de información, útil para comparar.
- Documentación del crate `uefi` (uefi-rs) y su libro. — Si encarás el cargador
  UEFI propio.
- Documentación de `bootloader` 0.11 (rust-osdev). — Si preferís quedarte en el
  mismo ecosistema.
- Manual de GNU `ld`, capítulo *Linker Scripts*; y Levine, J. *Linkers and
  Loaders*, Morgan Kaufmann, 1999. — Para entender el script de linker y las
  relocaciones.

### Papers y artículos

- Serie de white papers *A Tour Beyond BIOS* (Intel / proyecto TianoCore). —
  Documentos técnicos sobre la implementación de EDK2, la base de OVMF.
- Oppermann, P. *Writing an OS in Rust*, post *A Minimal Rust Kernel*. — Cómo
  arranca hoy el proyecto (BIOS + `bootimage`); útil para contrastar qué cambia
  con Limine.

### Código para leer

- Plantillas oficiales de Limine (*C template*) y las plantillas en Rust del
  ecosistema Limine. — Script de linker, `limine.conf` y armado de la ISO listos
  para copiar.
- Crate `limine` (limine-rs). — Las definiciones de requests en Rust.
- `rust-osdev/bootloader` 0.11. — Un cargador BIOS + UEFI completo escrito en Rust.
- EDK2 (`OvmfPkg`). — El firmware que vas a ejecutar en QEMU.

Bibliografía general del curso: [recursos.md](#recursos).


---

<a id="lec-10"></a>

# 10 — Multiprocesador (SMP)

> **Prerrequisitos:** lecciones 05 (APIC), 06 (tiempo), 07 (scheduler), 08 (sincronización); idealmente 09 (arranque moderno) · **Archivos que vas a tocar:** [gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs), [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs), `src/execution/`, un módulo nuevo `src/smp/` · **Dificultad:** ★★★

## Objetivos de aprendizaje

Al terminar vas a poder:

- Explicar cómo arranca un núcleo secundario en x86_64, desde el modo real hasta el modo largo, y qué hace la secuencia INIT–SIPI–SIPI.
- Programar el registro ICR del Local APIC para enviar IPI a un núcleo, a todos o a uno mismo.
- Diseñar el estado por CPU y accederlo en O(1) a través del registro `GS`.
- Razonar sobre el modelo de memoria x86-TSO y saber cuándo hace falta una barrera.
- Implementar un TLB shootdown correcto y un scheduler con una cola por núcleo.

## Lectura previa

1. **Intel SDM Vol. 3A, capítulo "Multiple-Processor Management"**, secciones sobre el protocolo de inicialización MP y el ejemplo de arranque de los AP. Es la descripción oficial de INIT–SIPI–SIPI, con los tiempos de espera.
2. **Intel SDM Vol. 3A, capítulo "Advanced Programmable Interrupt Controller (APIC)"**, sección "Issuing Interprocessor Interrupts" (formato del ICR). Lo vas a usar en cada IPI.
3. **OSDev Wiki, "SMP"** y **"Symmetric Multiprocessing"**: la versión práctica, con el trampolín explicado.
4. **Sewell et al., "x86-TSO"** (CACM, 2010), secciones 1–3. Diez páginas que explican de una vez qué reordena y qué no un x86. Si vas a leer una sola cosa sobre modelos de memoria, que sea esta.

## Teoría

### BSP y AP

Al encender, el hardware elige un núcleo como *bootstrap processor* (BSP); los demás son *application processors* (AP) y quedan en estado de espera de INIT (*wait-for-SIPI*). Todo lo que hiciste hasta ahora corrió en el BSP. El bit 8 del MSR `IA32_APIC_BASE` (`0x1B`) indica si el núcleo actual es el BSP.

| Bit(s) de `IA32_APIC_BASE` | Significado |
|---|---|
| 8 | BSP |
| 10 | x2APIC habilitado |
| 11 | APIC habilitado globalmente |
| 12–51 | Dirección física base del LAPIC (por defecto `0xFEE0_0000`) |

La lista de núcleos (con su APIC ID) viene de la MADT (lección 05): entradas *Processor Local APIC* (tipo 0) o *Processor Local x2APIC* (tipo 9), con el flag *Enabled* o *Online Capable*. El APIC ID no tiene por qué ser contiguo: no lo uses como índice de arreglo sin una tabla de traducción.

### El registro ICR y las IPI

Las IPI se envían escribiendo el *Interrupt Command Register* del LAPIC. En modo xAPIC son dos registros de 32 bits: alta (`0x310`) y baja (`0x300`). **Se escribe primero la alta**, porque la escritura de la baja es la que dispara el envío.

| Bits (ICR bajo) | Campo | Valores |
|---|---|---|
| 0–7 | Vector | Para SIPI: página de inicio (`dirección >> 12`) |
| 8–10 | Modo de entrega | `000` fixed, `100` NMI, `101` INIT, `110` start-up |
| 11 | Modo de destino | 0 físico, 1 lógico |
| 12 | Estado de entrega | 1 = pendiente (solo lectura) |
| 14 | Nivel | 1 = assert |
| 15 | Disparo | 0 flanco, 1 nivel |
| 18–19 | Atajo de destino | `00` ninguno, `01` uno mismo, `10` todos, `11` todos menos uno mismo |

En el ICR alto, los bits 24–31 llevan el APIC ID de destino. En x2APIC el ICR es un único MSR de 64 bits (`0x830`), el destino ocupa los 32 bits altos y no hay que sondear el bit de entrega pendiente.

```rust
unsafe fn send_ipi(lapic: *mut u32, apic_id: u8, low: u32) {
    let icr_hi = lapic.byte_add(0x310);
    let icr_lo = lapic.byte_add(0x300);
    icr_hi.write_volatile((apic_id as u32) << 24);
    icr_lo.write_volatile(low);
    while icr_lo.read_volatile() & (1 << 12) != 0 {
        core::hint::spin_loop();
    }
}
```

### Secuencia INIT–SIPI–SIPI

```
 BSP                                         AP (detenido)
  │  ICR = INIT, assert (0x0000_4500)            │
  ├─────────────────────────────────────────────►│ reset parcial, espera SIPI
  │  esperar 10 ms                               │
  │  ICR = SIPI | vector 0x08 (0x0000_4608)      │
  ├─────────────────────────────────────────────►│ arranca en modo real
  │  esperar 200 µs                              │ CS:IP = 0x0800:0000 → físico 0x8000
  │  ICR = SIPI | vector 0x08 (segundo intento)  │
  ├─────────────────────────────────────────────►│ (se ignora si ya arrancó)
  │  esperar bandera "estoy vivo" del AP         │
  │◄─────────────────────────────────────────────┤ trampolín: real → protegido → largo
```

El vector del SIPI es el número de página: el AP empieza a ejecutar en `vector × 0x1000`, en **modo real de 16 bits**. Por eso el trampolín tiene que estar en un frame por debajo de 1 MiB (la lección 02 te pidió dejar esa zona fuera del asignador general).

El trampolín hace, en orden:

1. `cli`, cargar una GDT temporal con `lgdt` y poner `CR0.PE` → modo protegido de 32 bits.
2. Habilitar PAE (`CR4.PAE`, bit 5) y cargar `CR3` con la tabla de nivel 4 del kernel. Ojo: `CR3` es de 32 bits en este punto, así que la tabla tiene que estar por debajo de 4 GiB, o usar una tabla temporal.
3. Poner `EFER.LME` (bit 8 del MSR `0xC000_0080`) y, si lo usás, `EFER.NXE` (bit 11).
4. Poner `CR0.PG` (bit 31) → modo de compatibilidad; un salto lejano a un segmento de código de 64 bits → modo largo.
5. Cargar la pila que le dejó el BSP y saltar a la función Rust de entrada del AP.

El BSP le pasa los parámetros (CR3, pila, dirección de entrada, ID lógico) escribiéndolos en posiciones fijas del propio frame del trampolín.

Con **Limine** (lección 09) todo esto desaparece: la respuesta de multiprocesador (*MP request*; en revisiones anteriores del protocolo, *SMP request*) trae una entrada por núcleo, y basta escribir en su campo `goto_address` la función de entrada; el AP salta ahí ya en modo largo, con una pila propia y el argumento que le dejes en `extra_argument`.

### Estado por CPU y el registro `GS`

Cada núcleo necesita su propia copia de: GDT y TSS (las pilas IST y `rsp0` son por núcleo), LAPIC habilitado, tarea actual, tarea idle, cola de listas y contador de preempción. La IDT, en cambio, puede ser compartida.

En 64 bits los segmentos `FS` y `GS` conservan una *base* configurable por MSR, y es la forma estándar de llegar al estado local:

| MSR | Dirección | Uso |
|---|---|---|
| `IA32_FS_BASE` | `0xC000_0100` | TLS de usuario (lección 11) |
| `IA32_GS_BASE` | `0xC000_0101` | Base de `GS` activa |
| `IA32_KERNEL_GS_BASE` | `0xC000_0102` | Valor que intercambia `swapgs` (lección 11) |

El truco habitual es que el primer campo de la estructura apunte a sí misma, para obtener un puntero normal con una sola instrucción:

```rust
#[repr(C, align(64))]
pub struct PerCpu {
    self_ptr: *const PerCpu,   // offset 0: siempre el primero
    pub id: u32,               // índice lógico 0..n
    pub apic_id: u32,
    pub preempt_count: u32,
    pub current: *mut Task,
    pub idle: *mut Task,
    // cola de listas, estadísticas, ...
}

#[inline(always)]
pub fn this_cpu() -> &'static PerCpu {
    let p: *const PerCpu;
    unsafe { core::arch::asm!("mov {}, gs:[0]", out(reg) p, options(nostack, preserves_flags, readonly)) };
    unsafe { &*p }
}
```

`align(64)` pone cada estructura en su propia línea de caché y evita *false sharing* entre núcleos.

### Modelo de memoria: x86-TSO

En un solo núcleo, el programa ve sus propias escrituras en orden. Entre núcleos no siempre. En x86 la única reordenación visible es que **una lectura puede adelantarse a una escritura anterior a otra dirección**, porque la escritura espera en el *store buffer*:

```
CPU 0            CPU 1
x = 1            y = 1
r0 = y           r1 = x
// resultado posible: r0 == 0 && r1 == 0
```

Para impedirlo hace falta `mfence` (en Rust, `fence(SeqCst)` o una operación atómica `SeqCst`/con prefijo `lock`). Lo demás (lectura-lectura, escritura-escritura, lectura-escritura) no se reordena en el hardware... pero el **compilador** sí puede reordenar si no usás atómicos con el orden correcto. Por eso la regla de la lección 08 sigue: escribí `Acquire`/`Release` aunque x86 "lo haga solo".

### TLB shootdown

Cada núcleo tiene su TLB y no hay coherencia por hardware entre TLBs. Si el núcleo 0 desmapea una página que el núcleo 1 tiene cacheada, el núcleo 1 puede seguir accediendo al frame viejo (que quizá ya se reasignó). El protocolo:

```
núcleo iniciador                         otros núcleos
1. modificar la tabla de páginas
2. invlpg local
3. publicar {dirección, contador = n}
4. IPI (vector TLB) a los afectados ───► 5. handler: invlpg(dirección)
                                         6. decrementar contador, EOI
7. esperar contador == 0
8. recién ahora liberar el frame
```

El paso 8 es el que importa: liberar antes de que todos confirmen es un *use-after-free* del hardware. Con un solo espacio de direcciones y pocos desmapeos, avisar a todos los núcleos es suficiente; optimizaciones como agrupar invalidaciones o seguir qué núcleos usan cada espacio de direcciones vienen después.

### Scheduler multinúcleo

| Diseño | Ventaja | Problema |
|---|---|---|
| Cola global con un lock | Balanceo perfecto, simple | Contención del lock; las tareas saltan de caché en caché |
| Cola por núcleo | Sin contención, buena localidad | Hay que balancear a mano |
| Cola por núcleo + robo de trabajo | Lo mejor de ambos | Más código; cuidado con el orden de locks al robar |

Para robar trabajo entre dos colas, tomá los locks siempre en el mismo orden (por ejemplo, por ID de núcleo creciente) para no tener deadlock.

## Práctica guiada

1. **Estructura por CPU con un solo núcleo.** Definí `PerCpu`, creá la del BSP, escribí su dirección en `IA32_GS_BASE` y migrá a ella las variables globales del scheduler (tarea actual, cola, contador de preempción). Todo debería seguir funcionando igual: es un refactor puro, y es mucho más fácil hacerlo antes de tener varios núcleos.

2. **GDT, TSS y pilas de interrupción por núcleo.** Hoy [gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs) tiene una única GDT y un único TSS en `lazy_static`. Convertilo en una función `init_for_cpu(id)` que reserve (con el heap de la lección 04) una GDT, un TSS y una pila de double fault **con página de guarda** por núcleo, y que los guarde en `PerCpu`. Una GDT tiene que vivir para siempre (`'static`): usá `Box::leak`.

3. **Contar núcleos.** Con la MADT (lección 05) o la respuesta de Limine, armá la lista de `(id lógico, apic_id)` e imprimila.

4. **Arrancar los AP.**
   - Con Limine: para cada entrada distinta del BSP, guardar el `PerCpu` en `extra_argument` y escribir `goto_address = ap_entry`.
   - A mano: ensamblar el trampolín (con `global_asm!` o un `.bin` incluido con `include_bytes!`), copiarlo a `0x8000`, escribir los parámetros y enviar INIT–SIPI–SIPI **a un núcleo por vez**, esperando a que marque su bandera de vida antes de seguir con el siguiente. Las esperas de 10 ms y 200 µs salen del reloj de la lección 06.

5. **Entrada del AP.**

   ```rust
   extern "C" fn ap_entry(cpu: &'static mut PerCpu) -> ! {
       gdt::init_for_cpu(cpu.id);   // su GDT y su TSS
       idt::load();                 // la IDT compartida
       set_gs_base(cpu);
       lapic::init_local();         // vector espurio, timer, TPR = 0
       time::check_tsc_sync();      // comparar contra el BSP
       ONLINE.fetch_add(1, Ordering::Release);
       x86_64::instructions::interrupts::enable();
       scheduler::run_idle()        // nunca retorna
   }
   ```

6. **Revisar todos los locks.** Con un solo núcleo, deshabilitar interrupciones equivalía a exclusión mutua; ya no. Buscá en el código `without_interrupts`, `lazy_static` y `static mut`: cada dato global necesita un lock real o pasar a ser por CPU. Volvé a correr los tests de la lección 08.

7. **IPI de servicio.** Reservá vectores (lección 05) para: replanificar, invalidar TLB y detenerse. Escribí `send_ipi(cpu, vector)` y `broadcast_ipi(vector)` (atajo `11`, todos menos uno mismo).

8. **Scheduler multinúcleo.** Una cola por CPU, más:
   - **Afinidad**: `cpu_mask: u64` por tarea.
   - **Despertar remoto**: `wake(task)` encola en la CPU de la tarea y, si no es la actual, le envía la IPI de replanificación.
   - **Robo de trabajo**: la tarea idle, antes de `hlt`, intenta robar de la cola más larga.

9. **TLB shootdown** según el protocolo de la teoría. Exponé una única función `unmap_and_flush(rango)` en `src/memory/` para que nadie desmapee sin avisar.

10. **Panic multinúcleo.** El primero que entra en el panic toma un `AtomicBool`, envía NMI (modo de entrega `100`) a los demás para congelarlos y recién entonces imprime. Si dos núcleos entran a la vez, el segundo se queda en `hlt`.

11. **Consola**: prefijo `[cpuN]` en los logs y un `IrqSpinLock` (lección 08) alrededor de cada línea completa.

## Cómo probarlo

- `qemu -smp 4`: el kernel informa cuatro núcleos activos.
- Una tarea fijada por núcleo imprimiendo su identificador de CPU.
- Los tests de contadores y colas de la lección 08 con tareas en núcleos distintos.
- Tarea que hace `sleep` en un núcleo y es despertada desde otro.
- Test de shootdown: una tarea en el núcleo 1 lee una página en bucle; el núcleo 0 la desmapea; la tarea tiene que recibir un page fault en la lectura siguiente, no un dato viejo.
- Repetir todo con `-smp 1`, `-smp 2` y `-smp 16`: los errores de concurrencia dependen de la cantidad de núcleos.
- En el monitor de QEMU, `info cpus` e `info lapic` para ver el estado de cada núcleo.

## Errores típicos

- Dos AP arrancando a la vez con la misma pila del trampolín. Arrancarlos de a uno, o darle a cada uno su pila.
- `this_cpu()` usado con preempción habilitada: la tarea migra a otro núcleo entre la lectura y el uso. Debe usarse con preempción deshabilitada.
- Estado que seguía siendo global sin querer: el `lazy_static` del teclado, el mapper de páginas, el asignador.
- Olvidar habilitar el LAPIC en el AP: el núcleo arranca pero no recibe timer ni IPI.
- Escribir el ICR bajo antes que el alto: la IPI sale con el destino anterior.
- Tabla de páginas por encima de 4 GiB cargada desde el trampolín en modo de 32 bits.
- Liberar un frame antes de que todos los núcleos confirmen el shootdown.
- *False sharing*: dos variables de núcleos distintos en la misma línea de caché. No rompe nada, pero degrada el rendimiento de forma difícil de ver.

## Ejercicios

### Básicos

1. Imprimí, para cada núcleo, su APIC ID leído del registro `0x20` del LAPIC (bits 24–31) y comparalo con el de la MADT.
2. Escribí un comando `cpus` en la shell que muestre los núcleos activos, su tarea actual y cuántos ticks lleva cada uno.
3. Enviá una IPI "self" (atajo `01`) y verificá que el handler corre en el mismo núcleo.

### Intermedios

1. Reproducí el ejemplo de reordenamiento de x86-TSO (dos núcleos, `x`/`y`, `r0`/`r1`) con atómicos `Relaxed` en un bucle de un millón de iteraciones, contá cuántas veces aparece `r0 == r1 == 0`, y mostrá que desaparece con `fence(SeqCst)`.
2. Implementá el robo de trabajo y medí, con 64 tareas de cómputo y `-smp 4`, cuánto tarda el conjunto con y sin robo.
3. Agregá un contador de IPI enviadas y recibidas por núcleo y exponelo en `cpus`.

### Avanzados

1. Si usaste Limine, escribí igual el trampolín a mano detrás de una opción de compilación, y arrancá los AP con INIT–SIPI–SIPI.
2. Implementá *lazy TLB*: no envíes la IPI de shootdown a núcleos que están corriendo la tarea idle; que invaliden todo al salir de ella.
3. Pasá el LAPIC a modo x2APIC (bit 10 de `IA32_APIC_BASE`) y reescribí `send_ipi` sobre el MSR `0x830`.

## Autoevaluación

1. ¿Por qué el trampolín tiene que estar por debajo de 1 MiB?
   <details><summary>Respuesta</summary>El AP arranca en modo real, donde solo puede direccionar el primer megabyte, y el vector del SIPI (8 bits) solo codifica páginas de <code>0x00000</code> a <code>0xFF000</code>.</details>

2. ¿Por qué se envían dos SIPI?
   <details><summary>Respuesta</summary>Por robustez: la especificación MP recomienda reintentar por si el primero se pierde. Un AP que ya arrancó ignora el segundo SIPI, porque solo los acepta en el estado de espera posterior a INIT.</details>

3. ¿Qué pasa si escribís el ICR bajo antes que el alto?
   <details><summary>Respuesta</summary>La escritura del ICR bajo dispara el envío, así que la IPI sale con el destino que había en el ICR alto de un envío anterior.</details>

4. ¿Por qué la IDT puede compartirse entre núcleos pero el TSS no?
   <details><summary>Respuesta</summary>La IDT es de solo lectura (vector → handler, igual para todos). El TSS contiene las pilas (<code>rsp0</code>, IST) a las que el CPU salta al recibir una interrupción; si dos núcleos compartieran pila, una interrupción simultánea pisaría los datos del otro.</details>

5. ¿Qué reordenamiento permite x86-TSO y cómo se evita?
   <details><summary>Respuesta</summary>Que una lectura se complete antes que una escritura anterior a otra dirección (por el store buffer). Se evita con <code>mfence</code> o con una instrucción con prefijo <code>lock</code> entre ambas.</details>

6. ¿Por qué `this_cpu()` requiere preempción deshabilitada?
   <details><summary>Respuesta</summary>Porque la tarea podría ser desalojada y reanudada en otro núcleo entre que obtiene el puntero y lo usa, y terminaría modificando el estado de un núcleo que no es el suyo.</details>

7. En un TLB shootdown, ¿por qué el iniciador espera la confirmación antes de liberar el frame?
   <details><summary>Respuesta</summary>Porque hasta que cada núcleo ejecute <code>invlpg</code>, su TLB todavía traduce a ese frame; si se reasigna antes, otro núcleo podría leer o escribir memoria que ya pertenece a otro uso.</details>

8. ¿Qué ventaja tiene una cola por núcleo sobre una global, y qué problema introduce?
   <details><summary>Respuesta</summary>Elimina la contención del lock y mantiene a las tareas en la caché del mismo núcleo. Introduce desbalanceo: un núcleo puede estar ocioso mientras otro tiene trabajo pendiente, lo que obliga a robar o migrar tareas.</details>

## Listo cuando

- [ ] Todos los núcleos arrancan y corren su tarea idle.
- [ ] Las tareas se pueden fijar a un núcleo y despertar desde otro.
- [ ] Hay TLB shootdown y un panic que detiene a todos los núcleos.
- [ ] Los tests de concurrencia pasan con varios núcleos.

## Bibliografía

### Esencial

- **Intel**, *Intel 64 and IA-32 Architectures Software Developer's Manual*, Vol. 3A, capítulo "Multiple-Processor Management" — protocolo de arranque MP, INIT–SIPI–SIPI y ordenamiento de memoria ("Memory Ordering").
- **Intel**, SDM Vol. 3A, capítulo "Advanced Programmable Interrupt Controller (APIC)" — ICR, IPI, x2APIC.
- **P. Sewell, S. Sarkar, S. Owens, F. Zappa Nardelli, M. Myreen**, "x86-TSO: A Rigorous and Usable Programmer's Model for x86 Multiprocessors", *Communications of the ACM* 53(7), 2010 — el modelo de memoria de x86 en términos de store buffers.
- **OSDev Wiki**, artículos "SMP" y "Symmetric Multiprocessing" — trampolín y arranque de AP paso a paso.

### Complementaria

- **Intel**, *MultiProcessor Specification*, versión 1.4 (1997) — origen del protocolo de arranque; el apéndice B describe la secuencia y los tiempos.
- **AMD**, *AMD64 Architecture Programmer's Manual*, Vol. 2, capítulos sobre el APIC y "Memory System" — otra explicación, a veces más clara, del APIC y del orden de memoria.
- **P. McKenney**, *Is Parallel Programming Hard, And, If So, What Can You Do About It?* (perfbook, edición en línea), capítulos "Hardware and its Habits" y apéndice "Memory Barriers" — por qué existen las barreras y cuánto cuestan.
- **M. Bos**, *Rust Atomics and Locks* (O'Reilly, 2023), capítulos 3 ("Memory Ordering") y 7 ("Understanding the Processor") — el modelo de Rust contrastado con x86 y ARM.
- **R. Arpaci-Dusseau, A. Arpaci-Dusseau**, *Operating Systems: Three Easy Pieces*, capítulo "Multiprocessor Scheduling (Advanced)" — colas únicas vs. por núcleo, afinidad y balanceo.
- **R. Cox, F. Kaashoek, R. Morris**, *xv6: a simple, Unix-like teaching operating system*, capítulos "Locking" y "Scheduling" — un kernel multinúcleo completo en pocas líneas.

### Papers y artículos

- **S. Boyd-Wickizer et al.**, "An Analysis of Linux Scalability to Many Cores", OSDI 2010 — qué estructuras de un kernel real dejan de escalar con muchos núcleos y por qué.
- **A. Baumann et al.**, "The Multikernel: A New OS Architecture for Scalable Multicore Systems", SOSP 2009 — la alternativa radical: tratar cada núcleo como un nodo que se comunica por mensajes.
- **N. Amit**, "Optimizing the TLB Shootdown Algorithm with Page Access Tracking", USENIX ATC 2017 — cuánto cuesta un shootdown y cómo evitar los innecesarios.
- **J. Mellor-Crummey, M. Scott**, "Algorithms for Scalable Synchronization on Shared-Memory Multiprocessors", ACM TOCS 9(1), 1991 — spinlocks que escalan (MCS); útil cuando tus locks empiecen a contender.

### Código para leer

- **xv6 (x86, versión histórica)**: `entryother.S` (trampolín) y `mp.c`/`lapic.c` (arranque de AP) — el ejemplo mínimo más legible.
- **Linux**: `arch/x86/kernel/smpboot.c` y `arch/x86/realmode/rm/trampoline_64.S` — la versión industrial.
- **Redox OS** y **Hermit**: arranque de AP y estado por CPU escritos en Rust.
- **Limine**: documento del protocolo (`PROTOCOL.md`), sección de la petición MP.

Ver también [recursos.md](#recursos) y, para el repaso de modos del procesador, [00-fundamentos.md](#lec-00).


---

<a id="lec-11"></a>

# 11 — Modo usuario y syscalls

> **Prerrequisitos:** lecciones 03 (paginación), 04 (heap), 07 (scheduler), 08 (sincronización); 10 si ya tenés SMP · **Archivos que vas a tocar:** [gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs), [idt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/idt.rs), `src/memory/`, `src/execution/`, módulos nuevos `src/syscall/` y `src/process/`, un crate nuevo para la biblioteca de usuario · **Dificultad:** ★★★

## Objetivos de aprendizaje

Al terminar vas a poder:

- Explicar cómo el hardware aísla ring 3 de ring 0 (segmentos, bit `U/S` de las páginas, SMEP/SMAP) y cómo se cruza esa frontera en ambos sentidos.
- Configurar `syscall`/`sysret` (MSR `EFER`, `STAR`, `LSTAR`, `SFMASK`) y escribir el punto de entrada en ensamblador, con `swapgs` y cambio de pila.
- Diseñar un espacio de direcciones por proceso que comparta la mitad alta del kernel.
- Cargar un ejecutable ELF estático y arrancarlo en ring 3.
- Validar todo dato que viene de usuario y convertir las excepciones de ring 3 en la muerte del proceso, no del kernel.

## Lectura previa

1. **OSTEP, capítulo 6 "Mechanism: Limited Direct Execution"** — el problema conceptual: dejar correr código ajeno a velocidad nativa sin perder el control. Corto y fundamental.
2. **xv6 book, capítulo "Traps and system calls"** — cómo un kernel real (chico) entra y sale del modo usuario; leelo con el código al lado.
3. **Intel SDM Vol. 2B, entradas de `SYSCALL`, `SYSRET` y `SWAPGS`** — el pseudocódigo de cada instrucción. Son dos páginas cada una y cada línea importa.
4. **OSDev Wiki, "Getting to Ring 3"** — la versión práctica del primer `iretq` a usuario.

## Teoría

### Qué protege a quién

| Mecanismo | Qué impide |
|---|---|
| CPL = 3 (bits bajos de `CS`) | Instrucciones privilegiadas: `cli`, `hlt`, `lgdt`, `mov cr3`, `wrmsr`, `in`/`out` (según IOPL) |
| Bit `U/S` en las entradas de página | Que ring 3 lea, escriba o ejecute páginas del kernel. Tiene que estar en los **cuatro** niveles |
| `CR3` por proceso | Que un proceso vea la memoria de otro |
| SMEP (`CR4` bit 20) | Que el kernel **ejecute** código en páginas de usuario |
| SMAP (`CR4` bit 21) | Que el kernel **acceda** a páginas de usuario sin abrirlo explícitamente con `stac`/`clac` (flag `AC`, bit 18 de `RFLAGS`) |
| UMIP (`CR4` bit 11) | Que ring 3 ejecute `sgdt`, `sidt`, `str` y similares (que filtran direcciones del kernel) |

### La GDT del proyecto y los selectores

[gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs) agrega las entradas en este orden, que es exactamente el que exige `sysret`:

| Índice | Selector | Entrada | Con RPL 3 |
|---|---|---|---|
| 0 | `0x00` | Nula | — |
| 1 | `0x08` | Código de kernel | — |
| 2 | `0x10` | Datos de kernel | — |
| 3 | `0x18` | Datos de usuario | `0x1B` |
| 4 | `0x20` | Código de usuario (64 bits) | `0x23` |
| 5–6 | `0x28` | TSS (ocupa dos entradas) | — |

### `syscall` y `sysret`

`syscall` es una llamada lejana sin pila ni tabla: todo lo que necesita sale de MSR.

| MSR | Dirección | Contenido |
|---|---|---|
| `EFER` | `0xC000_0080` | Bit 0 `SCE` habilita `syscall`; bit 8 `LME`; bit 10 `LMA`; bit 11 `NXE` |
| `STAR` | `0xC000_0081` | Bits 32–47: base para `syscall` (`CS` = base, `SS` = base + 8). Bits 48–63: base para `sysret` (`SS` = base + 8, `CS` 64 bits = base + 16, ambos con RPL 3) |
| `LSTAR` | `0xC000_0082` | Dirección del punto de entrada en modo largo |
| `CSTAR` | `0xC000_0083` | Entrada para modo compatibilidad (no la vas a usar) |
| `SFMASK` | `0xC000_0084` | Bits de `RFLAGS` que se **limpian** al entrar |

Con la GDT de arriba: `STAR[47:32] = 0x08` y `STAR[63:48] = 0x10`, de modo que `sysret` carga `SS = 0x10 + 8 = 0x18 | 3` y `CS = 0x10 + 16 = 0x20 | 3`. En `SFMASK` poné al menos `IF` (`0x200`), `DF` (`0x400`), `TF` (`0x100`) y `AC` (`0x40000`).

Lo que hace `syscall`, en orden:

```
RCX    ← RIP           (dirección de retorno)
R11    ← RFLAGS
RFLAGS ← RFLAGS & ~SFMASK
CS, SS ← derivados de STAR[47:32]
RIP    ← LSTAR
// RSP NO cambia: seguís en la pila de usuario
```

Y `sysretq`, al revés: `RIP ← RCX`, `RFLAGS ← R11`, selectores de `STAR[63:48]`, CPL = 3. Tampoco toca `RSP`.

Convención de argumentos (la de Linux, que conviene copiar): número en `rax`; argumentos en `rdi`, `rsi`, `rdx`, `r10`, `r8`, `r9` (`r10` en lugar de `rcx` porque `syscall` pisa `rcx`); resultado en `rax`, con errores como valores negativos `-errno`.

### Entrar a ring 3 la primera vez: `iretq`

No hay una instrucción para "bajar" de privilegio; se simula el regreso de una interrupción. `iretq` desapila cinco valores:

```
          direcciones altas
        ┌──────────────────────┐
        │ SS     = 0x1B        │
        │ RSP    = tope pila U │
        │ RFLAGS = 0x202 (IF)  │
        │ CS     = 0x23        │
 RSP ─► │ RIP    = entrada     │
        └──────────────────────┘
          direcciones bajas
```

### Volver a ring 0 y el TSS

Ante una interrupción o excepción en ring 3, el CPU carga `RSP` desde `TSS.rsp0` (en el crate `x86_64`, `privilege_stack_table[0]`) **antes** de apilar el marco. Por eso `rsp0` tiene que apuntar al tope de la pila de kernel de la tarea que está corriendo, y actualizarse en cada cambio de contexto. Si no, dos tareas comparten pila de kernel y la segunda interrupción pisa a la primera.

`syscall` no consulta el TSS: el punto de entrada cambia de pila a mano. Para encontrar la pila de kernel sin tocar registros de usuario se usa `swapgs`, que intercambia `IA32_GS_BASE` con `IA32_KERNEL_GS_BASE` (`0xC000_0102`). Convención: mientras corre usuario, `GS` tiene la base de usuario y `KERNEL_GS_BASE` apunta a la estructura por CPU (lección 10).

### El punto de entrada

```asm
syscall_entry:
    swapgs                        ; GS → PerCpu
    mov   gs:[USER_RSP_OFF], rsp  ; guardar la pila de usuario
    mov   rsp, gs:[KSTACK_OFF]    ; pila de kernel de la tarea actual
    push  qword ptr gs:[USER_RSP_OFF]
    push  r11                     ; RFLAGS de usuario
    push  rcx                     ; RIP de usuario
    push  rax                     ; número de syscall
    push  rdi, rsi, rdx, r10, r8, r9, rbx, rbp, r12–r15   ; (uno por línea)
    mov   rdi, rsp                ; &SyscallFrame
    call  syscall_dispatch        ; Rust: extern "C" fn(&mut SyscallFrame)
    ; pop en orden inverso, rax = resultado
    ; validar que RCX es canónico; si no, salir por iretq
    mov   rsp, [pila de usuario guardada]
    swapgs
    sysretq
```

Pila de kernel durante la syscall:

```
 tope de la pila de kernel (TSS.rsp0 / PerCpu.kstack)
 ├─ RSP de usuario
 ├─ R11 (RFLAGS)
 ├─ RCX (RIP)
 ├─ RAX (número → resultado)
 ├─ RDI RSI RDX R10 R8 R9        argumentos
 ├─ RBX RBP R12 R13 R14 R15      callee-saved de usuario
 └─ ◄── RSP al llamar a syscall_dispatch
```

Interrupciones: entraste con `IF = 0` gracias a `SFMASK`. Habilitalas en `syscall_dispatch` una vez que la pila de kernel es válida; así una syscall larga puede ser desalojada.

### Espacio de direcciones de un proceso

```
0xFFFF_FFFF_FFFF_FFFF ┌──────────────────────────┐
                      │ kernel (mitad alta)      │  mismas entradas de nivel 4 (256–511)
                      │ compartido por todos     │  en todos los procesos, sin U/S
0xFFFF_8000_0000_0000 ├──────────────────────────┤
                      │  agujero no canónico     │
0x0000_7FFF_FFFF_FFFF ├──────────────────────────┤
                      │ pila de usuario  ↓       │
                      │ (página de guarda)       │
                      │ mmap / bibliotecas       │
                      │ heap (brk)  ↑            │
                      │ .bss .data  (RW, NX)     │
                      │ .text       (RX)         │
0x0000_0000_0040_0000 ├──────────────────────────┤
                      │ página 0 sin mapear      │  atrapa punteros nulos
0x0000_0000_0000_0000 └──────────────────────────┘
```

Crear un proceso es: asignar un frame para su tabla de nivel 4, copiar las entradas 256–511 de la tabla del kernel (así el kernel se ve igual desde cualquier proceso) y dejar en cero la mitad baja. Las tablas de niveles inferiores del kernel quedan compartidas; mapear algo nuevo en el kernel después de crear procesos solo funciona sin más si ya existían las 256 tablas de nivel 3 (preasignarlas al arrancar resuelve el problema).

Nota: desde Meltdown, los kernels de producción separan también las tablas del kernel en modo usuario (KPTI). No hace falta para aprender, pero conviene saber que existe.

### ELF en lo justo

| Campo | Dónde | Qué verificar |
|---|---|---|
| `e_ident` | cabecera, bytes 0–15 | `7F 45 4C 46`, clase 64 bits (2), little-endian (1) |
| `e_type` | cabecera | `ET_EXEC` (2); `ET_DYN` (3) si es PIE |
| `e_machine` | cabecera | `EM_X86_64` (62) |
| `e_entry` | cabecera | Dirección de `_start` |
| `e_phoff`, `e_phnum` | cabecera | Dónde están los *program headers* |
| `p_type` | program header | Cargar solo `PT_LOAD` (1) |
| `p_flags` | program header | `PF_X` = 1, `PF_W` = 2, `PF_R` = 4 → flags de página |
| `p_offset`, `p_filesz` | program header | Bytes a copiar del archivo |
| `p_vaddr`, `p_memsz` | program header | Dónde va y cuánto ocupa; `p_memsz > p_filesz` es `.bss`, se rellena con ceros |

### Código de error del page fault

Con procesos, el handler de page fault decide entre "es un error del proceso", "hay que mapear perezosamente" o "es un bug del kernel":

| Bit | Nombre | 1 significa |
|---|---|---|
| 0 | P | La página estaba presente (violación de permisos) |
| 1 | W/R | Fue una escritura |
| 2 | U/S | Ocurrió en ring 3 |
| 3 | RSVD | Bit reservado puesto en una entrada |
| 4 | I/D | Fue una búsqueda de instrucción |

## Práctica guiada

1. **Verificar la GDT.** No cambies el orden de [gdt.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/processor/gdt.rs): `sysret` exige datos de usuario inmediatamente antes que código de usuario. Imprimí los selectores al arrancar y compará con la tabla de la teoría.

2. **Primer salto a ring 3.** Mapeá dos páginas con `USER_ACCESSIBLE`: una de código (con `jmp $`, los bytes `EB FE`) y una de pila. Configurá `TSS.rsp0` con una pila de kernel válida y entrá con `iretq`:

   ```rust
   unsafe fn enter_user(entry: u64, user_rsp: u64) -> ! {
       core::arch::asm!(
           "push {ss}", "push {rsp}", "push {rflags}", "push {cs}", "push {rip}",
           "iretq",
           ss = in(reg) 0x1Bu64, rsp = in(reg) user_rsp, rflags = in(reg) 0x202u64,
           cs = in(reg) 0x23u64, rip = in(reg) entry, options(noreturn),
       );
   }
   ```

   Verificá que el timer sigue interrumpiendo (el contador de ticks avanza): eso prueba que `TSS.rsp0` está bien.

3. **Probar la protección.** Cambiá el código por `FA` (`cli`) o `F4` (`hlt`): tenés que recibir un GPF con `CS` de ring 3 en el marco. Ese handler todavía hace panic; lo arreglás en el paso 9.

4. **Habilitar `syscall`.** `EFER |= SCE`, `STAR`, `LSTAR`, `SFMASK` según la teoría. El crate `x86_64` trae `Efer`, `Star`, `LStar` y `SFMask` en `registers::model_specific`; `Star::write` incluso valida la relación entre selectores.

5. **Punto de entrada** con `#[unsafe(naked)]` y `naked_asm!`, siguiendo el esqueleto de la teoría. Agregá a `PerCpu` (lección 10) los campos `kstack` y `user_rsp`; si todavía tenés un solo núcleo, una estructura estática alcanza, pero hacé igual el `swapgs` desde el principio.

6. **Tabla de syscalls**, empezando por lo mínimo:

   | Número | Nombre | Firma |
   |---|---|---|
   | 0 | `exit` | `(code) -> !` |
   | 1 | `write` | `(fd, ptr, len) -> isize` |
   | 2 | `yield` | `() -> 0` |
   | 3 | `sleep_ns` | `(ns) -> 0` |

   Despachá con un `match` sobre `frame.rax`; un número desconocido devuelve `-ENOSYS`.

7. **Validar los punteros de usuario.** Una función única que todas las syscalls usan:

   ```rust
   fn user_slice(ptr: u64, len: u64) -> Result<&'static [u8], Errno> {
       let end = ptr.checked_add(len).ok_or(Errno::EFAULT)?;
       if end > USER_TOP { return Err(Errno::EFAULT); }
       // verificar que cada página del rango está mapeada con USER_ACCESSIBLE
       // copiar a un buffer del kernel bajo stac/clac si SMAP está activo
   }
   ```

   Habilitá SMEP y SMAP en `CR4` y comprobá que un acceso accidental a memoria de usuario desde el kernel produce un page fault.

8. **Procesos.** Estructura `Process { pid, page_table, threads, fds, ... }`. El cambio de contexto entre tareas de procesos distintos recarga `CR3` (y actualiza `rsp0`). Si el proceso no cambia, no recargues `CR3`: vacía la TLB.

9. **Excepciones en modo usuario.** En cada handler de fault, mirá `stack_frame.code_segment & 3`: si es 3, matá al proceso y llamá al scheduler; si es 0, sigue siendo panic. Con esto los handlers de la lección 01 toman su forma definitiva.

10. **Cargador ELF**: programas enlazados estáticamente, embebidos con `include_bytes!` hasta tener sistema de archivos (lección 13). El crate `xmas-elf` o `goblin` resuelve el parseo; mapeá cada `PT_LOAD` con sus permisos, rellená `.bss`, armá la pila de usuario y saltá a `e_entry`.

11. **Ciclo de vida**: `spawn(ruta)` → PID, `exit`, `wait(pid)`. `fork` exige duplicar el espacio de direcciones con *copy-on-write* (marcar las páginas como solo lectura en ambos y copiar en el page fault de escritura); `spawn` es bastante más simple para empezar.

12. **Descriptores de archivo**: tabla por proceso que asocia un número con un objeto del kernel. Con solo la consola en 0, 1 y 2 ya podés correr programas que leen y escriben texto; en la lección 13 se conecta con el VFS.

13. **Memoria de usuario**: `brk` o `mmap` anónimo, con asignación perezosa (mapear recién en el primer page fault con bit P = 0 dentro de una región válida).

14. **Biblioteca de usuario**: un crate `no_std` con los envoltorios de las syscalls, `_start`, un `#[panic_handler]` que llama a `exit` y un asignador sobre `brk`. La shell actual puede pasar a ser el primer programa de usuario.

15. **Después**: tuberías, señales, memoria compartida, hilos de usuario (con `FS_BASE` para TLS), usuarios y permisos. Cada uno es un tema en sí mismo.

## Cómo probarlo

- Un programa de usuario imprime por `write` y termina por `exit`.
- Un programa que ejecuta `cli` o `hlt` recibe un GPF y es terminado, sin afectar al kernel.
- Un programa que escribe en una dirección del kernel recibe un page fault.
- Una syscall con un puntero al kernel como argumento devuelve `-EFAULT`.
- Dos procesos con la misma dirección virtual ven datos distintos.
- Un programa en bucle infinito no congela el sistema (preempción en ring 3).
- `objdump -d` y `readelf -l` sobre el binario de usuario coinciden con lo que imprime el cargador.

## Errores típicos

- No actualizar `TSS.rsp0` al cambiar de tarea: la interrupción siguiente pisa la pila de otra tarea.
- `swapgs` desbalanceado: una interrupción que llega justo en la entrada de la syscall encuentra el `GS` equivocado. Los handlers de interrupción deben decidir si hacer `swapgs` según el `CS` guardado en el marco.
- `sysret` con un `RCX` no canónico: en CPUs Intel provoca un GPF **en ring 0 pero con la pila de usuario**, lo que permite a un proceso tomar el control del kernel (CVE-2012-0217). Validar la dirección de retorno o volver con `iretq` en ese caso.
- Páginas intermedias sin `USER_ACCESSIBLE`: el flag tiene que estar en los cuatro niveles.
- Leer un puntero de usuario dos veces (verificar y después usar): otro hilo puede cambiarlo en el medio (*TOCTOU*). Copiar una vez al kernel y trabajar sobre la copia.
- Olvidar que `syscall` pisa `rcx` y `r11`: la biblioteca de usuario tiene que declararlos como pisados en el `asm!`.
- Código de usuario que usa SSE con el kernel compilado sin soporte: hay que habilitarlo en `CR0`/`CR4` y guardar el estado por tarea con `fxsave`/`xsave` (ver lección 07).

## Ejercicios

### Básicos

1. Agregá la syscall `getpid` y un programa que la imprima.
2. Escribí un programa de usuario que provoque cada una de estas excepciones: división por cero, opcode inválido, page fault de lectura, page fault de escritura en `.text`. Verificá que el kernel informa la causa y sigue vivo.
3. Implementá `-ENOSYS` y un test que llame a una syscall inexistente.

### Intermedios

1. Implementá `spawn` + `wait` y un programa `init` que lance la shell y la relance si termina.
2. Implementá `brk` con asignación perezosa y medí cuántos page faults genera un programa que reserva 1 MiB y toca solo la primera página.
3. Medí con `rdtsc` el costo de ida y vuelta de una syscall vacía, y compará `syscall`/`sysret` contra una entrada por `int 0x80` con `iretq`.

### Avanzados

1. Implementá `fork` con *copy-on-write* y un contador de referencias por frame.
2. Usá PCID (`CR4` bit 17) para no vaciar la TLB en cada cambio de `CR3`, y medí la diferencia en un benchmark de cambios de proceso.
3. Hacé la interfaz compatible con Linux para `write` y `exit_group` (números 1 y 231) y corré un "hola mundo" compilado con `musl` estático.

## Autoevaluación

1. ¿Por qué `syscall` usa `r10` en lugar de `rcx` para el cuarto argumento?
   <details><summary>Respuesta</summary>Porque la instrucción guarda el <code>RIP</code> de retorno en <code>RCX</code> (y <code>RFLAGS</code> en <code>R11</code>), así que su valor se pierde al entrar.</details>

2. Con la GDT del proyecto, ¿qué valores van en `STAR[47:32]` y `STAR[63:48]`?
   <details><summary>Respuesta</summary><code>0x08</code> (código de kernel; <code>SS</code> = <code>0x10</code>) y <code>0x10</code> (de modo que <code>sysret</code> carga <code>SS</code> = <code>0x18|3</code> y <code>CS</code> = <code>0x20|3</code>).</details>

3. ¿Por qué el punto de entrada de `syscall` tiene que cambiar de pila a mano, y por qué en una interrupción no?
   <details><summary>Respuesta</summary><code>syscall</code> no consulta el TSS ni cambia <code>RSP</code>; seguir en la pila de usuario sería inseguro. Una interrupción que eleva el privilegio sí carga <code>RSP</code> desde <code>TSS.rsp0</code> automáticamente.</details>

4. ¿Qué problema resuelve `swapgs`?
   <details><summary>Respuesta</summary>Al entrar al kernel no hay ningún registro libre ni pila confiable; <code>swapgs</code> da acceso a la estructura por CPU (donde está la pila de kernel) sin destruir ningún registro de usuario.</details>

5. ¿Qué pasa si una página de usuario tiene `USER_ACCESSIBLE` en el nivel 1 pero no en el nivel 3?
   <details><summary>Respuesta</summary>El acceso desde ring 3 produce un page fault de protección: los permisos efectivos son la intersección de los cuatro niveles.</details>

6. ¿Qué diferencia a SMEP de SMAP?
   <details><summary>Respuesta</summary>SMEP impide que el kernel ejecute código en páginas de usuario; SMAP impide que lo lea o escriba, salvo dentro de una ventana abierta con <code>stac</code> y cerrada con <code>clac</code>.</details>

7. ¿Por qué todos los procesos comparten las entradas 256–511 de su tabla de nivel 4?
   <details><summary>Respuesta</summary>Para que el kernel esté mapeado igual en cualquier proceso: al entrar por una syscall o interrupción, el código y los datos del kernel son accesibles sin cambiar <code>CR3</code>.</details>

8. ¿Qué es un ataque TOCTOU sobre una syscall y cómo se evita?
   <details><summary>Respuesta</summary>El kernel verifica un dato en memoria de usuario y después lo vuelve a leer para usarlo; otro hilo lo modifica en el medio. Se evita copiando el dato al kernel una sola vez y trabajando sobre la copia.</details>

9. Al cargar un ELF, ¿qué significa `p_memsz > p_filesz`?
   <details><summary>Respuesta</summary>Que el segmento incluye <code>.bss</code>: los bytes entre <code>p_filesz</code> y <code>p_memsz</code> no están en el archivo y se rellenan con ceros.</details>

## Listo cuando

- [ ] Un ELF estático corre en ring 3 y usa syscalls.
- [ ] Un proceso que falla no afecta al kernel.
- [ ] Hay más de un proceso con espacios de direcciones separados.
- [ ] Un proceso puede lanzar a otro y esperar a que termine.
- [ ] Todo puntero de usuario pasa por una función de validación única.

## Bibliografía

### Esencial

- **R. Arpaci-Dusseau, A. Arpaci-Dusseau**, *Operating Systems: Three Easy Pieces*, capítulos 4 "The Abstraction: The Process", 5 "Interlude: Process API" y 6 "Mechanism: Limited Direct Execution" — el porqué de todo lo que hace esta lección.
- **R. Cox, F. Kaashoek, R. Morris**, *xv6: a simple, Unix-like teaching operating system* (MIT), capítulos "Operating system organization", "Page tables" y "Traps and system calls" — procesos, espacios de direcciones y entrada al kernel en un sistema completo.
- **Intel**, SDM Vol. 2 (entradas `SYSCALL`, `SYSRET`, `SWAPGS`, `IRET`) y Vol. 3A, capítulos "Protection" e "Interrupt and Exception Handling" — semántica exacta de cada transición de privilegio.
- **AMD**, *AMD64 Architecture Programmer's Manual* Vol. 2, sección "System-Call Extensions" — `STAR`/`LSTAR`/`SFMASK` explicados por quien los diseñó.

### Complementaria

- ***System V Application Binary Interface, AMD64 Architecture Processor Supplement*** — convención de llamadas, layout de la pila inicial de un proceso (`argc`, `argv`, `envp`, vector auxiliar) y apéndice sobre la convención de syscalls de Linux.
- ***Tool Interface Standard (TIS) Executable and Linking Format (ELF) Specification*** v1.2 y ***ELF-64 Object File Format*** — formato de cabeceras y *program headers*.
- **J. Levine**, *Linkers and Loaders* (Morgan Kaufmann, 1999), capítulos sobre formatos de objeto y carga — qué hace un cargador y por qué los segmentos están alineados a página.
- **OSDev Wiki**, "Getting to Ring 3", "SYSENTER" (cubre también `SYSCALL`) y "ELF".
- **Documentación del kernel Linux**, `Documentation/arch/x86/entry_64.rst` — las sutilezas de la entrada al kernel (`swapgs`, NMI, pilas) en un sistema de producción.

### Papers y artículos

- **D. Ritchie, K. Thompson**, "The UNIX Time-Sharing System", *Communications of the ACM* 17(7), 1974 — procesos, `fork`/`exec` y descriptores de archivo, en su forma original.
- **A. Baumann, J. Appavoo, O. Krieger, T. Roscoe**, "A fork() in the road", HotOS 2019 — por qué `spawn` es mejor punto de partida que `fork`.
- **L. Soares, M. Stumm**, "FlexSC: Flexible System Call Scheduling with Exception-Less System Calls", OSDI 2010 — el costo real de una syscall (contaminación de cachés y TLB), más allá de las instrucciones.
- **M. Lipp et al.**, "Meltdown: Reading Kernel Memory from User Space", USENIX Security 2018 — por qué compartir la mitad alta ya no alcanza en hardware vulnerable, y el origen de KPTI.
- **CVE-2012-0217** (aviso de US-CERT VU#649219) — la falla de `sysret` con dirección no canónica en CPUs Intel, que afectó a varios sistemas operativos.

### Código para leer

- **xv6-riscv**: `kernel/trap.c`, `kernel/proc.c`, `kernel/exec.c` — trap, procesos y cargador ELF en pocas líneas (RISC-V, pero los conceptos son los mismos).
- **Linux**: `arch/x86/entry/entry_64.S` (`entry_SYSCALL_64`) — el punto de entrada industrial.
- **Asterinas** y **Maestro**: kernels en Rust con interfaz de syscalls compatible con Linux.
- **Redox OS**: `syscall` y cargador ELF en Rust, sobre un microkernel.

Ver también [recursos.md](#recursos) y el repaso de modos y privilegios en [00-fundamentos.md](#lec-00).


---

<a id="lec-12"></a>

# 12 — PCI y modelo de drivers

> **Prerrequisitos:** lecciones 03 (paginación), 04 (heap), 05 (ACPI/APIC) · **Archivos que vas a tocar:** módulos nuevos `src/drivers/pci/`, `src/drivers/mod.rs`, `src/memory/` (MMIO y DMA), el asignador de vectores de la lección 05 · **Dificultad:** ★★☆

## Objetivos de aprendizaje

Al terminar vas a poder:

- Leer y escribir el espacio de configuración PCI por puertos y por ECAM, e interpretar la cabecera de tipo 0 y de tipo 1.
- Enumerar el bus recorriendo puentes y funciones múltiples.
- Decodificar los BAR (memoria/puertos, 32/64 bits, tamaño) y mapear MMIO con los atributos de caché correctos.
- Asignar memoria para DMA conociendo sus direcciones virtual y física.
- Programar interrupciones MSI y MSI-X con el formato de mensaje de x86.
- Escribir un modelo de drivers con `probe` que desacople la enumeración de los drivers concretos.

## Lectura previa

1. **OSDev Wiki, "PCI"** — layout del espacio de configuración y enumeración; es la referencia de bolsillo para toda la lección.
2. **Corbet, Rubini, Kroah-Hartman, *Linux Device Drivers* (3ª ed.), capítulo 12 "PCI Drivers"** — el modelo de `probe` y la tabla de identificadores, explicados desde el lado del driver.
3. **OSTEP, capítulo 36 "I/O Devices"** — polling vs. interrupciones vs. DMA, en diez páginas.
4. **OSDev Wiki, "PCI" sección "Message Signaled Interrupts"** (y el artículo "MSI") — antes del paso de MSI.

## Teoría

### Topología

PCI (y PCI Express, que mantiene el mismo modelo de software) es un árbol: el *host bridge* conecta el CPU con el bus 0, y los *puentes PCI-a-PCI* abren buses secundarios. Cada función se identifica por **bus:dispositivo.función** (BDF): 256 buses, 32 dispositivos por bus, 8 funciones por dispositivo. `lspci` en Linux muestra exactamente esta notación (`00:03.0`).

### Acceso al espacio de configuración

**Por puertos** (mecanismo #1, funciona siempre en x86, solo los primeros 256 bytes):

```
dirección = 1<<31 | bus<<16 | dispositivo<<11 | función<<8 | (offset & 0xFC)
out 0xCF8, dirección   ;  in 0xCFC → 32 bits
```

**ECAM** (PCIe): todo el espacio (4096 bytes por función) mapeado en memoria. La tabla ACPI `MCFG` da la base y el rango de buses de cada segmento:

```
dirección física = base + (bus << 20 | dispositivo << 15 | función << 12 | offset)
```

Un acceso a una función inexistente devuelve todos unos: Vendor ID `0xFFFF` significa "no hay nada".

### Cabecera común (tipo 0, dispositivos)

| Offset | Tamaño | Campo |
|---|---|---|
| `0x00` | 2 | Vendor ID |
| `0x02` | 2 | Device ID |
| `0x04` | 2 | Command |
| `0x06` | 2 | Status |
| `0x08` | 1 | Revision ID |
| `0x09` | 1 | Prog IF |
| `0x0A` | 1 | Subclass |
| `0x0B` | 1 | Class code |
| `0x0E` | 1 | Header type (bit 7 = multifunción; bits 0–6: 0 dispositivo, 1 puente PCI-PCI) |
| `0x10`–`0x24` | 6 × 4 | BAR0–BAR5 |
| `0x2C` | 2 | Subsystem Vendor ID |
| `0x2E` | 2 | Subsystem ID |
| `0x34` | 1 | Capabilities pointer (válido si Status bit 4 = 1) |
| `0x3C` | 1 | Interrupt line (IRQ legado, informativo) |
| `0x3D` | 1 | Interrupt pin (1 = INTA# … 4 = INTD#, 0 = ninguno) |

En los **puentes** (tipo 1) importan `0x18` (bus primario), `0x19` (bus secundario) y `0x1A` (bus subordinado): el bus secundario es el que hay que enumerar a continuación.

Bits del registro **Command** que vas a usar:

| Bit | Significado |
|---|---|
| 0 | Responder a accesos de E/S (puertos) |
| 1 | Responder a accesos de memoria (MMIO) |
| 2 | *Bus master*: el dispositivo puede iniciar DMA (y enviar MSI, que es una escritura a memoria) |
| 10 | Deshabilitar INTx |

Clases útiles: `0x01` almacenamiento (subclase `0x06` SATA/AHCI, `0x08` NVM/NVMe), `0x02` red (`0x00` Ethernet), `0x03` video, `0x06` puente (`0x04` PCI-PCI).

### BAR

| Bits | BAR de memoria | BAR de E/S |
|---|---|---|
| 0 | 0 | 1 |
| 1–2 | Tipo: `00` 32 bits, `10` 64 bits (usa también el BAR siguiente como parte alta) | — |
| 3 | Prefetchable | — |
| 4–31 | Dirección base (alineada a su tamaño) | Bits 2–31: puerto base |

Tamaño: con la decodificación de memoria desactivada en Command, escribir `0xFFFF_FFFF`, leer, restaurar el valor original; `tamaño = !(leído & !0xF) + 1` (para memoria). En un BAR de 64 bits, hacerlo en ambas mitades.

### Capabilities

Lista enlazada dentro del espacio de configuración: cada nodo empieza con `[ID: u8][siguiente: u8]`, y el primero lo indica el byte `0x34`.

| ID | Capability |
|---|---|
| `0x01` | Power Management |
| `0x05` | MSI |
| `0x09` | Específica del fabricante (virtio la usa para describir sus estructuras) |
| `0x10` | PCI Express |
| `0x11` | MSI-X |

### MSI y MSI-X en x86

Una interrupción MSI es **una escritura de 32 bits a memoria** que el chipset intercepta y entrega al LAPIC indicado. No hay líneas compartidas, ni I/O APIC, ni EOI al dispositivo: solo el EOI normal del LAPIC.

Dirección y dato del mensaje en x86:

```
dirección: 0xFEE0_0000 | (APIC ID destino << 12) | (RH << 3) | (DM << 2)
dato:      vector (bits 0–7) | modo de entrega (bits 8–10, 000 = fixed)
           | nivel (bit 14) | disparo (bit 15, 0 = flanco)
```

Con `RH = DM = 0` y modo fixed, el mensaje más simple es `addr = 0xFEE0_0000 | apic_id << 12`, `data = vector`.

**Capability MSI** (`0x05`):

| Offset | Campo |
|---|---|
| `+0x02` | Message Control: bit 0 habilitar; bits 1–3 vectores pedidos (log₂); bits 4–6 vectores otorgados; bit 7 soporta 64 bits; bit 8 enmascarado por vector |
| `+0x04` | Message Address (bajo) |
| `+0x08` | Message Address alto (si 64 bits) **o** Message Data (si 32 bits) |
| `+0x0C` | Message Data (si 64 bits) |

**Capability MSI-X** (`0x11`): hasta 2048 vectores, cada uno con su propio destino, y una tabla en memoria.

| Offset | Campo |
|---|---|
| `+0x02` | Message Control: bits 0–10 tamaño de tabla − 1; bit 14 enmascarar todo; bit 15 habilitar |
| `+0x04` | Table Offset (bits 3–31) / BIR (bits 0–2: qué BAR) |
| `+0x08` | PBA Offset / BIR (bits de pendientes) |

Cada entrada de la tabla MSI-X ocupa 16 bytes: dirección baja, dirección alta, dato y control (bit 0 = enmascarada). Las placas de red usan un vector por cola, y cada uno puede apuntar a un núcleo distinto: así se reparte la carga (y en la lección 15, se aíslan núcleos).

### MMIO y caché

Los registros de un dispositivo no son memoria: una lectura puede tener efectos (limpiar un bit de estado) y dos escrituras no pueden fusionarse. Por eso:

- Mapear con caché deshabilitada: flags `NO_CACHE` (PCD) y `WRITE_THROUGH` (PWT) en la entrada de página, más `NO_EXECUTE`. Con la PAT por defecto eso da memoria *uncacheable*.
- Acceder siempre con `read_volatile`/`write_volatile`, para que el compilador no elimine, combine ni reordene los accesos.
- En x86, los accesos a memoria UC no se reordenan entre sí, pero sí pueden reordenarse respecto de escrituras normales a RAM que el dispositivo va a leer por DMA: antes de "tocar el timbre" (escribir el registro que avisa al dispositivo), hace falta que los descriptores ya estén escritos. Una barrera (`fence(Release)` del lado del compilador, `sfence`/`mfence` si hay escrituras no temporales) lo garantiza.

### DMA

```
 CPU ──escribe descriptor──► RAM ◄──lee descriptor / buffer── dispositivo
  │                           ▲                                   │
  └──── escribe "timbre" (MMIO) ──────────────────────────────────┘
```

El dispositivo solo entiende **direcciones físicas**. Un buffer de DMA tiene que estar fijo (no se desmapea ni se mueve mientras el dispositivo lo usa), y si el dispositivo es de 32 bits, por debajo de 4 GiB. En x86 el DMA es coherente con la caché (el hardware hace *snooping*), así que no hace falta invalidar cachés a mano, a diferencia de muchas plataformas ARM.

Con una **IOMMU** (Intel VT-d, AMD-Vi) activa, el dispositivo ve direcciones de E/S que la IOMMU traduce: aísla los dispositivos entre sí y del kernel. QEMU no la emula salvo que la pidas (`-device intel-iommu`), así que podés ignorarla al principio.

## Práctica guiada

1. **Acceso a configuración por puertos.**

   ```rust
   pub struct PciAddr { pub bus: u8, pub dev: u8, pub func: u8 }

   pub fn read32(a: PciAddr, off: u8) -> u32 {
       let addr = 1u32 << 31 | (a.bus as u32) << 16 | (a.dev as u32) << 11
                | (a.func as u32) << 8 | (off as u32 & 0xFC);
       let _g = PCI_LOCK.lock();               // 0xCF8/0xCFC es un par: necesita lock
       unsafe {
           Port::<u32>::new(0xCF8).write(addr);
           Port::<u32>::new(0xCFC).read()
       }
   }
   ```

   Escribí también `read16`/`read8` (desplazando según `off & 3`) y `write32`. Detrás de un trait `ConfigAccess`, para poder cambiar a ECAM sin tocar el resto.

2. **Enumerar.** Recorrido recursivo desde el bus 0:

   ```
   scan_bus(b):
     para d en 0..32:
       si vendor(b,d,0) == 0xFFFF: seguir
       funciones = si header_type(b,d,0) & 0x80 { 0..8 } sino { 0..1 }
       para f en funciones:
         si vendor(b,d,f) == 0xFFFF: seguir
         registrar(b,d,f)
         si clase == 0x06 y subclase == 0x04: scan_bus(secundario(b,d,f))
   ```

   Guardá un `Vec<PciDevice>` con BDF, IDs, clase, subclase, prog IF y BAR decodificados. Agregá el comando `lspci`.

3. **Decodificar los BAR** como se explica en la teoría. Representalos con un enum:

   ```rust
   pub enum Bar {
       Memory { phys: u64, size: u64, prefetchable: bool, is64: bool },
       Io { port: u16, size: u32 },
       None,
   }
   ```

   Al encontrar un BAR de 64 bits, saltá el índice siguiente.

4. **Mapear MMIO.** `map_mmio(phys, size) -> VirtAddr` en la región de dispositivos de la lección 03, con `PRESENT | WRITABLE | NO_CACHE | WRITE_THROUGH | NO_EXECUTE`. Un asignador bump de direcciones virtuales alcanza: los mapeos de dispositivos casi nunca se liberan.

5. **Acceso a registros.** Una estructura por dispositivo con métodos por registro, en vez de offsets sueltos:

   ```rust
   pub struct Mmio { base: *mut u8 }
   impl Mmio {
       pub unsafe fn read32(&self, off: usize) -> u32 { self.base.add(off).cast::<u32>().read_volatile() }
       pub unsafe fn write32(&self, off: usize, v: u32) { self.base.add(off).cast::<u32>().write_volatile(v) }
   }
   ```

6. **Memoria para DMA.** Un asignador que entregue frames contiguos y fijos y devuelva ambas direcciones:

   ```rust
   pub struct DmaRegion { pub virt: VirtAddr, pub phys: PhysAddr, pub len: usize }
   pub fn dma_alloc(len: usize, below_4g: bool) -> Result<DmaRegion, OutOfMemory>;
   ```

   Si tenés el mapeo de toda la memoria física de la lección 03, `virt = offset + phys` y no hace falta mapear nada. Para contiguos grandes, el buddy de la lección 02 es la herramienta.

7. **Habilitar el dispositivo**: en Command, bit 1 (memoria) y bit 2 (*bus master*). Si vas a usar MSI, también el bit 10 (deshabilitar INTx).

8. **MSI y MSI-X.** Recorré las capabilities; preferí MSI-X si existe. Pedí vectores al asignador de la lección 05, registrá el handler, programá dirección y dato, y recién al final poné el bit de habilitar. En MSI-X, la tabla está en el BAR indicado por el BIR: mapeala con `map_mmio`.

9. **Modelo de drivers.**

   ```rust
   pub struct DeviceId { pub vendor: u16, pub device: u16 }

   pub trait PciDriver: Sync {
       fn name(&self) -> &'static str;
       fn ids(&self) -> &'static [DeviceId];
       fn probe(&self, dev: &PciDevice) -> Result<(), ProbeError>;
   }

   static DRIVERS: &[&dyn PciDriver] = &[&virtio_net::DRIVER, &e1000::DRIVER];
   ```

   Después de enumerar, para cada dispositivo se busca el primer driver cuyo `ids()` coincida y se llama a `probe`. El driver se queda con su dispositivo (MMIO, DMA, vectores) y se registra en la capa que corresponda (`NetDevice` en la lección 14, `BlockDevice` en la 13).

10. **ECAM** (opcional al principio): implementá `ConfigAccess` sobre la región de `MCFG` mapeada con `map_mmio`. Necesario para registros más allá del byte 256 (capabilities extendidas de PCIe).

## Dispositivos útiles en QEMU

| Dispositivo | Fabricante:modelo | Opción de QEMU |
|---|---|---|
| virtio-net | `1AF4:1000` (transicional), `1AF4:1041` (moderno) | `-device virtio-net-pci` |
| virtio-blk | `1AF4:1001` (transicional), `1AF4:1042` (moderno) | `-device virtio-blk-pci` |
| Intel e1000 | `8086:100E` | `-device e1000` |
| Intel e1000e | `8086:10D3` | `-device e1000e` |
| NVMe | clase `01`, subclase `08` | `-device nvme` |
| AHCI (SATA) | clase `01`, subclase `06` | `-device ahci` |

Con `-machine q35` tenés un chipset PCIe (con `MCFG` y ECAM); el `pc` por defecto emula el i440FX, solo PCI.

## Cómo probarlo

- `lspci` en el kernel coincide con `info pci` del monitor de QEMU.
- Agregar `-device e1000` y verlo aparecer; agregar dos y ver ambos.
- Con `-machine q35`, el resultado por ECAM coincide con el de puertos.
- Leer un registro conocido por MMIO: la dirección MAC del e1000 está en los registros `RAL0` (`0x5400`) y `RAH0` (`0x5404`); comparala con la que muestra `info network`.
- Una interrupción MSI llega al vector asignado: en el e1000, provocá una con el registro *Interrupt Cause Set*.

## Errores típicos

- Pasarle al dispositivo una dirección virtual en lugar de física.
- Olvidar activar *bus master*: el dispositivo acepta la configuración, pero nunca transfiere datos ni envía MSI.
- Leer registros MMIO con accesos normales: el compilador puede eliminarlos o reordenarlos.
- Mapear MMIO con caché habilitada: escrituras que no llegan, lecturas viejas.
- Tratar un BAR de 64 bits como dos de 32.
- Medir el tamaño de un BAR sin restaurar después el valor original.
- Usar el par `0xCF8`/`0xCFC` sin lock desde dos contextos: uno escribe la dirección y el otro lee el dato equivocado.
- Habilitar MSI antes de programar dirección y dato: la primera interrupción va a cualquier lado.
- En máquinas reales con IOMMU activa, el DMA requiere configurar la IOMMU o deshabilitarla en el firmware.

## Ejercicios

### Básicos

1. Hacé que `lspci` muestre nombres legibles de clase ("Ethernet controller", "SATA controller") con una tabla chica.
2. Imprimí todos los BAR de cada dispositivo con tipo y tamaño.
3. Listá las capabilities de cada dispositivo (ID y offset).

### Intermedios

1. Implementá ECAM y un test que compare los primeros 64 bytes de cada función leídos por ambos métodos.
2. Programá MSI-X en el virtio-net con un vector por cola, cada uno apuntando a un núcleo distinto (si ya tenés lección 10).
3. Escribí un driver mínimo del e1000 que solo lea la MAC y el estado del enlace (registro `STATUS`, `0x0008`, bit 1).

### Avanzados

1. Soportá *hot-plug* simulado: volvé a enumerar a pedido y detectá dispositivos nuevos agregados con `device_add` desde el monitor de QEMU.
2. Activá la IOMMU emulada (`-machine q35 -device intel-iommu`) y configurá una tabla de traducción que solo permita al dispositivo de red acceder a sus buffers.
3. Diseñá un "registro tipado" con el crate `volatile` o macros propias que impida escribir registros de solo lectura en tiempo de compilación.

## Autoevaluación

1. ¿Qué significa leer `0xFFFF` como Vendor ID?
   <details><summary>Respuesta</summary>Que no hay ninguna función en esa posición: el bus devuelve todos unos cuando nadie responde.</details>

2. ¿Por qué el acceso por puertos `0xCF8`/`0xCFC` necesita un lock?
   <details><summary>Respuesta</summary>Porque es una operación de dos pasos sobre un estado global (el registro de dirección); si otro contexto escribe otra dirección en el medio, la lectura devuelve el dato de otro dispositivo.</details>

3. ¿Cómo se calcula el tamaño de un BAR de memoria de 32 bits?
   <details><summary>Respuesta</summary>Escribiendo <code>0xFFFF_FFFF</code>, leyendo, enmascarando los 4 bits bajos de tipo, invirtiendo y sumando 1; después se restaura el valor original.</details>

4. ¿Por qué un dispositivo necesita *bus master* para enviar MSI?
   <details><summary>Respuesta</summary>Porque una MSI es una escritura a memoria iniciada por el dispositivo, igual que el DMA; sin <i>bus master</i> no puede iniciar transacciones.</details>

5. ¿Qué dirección y dato hay que programar para que una MSI llegue al vector 0x40 del núcleo con APIC ID 2?
   <details><summary>Respuesta</summary>Dirección <code>0xFEE0_2000</code> (<code>0xFEE0_0000 | 2 &lt;&lt; 12</code>), dato <code>0x0040</code> (modo fixed, flanco).</details>

6. ¿Qué ventajas tiene MSI-X sobre MSI?
   <details><summary>Respuesta</summary>Muchos más vectores (hasta 2048), cada uno con su propia dirección (y por lo tanto su propio núcleo destino) y enmascarable de forma individual, con la tabla en un BAR en lugar del espacio de configuración.</details>

7. ¿Por qué los registros MMIO se mapean sin caché y se acceden con `volatile`?
   <details><summary>Respuesta</summary>Sin caché, para que cada lectura y escritura llegue realmente al dispositivo; con <code>volatile</code>, para que el compilador no elimine, combine ni reordene accesos que tienen efectos.</details>

8. ¿Por qué en x86 no hace falta invalidar la caché antes de que un dispositivo lea un buffer por DMA?
   <details><summary>Respuesta</summary>Porque el DMA en x86 es coherente: el hardware hace <i>snooping</i> de las cachés del CPU. Lo que sí hace falta es el orden: que los datos estén escritos antes de avisar al dispositivo.</details>

## Listo cuando

- [ ] El kernel enumera los dispositivos PCI, incluyendo los que están detrás de puentes.
- [ ] Hay funciones comunes para MMIO, DMA e interrupciones MSI/MSI-X.
- [ ] Un driver se registra y recibe su dispositivo por `probe`.

## Bibliografía

### Esencial

- **OSDev Wiki**, artículos "PCI", "PCI Express" y "MSI" — layout, enumeración y formato de mensajes, con la precisión justa para implementar.
- **J. Corbet, A. Rubini, G. Kroah-Hartman**, *Linux Device Drivers*, 3ª ed. (O'Reilly, 2005, libre en línea), capítulos 9 "Communicating with Hardware", 10 "Interrupt Handling", 12 "PCI Drivers" y 15 "Memory Mapping and DMA" — el modelo de drivers de Linux, MMIO, barreras y DMA. Algunas APIs cambiaron; los conceptos no.
- **R. Arpaci-Dusseau, A. Arpaci-Dusseau**, *Operating Systems: Three Easy Pieces*, capítulo 36 "I/O Devices" — polling, interrupciones y DMA desde la teoría.

### Complementaria

- **PCI-SIG**, *PCI Local Bus Specification*, revisión 3.0 — capítulo de espacio de configuración y sección de MSI/MSI-X; la fuente primaria (de pago, pero suele encontrarse en bibliotecas universitarias).
- **PCI-SIG**, *PCI Express Base Specification* — ECAM, capabilities extendidas.
- **R. Budruk, D. Anderson, T. Shanley**, *PCI Express System Architecture* (MindShare / Addison-Wesley, 2003) — la explicación más legible de PCIe, incluido el espacio de configuración y las interrupciones.
- **Intel**, SDM Vol. 3A, capítulo "Advanced Programmable Interrupt Controller (APIC)", sección "Message Signalled Interrupts" — formato de dirección y dato de MSI en x86.
- **Intel**, *Virtualization Technology for Directed I/O (VT-d) Architecture Specification* — cuando quieras usar la IOMMU.
- **PCI ID Repository** (`pci-ids.ucw.cz`) — base de datos de fabricantes y modelos, la misma que usa `lspci`.
- **Intel**, *PCI/PCI-X Family of Gigabit Ethernet Controllers Software Developer's Manual* (8254x) — registros del e1000 para los ejercicios.

### Papers y artículos

- **P. Emmerich et al.**, "The Case for Writing Network Drivers in High-Level Programming Languages", ANCS 2019 — drivers de red (incluido uno en Rust) escritos para ser leídos; muestra MMIO y DMA sin capas.
- **J. Mogul, K. K. Ramakrishnan**, "Eliminating Receive Livelock in an Interrupt-Driven Kernel", ACM TOCS 15(3), 1997 — por qué un driver no puede depender solo de interrupciones; prepara la lección 14.
- **M. Ben-Yehuda et al.**, "The Price of Safety: Evaluating IOMMU Performance", Ottawa Linux Symposium 2007 — cuánto cuesta aislar dispositivos con la IOMMU.

### Código para leer

- **Linux**: `drivers/pci/probe.c` (enumeración) y `drivers/pci/msi/` (MSI/MSI-X).
- **ixy** (`github.com/emmericp/ixy`) y su versión en Rust **ixy.rs** — inicialización PCI, mapeo de BAR y DMA en pocos cientos de líneas.
- **Redox OS**: `pcid`, el servicio de enumeración PCI, escrito en Rust.
- **virtio-drivers** (crate de Rust) — capa de transporte PCI de virtio, útil para la lección 14.

Ver también [recursos.md](#recursos) y el glosario en [glosario.md](#glosario).


---

<a id="lec-13"></a>

# 13 — Almacenamiento y sistema de archivos

> **Prerrequisitos:** lecciones 04 (heap), 07–08 (scheduler y sincronización),
> 11 (procesos y descriptores), 12 (PCI, MMIO, DMA) · **Archivos que vas a tocar:**
> `src/fs/` (nuevo: `vfs.rs`, `initrd.rs`, `devfs.rs`, `fat32.rs` o `ext2.rs`),
> `src/drivers/block/` (nuevo: `virtio_blk.rs`), `src/drivers/virtio/` (compartido
> con la lección 14), la tabla de syscalls de la lección 11 · **Dificultad:** ★★★

## Objetivos de aprendizaje

Al terminar vas a poder:

- Explicar la pila completa que hay entre un `read(fd, buf, n)` de usuario y un
  sector físico: descriptor → archivo abierto → inodo → sistema de archivos →
  caché de bloques → driver → DMA.
- Diseñar un VFS con traits de Rust que permita montar varios sistemas de
  archivos y tratar consola, archivos y (más adelante) sockets con la misma interfaz.
- Escribir un driver virtio-blk sobre *virtqueues* split, entendiendo el
  protocolo de propiedad de los buffers entre driver y dispositivo.
- Leer a mano las estructuras en disco de GPT, FAT32 y ext2, y localizar un
  archivo a partir de su ruta.
- Razonar sobre consistencia ante cortes de energía: qué se rompe si se escribe
  en el orden equivocado, y qué resuelven `fsck` y el *journaling*.

## Lectura previa

1. **OSTEP**, capítulos *Files and Directories* y *File System Implementation*.
   Construyen un sistema de archivos tipo Unix (VSFS) desde cero: inodos,
   bitmaps, directorios, la secuencia de accesos para abrir y leer un archivo.
   Es exactamente el modelo mental que necesitás para el VFS y para ext2.
2. **xv6 book** (MIT, versión RISC-V), capítulo *File system*. Muestra las siete
   capas de un sistema de archivos real en unas 2000 líneas: disco, caché de
   bloques, log, inodos, directorios, rutas, descriptores. Leé el código junto
   con el texto.
3. **VIRTIO spec v1.2**, secciones *Basic Facilities of a Virtio Device*
   (status, features, virtqueues), *Split Virtqueues* y *Block Device*. Es corta
   y precisa; leerla antes evita adivinar.
4. (Opcional) **Kleiman, "Vnodes"** (1986): diez páginas que explican de dónde
   sale la idea de VFS y por qué la interfaz tiene la forma que tiene.

## Teoría

### 1. Las capas, de arriba hacia abajo

```
 proceso:   read(fd=3, buf, 4096)
              │  syscall (lección 11)
 ┌────────────▼─────────────┐
 │ tabla de descriptores    │  fd → Arc<OpenFile>  (por proceso)
 ├──────────────────────────┤
 │ OpenFile                 │  offset actual, flags (O_RDONLY…), Arc<dyn Inode>
 ├──────────────────────────┤
 │ VFS                      │  resolución de rutas, montajes, caché de dentries
 ├──────────────────────────┤
 │ FS concreto (FAT32/ext2) │  traduce (inodo, offset) → número de bloque
 ├──────────────────────────┤
 │ caché de bloques         │  bloque → buffer en RAM, sucio/limpio, LRU
 ├──────────────────────────┤
 │ BlockDevice              │  read_blocks(lba, buf) / write_blocks
 ├──────────────────────────┤
 │ driver virtio-blk / NVMe │  descriptores, DMA, interrupción de completado
 └──────────────────────────┘
```

Dos ideas para no perder de vista:

- **El offset vive en el archivo abierto, no en el inodo ni en el descriptor.**
  Dos `open` del mismo archivo tienen offsets independientes; un `dup` o un
  `fork` comparten el mismo `OpenFile` y por lo tanto el offset. Por eso el
  descriptor guarda un `Arc<OpenFile>`.
- **Cada capa habla en sus unidades**: el proceso en bytes, el FS en bloques
  lógicos (1–4 KiB), el dispositivo en sectores (512 o 4096 bytes). Las
  conversiones son una fuente constante de errores por uno.

### 2. Dispositivos de bloques

Un dispositivo de bloques expone un arreglo de sectores direccionados por LBA
(*Logical Block Address*), empezando en 0. No hay "archivos" a este nivel.

- **Tamaño de sector**: 512 bytes es lo clásico; los discos modernos tienen
  sectores físicos de 4096 (y a veces lógicos de 4096, "4Kn"). virtio-blk
  **siempre** expresa la posición en unidades de 512 bytes, aunque el dispositivo
  informe un `blk_size` mayor en su configuración.
- **Atomicidad**: lo único que el hardware garantiza (y no siempre) es que la
  escritura de un sector sea atómica. Una escritura de varios sectores puede
  quedar a medias si se corta la luz. Todo el diseño de consistencia parte de ahí.
- **Escrituras reordenadas**: el disco (y su caché interna) puede completar
  escrituras en otro orden. Para imponer orden existe el comando *flush*
  (`VIRTIO_BLK_T_FLUSH`, o `FLUSH` en NVMe).

```rust
pub trait BlockDevice: Send + Sync {
    /// Tamaño de bloque lógico que expone este dispositivo (512 o 4096).
    fn block_size(&self) -> usize;
    fn block_count(&self) -> u64;
    /// `buf.len()` debe ser múltiplo de `block_size()`.
    fn read_blocks(&self, lba: u64, buf: &mut [u8]) -> Result<(), IoError>;
    fn write_blocks(&self, lba: u64, buf: &[u8]) -> Result<(), IoError>;
    fn flush(&self) -> Result<(), IoError>;
}
```

### 3. Virtqueues split (virtio 1.x)

virtio es el modelo de dispositivo que vas a usar tanto acá como en la lección
14, así que vale la pena entenderlo bien una vez. Una *virtqueue* split son tres
áreas en memoria compartida, cada una con un dueño:

| Área | La escribe | Contenido |
|---|---|---|
| *Descriptor table* | Driver | `queue_size` descriptores de 16 bytes |
| *Available ring* | Driver | Qué cadenas de descriptores le entrega al dispositivo |
| *Used ring* | Dispositivo | Qué cadenas ya procesó, y cuántos bytes escribió |

```rust
#[repr(C, align(16))]
struct VirtqDesc {
    addr: u64,   // dirección FÍSICA del buffer
    len: u32,
    flags: u16,  // NEXT = 1, WRITE = 2 (el dispositivo escribe), INDIRECT = 4
    next: u16,   // índice del siguiente descriptor si NEXT
}

#[repr(C, align(2))]
struct VirtqAvail<const N: usize> {
    flags: u16,          // bit 0: NO_INTERRUPT (sugerencia al dispositivo)
    idx: u16,            // próximo hueco que el driver va a llenar (libre, con wrap)
    ring: [u16; N],      // índices de cabezas de cadena
    used_event: u16,     // solo con VIRTIO_F_EVENT_IDX
}

#[repr(C)]
struct VirtqUsedElem { id: u32, len: u32 }  // id = cabeza de la cadena

#[repr(C, align(4))]
struct VirtqUsed<const N: usize> {
    flags: u16,          // bit 0: NO_NOTIFY (sugerencia al driver)
    idx: u16,
    ring: [VirtqUsedElem; N],
    avail_event: u16,
}
```

El protocolo para enviar un pedido:

1. Tomar descriptores libres (el driver lleva su propia lista libre), llenarlos
   y encadenarlos con `NEXT`.
2. Escribir el índice de la cabeza en `avail.ring[avail.idx % N]`.
3. **Barrera de escritura**: el dispositivo no debe ver el nuevo `idx` antes que
   el contenido del anillo.
4. `avail.idx = avail.idx.wrapping_add(1)`.
5. **Barrera** y, salvo que `used.flags` diga `NO_NOTIFY`, *notificar* al
   dispositivo escribiendo el número de cola en su registro de notificación.

Para recoger completados: comparar `used.idx` con el último que procesaste
(`last_used`, que guardás vos). Cada elemento entre ambos es una cadena
terminada; devolvé sus descriptores a la lista libre. `idx` es un contador de 16
bits que da la vuelta: comparar siempre con `wrapping_sub`, nunca con `<`.

`queue_size` es potencia de dos y lo propone el dispositivo (el driver puede
pedir menos). Las alineaciones del estándar moderno son 16 / 2 / 4 bytes como
en las estructuras de arriba; la interfaz *legacy* exige además que el anillo
*used* empiece en un límite de 4096 bytes, lo que obliga a calcular el layout a
mano. Es otro motivo para preferir la interfaz moderna (`disable-legacy=on`).

### 4. El dispositivo virtio-blk

Secuencia de inicialización común a todo virtio (spec, *Device Initialization*):

```
status = 0                         // reset
status |= ACKNOWLEDGE (1)          // "te vi"
status |= DRIVER (2)               // "sé manejarte"
leer device_features; escribir driver_features (subconjunto)
status |= FEATURES_OK (8); releer: si no quedó en 1, el dispositivo rechazó → FAILED (128)
configurar las virtqueues (tamaño, direcciones físicas, habilitar)
status |= DRIVER_OK (4)            // a partir de acá el dispositivo trabaja
```

Cada pedido de bloque es una cadena de tres descriptores:

| # | Contenido | Escribe | Flags |
|---|---|---|---|
| 1 | Cabecera: `type: u32`, `reserved: u32`, `sector: u64` (16 bytes) | Driver | `NEXT` |
| 2 | Datos (múltiplo de 512) | Dispositivo si es lectura | `NEXT` (+ `WRITE` si lectura) |
| 3 | `status: u8` | Dispositivo | `WRITE` |

`type`: `IN = 0` (leer), `OUT = 1` (escribir), `FLUSH = 4`. `status`: `OK = 0`,
`IOERR = 1`, `UNSUPP = 2`. La configuración del dispositivo empieza con
`capacity: u64`, en sectores de 512 bytes.

Todos los campos de virtio 1.x son *little-endian*, igual que x86: en este
dispositivo no hay conversión de orden de bytes (a diferencia de la red).

### 5. NVMe y AHCI, en una tabla

| | virtio-blk | NVMe | AHCI (SATA) |
|---|---|---|---|
| Dónde existe | Solo VMs | VMs y hardware real moderno | Hardware real viejo |
| Colas | 1+ virtqueues | Pares *submission/completion*, hasta 64 Ki colas | 1 cola de 32 comandos por puerto |
| Notificación | Registro *notify* | *Doorbell* por cola | Registro `PxCI` |
| Comando | Cabecera de 16 bytes | Entrada SQ de 64 bytes, completado de 16 | FIS + tabla de comandos + PRDT |
| Complejidad | Baja | Media | Alta |

NVMe tiene la misma forma que virtio: anillos en memoria, un índice que avanza
y un registro para avisar. Si hiciste virtio-blk, NVMe es "otro formato de
descriptor". En NVMe el completado lleva un *phase bit* que se invierte en cada
vuelta del anillo: así el driver sabe qué entradas son nuevas sin un índice del
dispositivo.

### 6. Tablas de particiones: MBR y GPT

**MBR** (sector 0): código de arranque, tabla de 4 entradas de 16 bytes en el
offset `0x1BE` (446) y la firma `0x55 0xAA` en los bytes 510–511.

**GPT** (lo que usa UEFI):

```
LBA 0      MBR protector: una sola partición de tipo 0xEE que cubre el disco
LBA 1      Cabecera GPT primaria
LBA 2..33  Arreglo de entradas (típicamente 128 × 128 bytes = 32 sectores de 512)
  ...      particiones
LBA -33..-2  copia del arreglo de entradas
LBA -1     Cabecera GPT de respaldo
```

Cabecera GPT (campos que vas a usar):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 8 | Firma `"EFI PART"` |
| 8 | 4 | Revisión |
| 12 | 4 | Tamaño de la cabecera (92) |
| 16 | 4 | CRC32 de la cabecera (calculado con este campo en 0) |
| 24 | 8 | LBA de esta cabecera |
| 32 | 8 | LBA de la cabecera alternativa |
| 40 | 8 | Primer LBA utilizable |
| 48 | 8 | Último LBA utilizable |
| 56 | 16 | GUID del disco |
| 72 | 8 | LBA inicial del arreglo de entradas |
| 80 | 4 | Cantidad de entradas |
| 84 | 4 | Tamaño de cada entrada (128) |
| 88 | 4 | CRC32 del arreglo de entradas |

Entrada de partición: GUID de tipo (0, 16 bytes; todo ceros = vacía), GUID
único (16), LBA inicial (32, 8 bytes), LBA final **inclusivo** (40), atributos
(48), nombre en UTF-16LE (56, 72 bytes). Los GUID se guardan con los tres
primeros campos en *little-endian*, lo que hace que no coincidan "a ojo" con la
forma textual.

### 7. FAT32

FAT es una lista enlazada de *clusters* guardada en una tabla. Layout del volumen:

```
[sectores reservados (incluye el boot sector / BPB y FSInfo)] [FAT 1] [FAT 2] [región de datos: clusters 2, 3, 4, …]
```

Campos del BPB (sector 0 del volumen) que necesitás:

| Offset | Tamaño | Campo | Comentario |
|---|---|---|---|
| 11 | 2 | `BytsPerSec` | 512, 1024, 2048 o 4096 |
| 13 | 1 | `SecPerClus` | potencia de dos |
| 14 | 2 | `RsvdSecCnt` | sectores antes de la primera FAT |
| 16 | 1 | `NumFATs` | normalmente 2 |
| 17 | 2 | `RootEntCnt` | 0 en FAT32 |
| 32 | 4 | `TotSec32` | sectores totales |
| 36 | 4 | `FATSz32` | sectores por FAT |
| 44 | 4 | `RootClus` | cluster del directorio raíz (suele ser 2) |
| 48 | 2 | `FSInfo` | sector de FSInfo |
| 510 | 2 | Firma | `0x55 0xAA` |

Fórmulas:

```
primer_sector_datos  = RsvdSecCnt + NumFATs * FATSz32
sector_de_cluster(n) = primer_sector_datos + (n - 2) * SecPerClus
entrada_fat(n)       = u32 en el byte  RsvdSecCnt*BytsPerSec + 4*n   (solo 28 bits válidos)
```

Valores de una entrada de FAT (enmascarada con `0x0FFF_FFFF`): `0` libre,
`0x0FFF_FFF7` cluster dañado, `>= 0x0FFF_FFF8` fin de cadena, cualquier otro =
siguiente cluster. El tipo FAT12/16/32 **no** se decide por el texto
`"FAT32   "` del BPB sino por la cantidad de clusters (< 4085 FAT12, < 65525
FAT16, si no FAT32), según la especificación de Microsoft.

Una entrada de directorio ocupa 32 bytes:

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 11 | Nombre 8.3, con espacios de relleno (`"KERNEL  ELF"`) |
| 11 | 1 | Atributos: `0x01` RO, `0x02` oculto, `0x04` sistema, `0x08` volumen, `0x10` directorio, `0x20` archivo; `0x0F` = entrada de nombre largo |
| 20 | 2 | Cluster inicial, 16 bits altos |
| 22 | 2 | Hora de modificación |
| 24 | 2 | Fecha de modificación |
| 26 | 2 | Cluster inicial, 16 bits bajos |
| 28 | 4 | Tamaño en bytes |

Byte 0 = `0x00`: no hay más entradas. Byte 0 = `0xE5`: entrada borrada. Los
nombres largos (LFN) se guardan en entradas con atributo `0x0F` *antes* de la
entrada 8.3, en orden inverso, con 13 caracteres UTF-16 cada una y un checksum
del nombre corto. Para empezar podés ignorarlas y leer solo los nombres 8.3.

### 8. ext2

ext2 es el sistema de archivos "Unix de libro": inodos, bitmaps y grupos de
bloques. El superbloque está **siempre en el byte 1024** del volumen, sin
importar el tamaño de bloque.

Superbloque (campos principales):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 4 | `s_inodes_count` |
| 4 | 4 | `s_blocks_count` |
| 20 | 4 | `s_first_data_block` (1 si el bloque es de 1 KiB, 0 si no) |
| 24 | 4 | `s_log_block_size`: tamaño de bloque = `1024 << valor` |
| 32 | 4 | `s_blocks_per_group` |
| 40 | 4 | `s_inodes_per_group` |
| 56 | 2 | `s_magic` = `0xEF53` |
| 76 | 4 | `s_rev_level` (0 = original, 1 = dinámico) |
| 84 | 4 | `s_first_ino` (rev 1; normalmente 11) |
| 88 | 2 | `s_inode_size` (rev 1; 128 o 256) |
| 96 | 4 | `s_feature_incompat` — si hay bits que no soportás, **no montes** |

La tabla de descriptores de grupo empieza en el bloque siguiente al superbloque.
Cada descriptor (32 bytes) da: bloque del bitmap de bloques (offset 0), bloque
del bitmap de inodos (4), primer bloque de la tabla de inodos (8), y contadores
de libres.

Inodo (primeros 128 bytes):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 2 | `i_mode`: tipo (`0x4000` dir, `0x8000` regular, `0xA000` symlink) + permisos |
| 4 | 4 | `i_size` (bytes, 32 bits bajos) |
| 26 | 2 | `i_links_count` |
| 28 | 4 | `i_blocks` (en unidades de **512 bytes**, no de bloques del FS) |
| 40 | 60 | `i_block[15]`: 12 directos, 1 indirecto, 1 doble indirecto, 1 triple |

Localizar un inodo (los números empiezan en **1**; la raíz es el **2**):

```
grupo  = (ino - 1) / s_inodes_per_group
indice = (ino - 1) % s_inodes_per_group
byte   = bg[grupo].inode_table * block_size + indice * s_inode_size
```

Con bloques de 1 KiB, un bloque indirecto guarda 256 punteros de 4 bytes: el
archivo máximo por directos + indirecto simple es `(12 + 256) KiB`, y con el
doble indirecto suma `256² KiB = 64 MiB`. Hacé la cuenta para 4 KiB: es un buen
ejercicio para entender por qué ext4 pasó a *extents*.

Entrada de directorio ext2 (registro de longitud variable):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 4 | `inode` (0 = entrada sin usar) |
| 4 | 2 | `rec_len`: distancia hasta la próxima entrada |
| 6 | 1 | `name_len` |
| 7 | 1 | `file_type` (si la *feature* `filetype` está activa) |
| 8 | n | nombre, sin terminador |

Avanzá siempre con `rec_len`, nunca con `8 + name_len`: al borrar una entrada,
ext2 agranda el `rec_len` de la anterior para "tragársela".

### 9. VFS: el diseño en Rust

El VFS separa *qué* se pide (abrir una ruta, leer bytes) de *cómo* lo resuelve
cada sistema de archivos. Diseño mínimo:

```rust
pub type Ino = u64;

pub enum NodeKind { File, Dir, CharDev, Symlink }

pub struct Stat { pub ino: Ino, pub kind: NodeKind, pub size: u64, pub nlink: u32 }

pub trait Inode: Send + Sync {
    fn stat(&self) -> Stat;
    fn read_at(&self, off: u64, buf: &mut [u8]) -> Result<usize, FsError>;
    fn write_at(&self, off: u64, buf: &[u8]) -> Result<usize, FsError>;
    fn lookup(&self, name: &str) -> Result<Arc<dyn Inode>, FsError>;
    fn readdir(&self, idx: usize) -> Result<Option<DirEntry>, FsError>;
    // create, unlink, mkdir… cuando el FS sea escribible
}

pub trait FileSystem: Send + Sync {
    fn root(&self) -> Arc<dyn Inode>;
    fn sync(&self) -> Result<(), FsError>;
}

pub struct OpenFile {
    inode: Arc<dyn Inode>,
    offset: Mutex<u64>,   // mutex que duerme (lección 08)
    flags: OpenFlags,
}
```

`read_at`/`write_at` con offset explícito (en lugar de un "cursor" dentro del
inodo) hacen que el inodo no tenga estado por apertura, y te dan `pread`/`pwrite`
gratis.

**Resolución de rutas**: partir la ruta por `/`, empezar en la raíz (o en el
directorio actual del proceso si es relativa), y llamar a `lookup` componente por
componente. En cada paso, consultar la tabla de montajes: si el inodo actual es
un punto de montaje, saltar a la raíz del FS montado. `..` en la raíz de un FS
montado sube al directorio padre del punto de montaje. Los symlinks se resuelven
con un límite de profundidad (Linux usa 40) para cortar ciclos.

### 10. Caché de bloques

Leer el disco por cada `read` de 10 bytes es inaceptable. La caché guarda
bloques recientes en RAM:

- Clave: `(dispositivo, número de bloque)`. Valor: buffer + bandera *sucio* +
  contador de referencias.
- Política de reemplazo: LRU es suficiente. Nunca descartar un bloque con
  referencias activas.
- **Escritura diferida** (*write-back*): marcar sucio y escribir más tarde (en
  `sync`, al desalojar, o periódicamente desde una tarea del kernel). Mucho más
  rápido que *write-through*, pero abre la puerta a perder datos y a corromper
  metadatos si se corta la luz.
- Un único buffer por bloque en toda la caché: si dos tareas leen el mismo bloque
  deben ver el mismo buffer (con su lock), o una pisa los cambios de la otra.

### 11. Consistencia ante fallos

Crear un archivo en ext2 toca al menos: bitmap de inodos, el inodo, el bloque
del directorio, y (si escribe datos) bitmap de bloques y bloques de datos. Si se
corta la luz a la mitad, quedan combinaciones inconsistentes:

| Se escribió | No se escribió | Resultado |
|---|---|---|
| Entrada de directorio | Inodo | El directorio apunta a basura |
| Bitmap de bloques | Inodo | Bloque perdido (ocupado y sin dueño) |
| Inodo | Bitmap | Dos archivos pueden terminar compartiendo un bloque |

Soluciones históricas: **`fsck`** (recorrer todo al arrancar y reparar; lento y
proporcional al tamaño del disco), **orden de escritura cuidadoso** (*soft
updates*), y **journaling** (escribir primero la transacción completa en un log,
un *commit* con flush, y recién después en su lugar; ext3/ext4, NTFS). OSTEP lo
explica con mucho detalle en *Crash Consistency*. Para este curso alcanza con
`sync` al apagar y correr `fsck` en el host como verificación.

## Práctica guiada

### Paso 1 — initrd en RAM

Empezá sin hardware. Empaquetá un directorio en un archivo `tar` (formato
*ustar*: cabeceras de 512 bytes, tamaño en octal ASCII en el offset 124, nombre
en el offset 0, contenido rellenado a múltiplo de 512) e incluilo en el kernel:

```rust
static INITRD: &[u8] = include_bytes!("../../initrd.tar");
```

Un `TarFs` de solo lectura parsea las cabeceras una vez al montarse y arma un
árbol de nodos en el heap. Sin driver, sin DMA, sin caché: te deja diseñar y
probar el VFS en aislamiento. ¿Por qué primero? Porque los errores de diseño del
VFS son caros de cambiar después y no tienen nada que ver con el disco.

### Paso 2 — VFS, montajes y la shell

- Implementá los traits de la sección 9 y una tabla de montajes
  (`Vec<(ruta, Arc<dyn FileSystem>)>` alcanza).
- `resolve(path) -> Result<Arc<dyn Inode>, FsError>`.
- Comandos `ls`, `cat`, `stat` en la shell.
- Un `DevFs` con `/dev/null` (lee 0 bytes, descarta escrituras) y
  `/dev/console` (la consola de las lecciones 01/09). La consola pasa a ser un
  inodo más.

### Paso 3 — syscalls de archivos

Conectá con la tabla de descriptores de la lección 11:

```rust
fn sys_open(path: UserPtr<u8>, len: usize, flags: u32) -> SysResult {
    let path = copy_str_from_user(path, len)?;          // validación, lección 11
    let inode = vfs::resolve(&path)?;
    let file = Arc::new(OpenFile::new(inode, OpenFlags::from_bits(flags)?));
    current_process().fds.lock().insert(file)            // menor fd libre
}

fn sys_read(fd: usize, buf: UserPtr<u8>, len: usize) -> SysResult {
    let file = current_process().fds.lock().get(fd)?;   // clonás el Arc y soltás el lock
    let mut kbuf = vec![0u8; len.min(MAX_IO)];
    let mut off = file.offset.lock();
    let n = file.inode.read_at(*off, &mut kbuf)?;
    *off += n as u64;
    copy_to_user(buf, &kbuf[..n])?;
    Ok(n)
}
```

Notá el detalle: se suelta el lock de la tabla de descriptores antes de hacer
E/S, porque `read_at` puede bloquear. `close`, `lseek`, `stat`, `getdents`
siguen el mismo patrón. A partir de acá `exec(path)` carga el ELF desde el VFS
en vez de `include_bytes!`.

### Paso 4 — Infraestructura virtio común

Escribí `src/drivers/virtio/` pensando en reutilizarlo en la lección 14:

- Descubrimiento por PCI (fabricante `0x1AF4`) y lectura de las *capabilities*
  virtio (tipo 1 configuración común, 2 notificación, 3 ISR, 4 configuración
  del dispositivo).
- `VirtQueue::new(size)`: memoria DMA contigua (lección 12) para las tres áreas,
  lista libre de descriptores, `last_used`.
- `push_chain(&[(phys, len, device_writes)]) -> head`, `notify()`,
  `pop_used() -> Option<(head, len)>`.

```rust
pub fn push_chain(&mut self, bufs: &[Buf]) -> Result<u16, QueueFull> {
    let head = self.alloc_descs(bufs.len())?;
    let mut i = head;
    for (k, b) in bufs.iter().enumerate() {
        let d = &mut self.desc[i as usize];
        d.addr = b.phys; d.len = b.len;
        d.flags = if b.device_writes { VIRTQ_DESC_F_WRITE } else { 0 };
        if k + 1 < bufs.len() { d.flags |= VIRTQ_DESC_F_NEXT; i = d.next; }
    }
    let slot = self.avail_idx() as usize % self.size;
    self.avail_ring_write(slot, head);
    fence(Ordering::Release);                  // anillo visible antes que idx
    self.avail_idx_write(self.avail_idx().wrapping_add(1));
    fence(Ordering::SeqCst);                   // idx visible antes de leer used.flags
    Ok(head)
}
```

Accedé a los anillos con `read_volatile`/`write_volatile`: el dispositivo los
modifica "por detrás" del compilador.

### Paso 5 — Driver virtio-blk

1. Inicialización (sección 4). No negocies *features* que no implementes: para
   empezar, ninguna salvo `VIRTIO_F_VERSION_1` (bit 32).
2. Leer `capacity` de la configuración del dispositivo.
3. `read_blocks`: armar la cadena de tres descriptores, encolar, notificar.
4. Esperar el completado. Primera versión: *polling* sobre `used.idx`. Segunda:
   la tarea se bloquea en una `WaitQueue` (lección 08) y el handler de la
   interrupción (MSI-X, lección 12) la despierta.
5. Verificar `status == OK`.

Cuidado con dónde viven la cabecera y el byte de estado: tienen que estar en
memoria con dirección física conocida y que no se mueva hasta el completado.
Una variable local en la pila sirve solo si la pila está mapeada de forma
contigua y la tarea no retorna antes de terminar.

### Paso 6 — Particiones

Leer el LBA 1, verificar la firma `"EFI PART"` y el CRC32, recorrer el arreglo de
entradas y exponer cada partición como un `BlockDevice` que suma un offset:

```rust
struct Partition { dev: Arc<dyn BlockDevice>, first_lba: u64, blocks: u64 }
impl BlockDevice for Partition {
    fn read_blocks(&self, lba: u64, buf: &mut [u8]) -> Result<(), IoError> {
        let n = (buf.len() / self.block_size()) as u64;
        if lba + n > self.blocks { return Err(IoError::OutOfRange); }
        self.dev.read_blocks(self.first_lba + lba, buf)
    }
    // …
}
```

Si la imagen de pruebas no tiene tabla de particiones (como la del
`mkfs.fat` directo de abajo), montá el disco entero.

### Paso 7 — Caché de bloques

Interponela entre el FS y el `BlockDevice`. API sugerida:
`get(blk) -> BlockRef` (lee si no está), `BlockRef::data()`,
`BlockRef::data_mut()` (marca sucio), `sync()`. Una tarea del kernel que haga
`sync` cada pocos segundos acota cuántos datos se pierden ante un corte.

### Paso 8 — Sistema de archivos real

**FAT32 (recomendado primero)**:

1. Parsear el BPB, validar firma y calcular `primer_sector_datos`.
2. `next_cluster(n)` leyendo la FAT (con la caché de bloques).
3. Leer un archivo = seguir la cadena de clusters desde el cluster inicial hasta
   `>= 0x0FFF_FFF8`, cortando en `FileSize`.
4. Directorios = archivos cuyo contenido son entradas de 32 bytes.
5. Escritura: buscar clusters libres, encadenarlos, actualizar **las dos** FAT,
   la entrada de directorio y el tamaño. Escribir primero datos, después FAT,
   después la entrada: un corte deja como mucho clusters perdidos, no un
   archivo que apunta a basura.

**ext2 (si querés el modelo Unix)**: superbloque → descriptores de grupo →
inodo 2 → bloques de directorio → `lookup`. Empezá solo lectura y solo
bloques directos e indirectos simples.

## Configuración de QEMU

```
qemu-img create -f raw disco.img 64M
mkfs.fat -F 32 disco.img
mcopy -i disco.img hola.txt ::/      # paquete mtools: copiar sin montar

-drive file=disco.img,if=none,id=d0,format=raw
-device virtio-blk-pci,drive=d0,disable-legacy=on
```

Para NVMe: `-device nvme,drive=d0,serial=1234`. Para ext2: `mkfs.ext2 disco.img`
y `debugfs disco.img` para inspeccionarlo desde el host (`stat <2>`, `ls -l /`).

## Cómo probarlo

- Crear la imagen en el host con archivos conocidos y leerlos desde el kernel.
  Comparar un hash (CRC32 o FNV) calculado en ambos lados.
- Escribir un archivo desde el kernel, apagar, y verificar el contenido en el
  host (`mtype -i disco.img ::/archivo` o montando la imagen).
- `fsck.fat -n disco.img` (o `e2fsck -fn`) después de escribir: detecta
  estructuras corruptas.
- Test del VFS sobre el initrd: `resolve("/a/b/../c")`, rutas inexistentes,
  archivos de tamaño 0 y de tamaño exacto múltiplo de bloque.
- `hexdump -C -s 1024 -n 128 disco.img` en el host para comparar con lo que
  parsea tu código.

## Errores típicos

- Corromper la imagen de pruebas y seguir depurando sobre una base rota.
  Regenerarla en cada ejecución (un script en las tareas de VS Code).
- Suponer sectores de 512 bytes; o, al revés, olvidar que virtio-blk cuenta en
  512 aunque el bloque sea mayor.
- Dejar datos en la caché sin escribir al apagar.
- Confundir "cluster 2" con "primer cluster de datos en el sector 0 de la región":
  la numeración de clusters empieza en 2.
- Recorrer directorios ext2 con `name_len` en vez de `rec_len`.
- Olvidar que los inodos de ext2 empiezan en 1 (error por uno en todo el FS).
- Mantener el lock de la tabla de descriptores o de la caché mientras se espera
  al disco: deadlock en cuanto haya dos procesos.
- Pasarle al dispositivo la dirección virtual de la cabecera o del buffer.

## Ejercicios

### Básicos

1. Implementá un comando `hexdump <dispositivo> <lba>` que muestre un sector
   crudo. Usalo para encontrar el BPB y la firma `0x55AA`.
2. Escribí un `RamDisk` que implemente `BlockDevice` sobre un `Vec<u8>` y
   montá FAT32 encima (copiá la imagen con `include_bytes!`). Te permite probar
   el FS sin el driver.
3. Agregá `/dev/zero` y `/dev/random` (con un generador simple) al `DevFs`.

### Intermedios

1. Soporte de nombres largos (LFN) en lectura de FAT32, verificando el checksum
   del nombre corto.
2. Medí cuántas lecturas de disco hace `cat` de un archivo de 1 MiB con y sin
   caché, y con *readahead* (pedir los N bloques siguientes de antemano).
3. Completado por interrupción en virtio-blk con varios pedidos en vuelo a la
   vez (hasta `queue_size / 3`).

### Avanzados

1. ext2 con escritura: crear archivos, asignar bloques e inodos con los bitmaps,
   y pasar `e2fsck -fn` sin errores.
2. Un journal mínimo de metadatos (al estilo del log de xv6): todas las
   escrituras de una operación van primero a una zona de log, `commit` con
   flush, y recién después a su lugar. Probalo cortando QEMU a mitad de una
   escritura (`kill -9`) y verificando con `fsck`.
3. Driver NVMe: una cola de administración para `IDENTIFY`, una cola de E/S y
   el *phase bit*.

## Autoevaluación

1. ¿Por qué el offset de lectura vive en `OpenFile` y no en el inodo?
   <details><summary>Respuesta</summary>Porque dos aperturas independientes del
   mismo archivo deben tener posiciones independientes, mientras que un `dup` o
   un `fork` deben compartirla. El inodo es único por archivo; el `OpenFile`
   es uno por `open` y se comparte por referencia.</details>
2. En virtio, ¿qué pasa si escribís `avail.idx` antes que `avail.ring[...]` y
   sin barrera?
   <details><summary>Respuesta</summary>El dispositivo puede ver el índice nuevo,
   leer la entrada del anillo todavía vieja y procesar una cadena equivocada (o
   una ya procesada). El orden y la barrera garantizan que el contenido sea
   visible antes de publicarlo.</details>
3. ¿Cómo distingue el driver los descriptores que el dispositivo puede escribir?
   <details><summary>Respuesta</summary>Con el flag `WRITE` (2) en el descriptor.
   En una lectura de bloque, el buffer de datos y el byte de estado lo llevan; la
   cabecera no.</details>
4. Un disco FAT32 tiene `RsvdSecCnt = 32`, `NumFATs = 2`, `FATSz32 = 1000`,
   `SecPerClus = 8`. ¿En qué sector empieza el cluster 5?
   <details><summary>Respuesta</summary>Primer sector de datos = 32 + 2·1000 =
   2032. Cluster 5 = 2032 + (5 − 2)·8 = 2056.</details>
5. ¿Por qué no alcanza con leer el texto `"FAT32"` del BPB para saber el tipo?
   <details><summary>Respuesta</summary>Porque la especificación define el tipo
   por la cantidad de clusters de datos; ese campo es informativo y algunos
   formateadores lo dejan mal o vacío.</details>
6. En ext2, ¿dónde está el inodo 12 si `s_inodes_per_group = 2048`,
   `s_inode_size = 256` y la tabla del grupo 0 empieza en el bloque 5 (bloques de
   4 KiB)?
   <details><summary>Respuesta</summary>Grupo (12−1)/2048 = 0, índice 11. Byte
   5·4096 + 11·256 = 20480 + 2816 = 23296.</details>
7. ¿Qué inconsistencia puede quedar si escribís el inodo de un archivo nuevo pero
   el corte de luz impide escribir el bitmap de bloques?
   <details><summary>Respuesta</summary>El inodo usa bloques que el bitmap marca
   como libres: una asignación futura puede dárselos a otro archivo y ambos
   terminan compartiéndolos, corrompiendo datos.</details>
8. ¿Por qué conviene un initrd antes que un driver de disco?
   <details><summary>Respuesta</summary>Separa los problemas: permite diseñar y
   probar VFS, rutas, descriptores y `exec` sin DMA ni interrupciones. Cuando
   llega el disco, cualquier error es del driver o del FS concreto.</details>

## Listo cuando

- [ ] Hay un VFS con al menos un sistema de archivos en RAM.
- [ ] Los procesos de usuario abren, leen y escriben archivos por syscalls.
- [ ] Se leen y escriben archivos en un disco virtual.
- [ ] Un programa se carga y ejecuta desde el disco.

## Bibliografía

### Esencial

- **Arpaci-Dusseau & Arpaci-Dusseau, *Operating Systems: Three Easy Pieces*** (gratis
  en línea), capítulos *I/O Devices*, *Hard Disk Drives*, *Files and
  Directories*, *File System Implementation* y *Crash Consistency: FSCK and
  Journaling*. — La teoría completa de esta lección, con el sistema VSFS como
  ejemplo guiado.
- **Cox, Kaashoek & Morris, *xv6: a simple, Unix-like teaching operating
  system*** (MIT), capítulo *File system*. — Implementación pequeña y legible de
  caché de bloques, log, inodos y rutas; la mejor guía de diseño en código.
- **OASIS, *Virtual I/O Device (VIRTIO) Version 1.2***, secciones *Basic
  Facilities of a Virtio Device*, *Virtio Over PCI Bus* y *Block Device*. — La
  referencia exacta para el driver.
- **Microsoft, *FAT32 File System Specification*** (`fatgen103`, 2000). — BPB,
  FAT, directorios, nombres largos y la regla para determinar el tipo de FAT.

### Complementaria

- **Poirier, *The Second Extended File System: Internal Layout*** (nongnu.org).
  — Todos los campos de ext2 con offsets; la tabla para tener abierta.
- **UEFI Forum, *UEFI Specification***, capítulo *GUID Partition Table (GPT)
  Disk Layout*. — Cabecera, entradas, CRC y MBR protector.
- **NVM Express, *NVM Express Base Specification*** (2.x). — Colas, doorbells,
  phase bit y comandos de administración, para el ejercicio avanzado.
- **Giampaolo, *Practical File System Design with the Be File System*** (Morgan
  Kaufmann, 1999; PDF gratuito del autor). — Un libro entero sobre las decisiones
  de diseño de un FS real, incluido el journaling.
- **Love, *Linux Kernel Development*** (3ª ed., 2010), capítulos *The Virtual
  Filesystem* y *The Block I/O Layer*. — Cómo resuelve Linux VFS, dentries y la
  capa de bloques.
- **McKusick, Neville-Neil & Watson, *The Design and Implementation of the
  FreeBSD Operating System*** (2ª ed., 2014), capítulos sobre el VFS y el
  sistema de archivos local. — Otro diseño maduro con el que comparar.

### Papers y artículos

- **Kleiman, "Vnodes: An Architecture for Multiple File System Types in Sun
  UNIX"**, USENIX Summer 1986. — El origen del VFS.
- **McKusick, Joy, Leffler & Fabry, "A Fast File System for UNIX"**, ACM TOCS,
  1984. — Grupos de cilindros, localidad: de ahí salen los grupos de bloques de ext2.
- **Card, Ts'o & Tweedie, "Design and Implementation of the Second Extended
  Filesystem"**, 1994. — Los autores explicando ext2.
- **Rosenblum & Ousterhout, "The Design and Implementation of a Log-Structured
  File System"**, ACM TOCS, 1992. — La alternativa radical: escribir todo como
  log. Útil para entender SSDs y journaling.
- **Ritchie & Thompson, "The UNIX Time-Sharing System"**, CACM, 1974. — La idea
  original de inodos, directorios y "todo es un archivo" en pocas páginas.

### Código para leer

- **xv6-riscv**: `kernel/bio.c` (caché), `kernel/log.c` (journal),
  `kernel/fs.c` (inodos y rutas), `kernel/virtio_disk.c` (driver virtio-blk en
  ~300 líneas: casi exactamente el paso 5).
- **Crate `virtio-drivers`** (rcore-os): drivers virtio `no_std` en Rust, para
  comparar tu manejo de virtqueues.
- **Crate `fatfs`** (rust-fatfs): implementación FAT12/16/32 en Rust, con
  soporte `no_std`; útil para comparar tu lectura de cadenas y nombres largos.
- El VFS de **Redox** o de **Asterinas**, para ver diseños de traits en Rust.
- **Linux**: `fs/ext2/` es un FS completo pero todavía legible.

Bibliografía general del curso: [recursos.md](#recursos). Conceptos de base:
[00-fundamentos.md](#lec-00).


---

<a id="lec-14"></a>

# 14 — Red

> **Prerrequisitos:** lecciones 04 (heap), 06 (reloj), 12 (PCI, MMIO, DMA, MSI-X);
> para la versión completa, 07–08 (scheduler, colas de espera), 11 (syscalls) y
> 13 (VFS y virtio común) · **Archivos que vas a tocar:** `src/drivers/net/`
> (nuevo: `virtio_net.rs`, `e1000.rs`), `src/net/` (nuevo: `ethernet.rs`,
> `arp.rs`, `ipv4.rs`, `icmp.rs`, `udp.rs`, `tcp/`, `socket.rs`), la shell
> ([shell.rs](https://github.com/PTechSoftware/hft_kernel/blob/main/src/shell.rs)) · **Dificultad:** ★★★

## Objetivos de aprendizaje

Al terminar vas a poder:

- Escribir un driver de placa de red sobre anillos de descriptores compartidos
  con el dispositivo, y razonar sobre propiedad de buffers y barreras de memoria.
- Parsear y construir tramas Ethernet, ARP, IPv4, ICMP, UDP y TCP leyendo los
  campos de la RFC, con el orden de bytes correcto.
- Calcular e incrementar el checksum de Internet, incluida la pseudo-cabecera.
- Implementar la máquina de estados de TCP, su retransmisión por tiempo y el
  control de flujo y de congestión básicos.
- Exponer todo a los procesos como sockets que son descriptores de archivo.
- Depurar con capturas de tráfico en Wireshark en lugar de adivinar.

## Lectura previa

1. **Fall & Stevens, *TCP/IP Illustrated, Volume 1*** (2ª ed., 2011): capítulos
   sobre *Link Layer*, *ARP*, *The Internet Protocol*, *ICMP*, *UDP* y la
   introducción a TCP (*TCP Connection Management*). Explica cada campo con
   capturas reales: leelo con Wireshark abierto.
2. **RFC 1071, *Computing the Internet Checksum*** (8 páginas). Lo vas a
   implementar en la primera hora y lo vas a usar en cuatro protocolos.
3. **VIRTIO spec v1.2**, sección *Network Device*, después de haber leído la
   parte de virtqueues en la lección 13.
4. **RFC 9293** (TCP), secciones 3.1 a 3.5 (formato de cabecera, terminología,
   números de secuencia, establecimiento y cierre). Recién cuando llegues a TCP.

## Teoría

### 1. Capas y encapsulado

| Capa | Protocolo | Qué resuelve | Identifica |
|---|---|---|---|
| Enlace | Ethernet | Tramas entre máquinas del mismo segmento | MAC (48 bits) |
| — | ARP | Averiguar la MAC que corresponde a una IP | — |
| Red | IPv4 | Direccionamiento y ruteo entre redes | IP (32 bits) |
| — | ICMP | Diagnóstico (`ping`) y errores | — |
| Transporte | UDP | Datagramas sin conexión ni garantías | Puerto (16 bits) |
| Transporte | TCP | Flujo confiable, ordenado, con control de congestión | Puerto (16 bits) |

Un `ping` viaja así:

```
┌──────────────┬────────────────┬──────────────┬──────────┐
│ Ethernet 14 B│ IPv4 20 B      │ ICMP 8 B     │ datos    │
│ type=0x0800  │ proto=1        │ type=8       │          │
└──────────────┴────────────────┴──────────────┴──────────┘
```

El kernel recibe la trama completa y la "pela" capa por capa: cada capa mira
un campo para decidir a quién le pasa el resto (*demultiplexado*).

### 2. Orden de bytes

Los protocolos de red son *big-endian* (el byte más significativo primero); x86
es *little-endian*. Cada campo de más de un byte se convierte al leer y al
escribir. En Rust no hagas *casts* de punteros a estructuras `#[repr(C)]` con
campos `u16`: además del orden, las tramas no garantizan alineación.

```rust
fn be16(b: &[u8], off: usize) -> u16 { u16::from_be_bytes([b[off], b[off + 1]]) }
fn put_be16(b: &mut [u8], off: usize, v: u16) { b[off..off + 2].copy_from_slice(&v.to_be_bytes()) }
```

Un patrón cómodo es un *view* sobre el slice con *getters* por campo
(`Ipv4Packet::new_checked(&buf)?.src()`), que es lo que hace `smoltcp`.

### 3. Formatos de cabecera

**Ethernet II** (sin el FCS, que agrega y verifica la placa):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 6 | MAC destino (`ff:ff:ff:ff:ff:ff` = broadcast) |
| 6 | 6 | MAC origen |
| 12 | 2 | EtherType: `0x0800` IPv4, `0x0806` ARP, `0x86DD` IPv6, `0x8100` VLAN |

Una trama mide como mínimo 64 bytes con FCS, es decir **60 sin él**: hay que
rellenar con ceros las más cortas. MTU típica: 1500 bytes de carga.

**ARP** sobre Ethernet/IPv4 (28 bytes):

| Offset | Tamaño | Campo | Valor |
|---|---|---|---|
| 0 | 2 | Tipo de hardware | 1 (Ethernet) |
| 2 | 2 | Tipo de protocolo | `0x0800` |
| 4 | 1 | Longitud de hardware | 6 |
| 5 | 1 | Longitud de protocolo | 4 |
| 6 | 2 | Operación | 1 pedido, 2 respuesta |
| 8 | 6 | MAC del emisor | |
| 14 | 4 | IP del emisor | |
| 18 | 6 | MAC del destinatario | ceros en un pedido |
| 24 | 4 | IP del destinatario | |

**IPv4** (20 bytes sin opciones):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 1 | Versión (4 bits altos, = 4) e IHL (4 bits bajos, en palabras de 32 bits; 5 = 20 bytes) |
| 1 | 1 | DSCP / ECN |
| 2 | 2 | Longitud total (cabecera + datos) |
| 4 | 2 | Identificación |
| 6 | 2 | Flags (bit `0x4000` DF, `0x2000` MF) y offset de fragmento (13 bits, en unidades de 8 bytes) |
| 8 | 1 | TTL |
| 9 | 1 | Protocolo: 1 ICMP, 6 TCP, 17 UDP |
| 10 | 2 | Checksum de la cabecera |
| 12 | 4 | IP origen |
| 16 | 4 | IP destino |

Un paquete es fragmento si `MF` está activo **o** el offset es distinto de 0.

**ICMP echo** (`ping`):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 1 | Tipo: 8 *echo request*, 0 *echo reply* |
| 1 | 1 | Código: 0 |
| 2 | 2 | Checksum (sobre todo el mensaje ICMP) |
| 4 | 2 | Identificador |
| 6 | 2 | Número de secuencia |
| 8 | … | Datos: la respuesta los devuelve idénticos |

**UDP** (8 bytes):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 2 | Puerto origen |
| 2 | 2 | Puerto destino |
| 4 | 2 | Longitud (cabecera + datos) |
| 6 | 2 | Checksum (en IPv4, 0 = "no calculado"; si el cálculo da 0 se envía `0xFFFF`) |

**TCP** (20 bytes sin opciones):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 2 | Puerto origen |
| 2 | 2 | Puerto destino |
| 4 | 4 | Número de secuencia |
| 8 | 4 | Número de confirmación (*ack*) |
| 12 | 1 | *Data offset* (4 bits altos, en palabras de 32 bits) |
| 13 | 1 | Flags: `CWR 0x80`, `ECE 0x40`, `URG 0x20`, `ACK 0x10`, `PSH 0x08`, `RST 0x04`, `SYN 0x02`, `FIN 0x01` |
| 14 | 2 | Ventana |
| 16 | 2 | Checksum |
| 18 | 2 | Puntero urgente |
| 20 | … | Opciones: MSS (tipo 2), escala de ventana (3), SACK permitido (4), timestamps (8) |

### 4. El checksum de Internet

Suma en complemento a uno de palabras de 16 bits, complementada al final
(RFC 1071). Propiedades útiles: no depende del orden de bytes de la máquina si
sumás y guardás de forma consistente, y verificar un paquete correcto (sumando
también el campo de checksum) da `0xFFFF` antes de complementar.

```rust
pub fn sum16(data: &[u8], mut acc: u32) -> u32 {
    let mut chunks = data.chunks_exact(2);
    for c in &mut chunks { acc += u16::from_be_bytes([c[0], c[1]]) as u32; }
    if let [last] = chunks.remainder() { acc += (*last as u32) << 8; } // byte impar: relleno a la derecha
    acc
}

pub fn finish(mut acc: u32) -> u16 {
    while acc >> 16 != 0 { acc = (acc & 0xFFFF) + (acc >> 16); }   // "end-around carry"
    !(acc as u16)
}
```

UDP y TCP suman además una **pseudo-cabecera** que no viaja: IP origen, IP
destino, un byte cero, el número de protocolo y la longitud del segmento
UDP/TCP. Así el checksum protege contra entregas a la IP equivocada.

```rust
fn pseudo(src: [u8; 4], dst: [u8; 4], proto: u8, len: u16) -> u32 {
    let mut acc = sum16(&src, 0);
    acc = sum16(&dst, acc);
    acc + proto as u32 + len as u32
}
// checksum_udp = finish(sum16(&segmento_con_checksum_en_cero, pseudo(...)))
```

Para modificar un campo de un paquete ya armado (por ejemplo bajar el TTL) no
hace falta recalcular todo: RFC 1624 da la fórmula incremental.

### 5. La placa de red: anillos de descriptores

Toda placa moderna (virtio-net, e1000, ixgbe) trabaja igual: el driver y la
placa comparten en RAM un anillo por dirección. Cada descriptor contiene la
**dirección física** de un buffer y su largo. La propiedad de cada descriptor
pasa de uno a otro:

```
   RX: el driver entrega buffers vacíos → la placa los llena por DMA → el driver los recoge
   TX: el driver entrega buffers llenos → la placa los envía → el driver los recupera

        driver escribe "tail"                 placa avanza "head"
               │                                      │
   ┌───┬───┬───▼───┬───┬───┬───┬───┬───┬───┬───┬──────▼┬───┐
   │ D │ D │ L │ L │ L │ L │ P │ P │ P │ D │ D │ D │ … │
   └───┴───┴───────┴───┴───┴───┴───┴───┴───┴───┴───────┴───┘
     D = del driver   L = libre para la placa   P = procesado, pendiente de recoger
```

**virtio-net** usa las virtqueues de la lección 13: cola 0 recepción, cola 1
transmisión (con una sola pareja). Particularidades:

- Cada paquete, en ambos sentidos, va precedido por una `virtio_net_hdr`:
  `flags: u8`, `gso_type: u8`, `hdr_len: u16`, `gso_size: u16`,
  `csum_start: u16`, `csum_offset: u16` y, en virtio 1.x (o con
  `VIRTIO_NET_F_MRG_RXBUF`), `num_buffers: u16`. Son **12 bytes** con
  `VIRTIO_F_VERSION_1`, 10 en legacy sin `MRG_RXBUF`. Para transmitir sin
  *offloads* basta con ponerla en cero.
- La MAC está en el espacio de configuración del dispositivo si se negocia
  `VIRTIO_NET_F_MAC` (bit 5).
- Los buffers de recepción deben poder contener cabecera + 1514 bytes (o más si
  negociás *offloads* grandes; no lo hagas al principio).

**Intel e1000** (8254x) emula hardware real; sus anillos son registros MMIO:

| Registro | Offset | Uso |
|---|---|---|
| `CTRL` | `0x0000` | Reset del dispositivo, *link up* |
| `STATUS` | `0x0008` | Estado del enlace |
| `ICR` / `IMS` | `0x00C0` / `0x00D0` | Causa y máscara de interrupciones |
| `RCTL` / `TCTL` | `0x0100` / `0x0400` | Habilitar recepción / transmisión |
| `RDBAL`, `RDBAH`, `RDLEN`, `RDH`, `RDT` | `0x2800`, `0x2804`, `0x2808`, `0x2810`, `0x2818` | Anillo de recepción |
| `TDBAL`, `TDBAH`, `TDLEN`, `TDH`, `TDT` | `0x3800`, `0x3804`, `0x3808`, `0x3810`, `0x3818` | Anillo de transmisión |
| `RAL0` / `RAH0` | `0x5400` / `0x5404` | Dirección MAC |

Descriptores *legacy* de 16 bytes: dirección del buffer (8), longitud (2), y
campos de estado; el bit `DD` (*descriptor done*, bit 0 del estado) indica que
la placa terminó. Antes de programar nada, verificá cada offset contra el
manual de Intel citado en la bibliografía.

**Barreras**: el driver debe escribir el contenido del descriptor, luego una
barrera de escritura, luego el índice (`avail.idx` o `TDT`). En x86 las
escrituras a memoria normal no se reordenan entre sí, pero **el compilador sí**
puede hacerlo: `fence(Release)` o `compiler_fence` más accesos volátiles. Para
leer un descriptor completado, leé primero el indicador (`used.idx` o `DD`), y
después, con barrera de lectura, el contenido.

### 6. Interrupciones, polling y *receive livelock*

Con interrupciones, cada paquete cuesta una entrada al kernel. A tasas altas el
sistema pasa todo el tiempo atendiendo interrupciones y nunca llega a procesar
los paquetes ya recibidos: **receive livelock** (Mogul y Ramakrishnan, 1997).
La solución general, que Linux llama NAPI:

1. Llega la interrupción: el handler la **deshabilita** en la placa y despierta
   a una tarea del kernel. Nada más.
2. La tarea procesa hasta un *presupuesto* de paquetes (por ejemplo 64)
   sondeando el anillo.
3. Si vació el anillo, rehabilita la interrupción y duerme. Si no, cede el CPU
   y vuelve a sondear.

Así, con poco tráfico hay baja latencia por interrupción; con mucho tráfico, el
costo por paquete baja porque se procesan en lotes. Detalle sutil: después de
rehabilitar la interrupción hay que volver a mirar el anillo una vez, porque
pudo llegar un paquete entre la última revisión y la rehabilitación.

### 7. ARP, ruteo y la decisión de envío

Para enviar un paquete IP:

```
si (dst & máscara) == (mi_ip & máscara) → siguiente salto = dst
si no                                   → siguiente salto = gateway
mac = cache_arp[siguiente salto]
  si existe → enviar
  si no     → encolar el paquete, enviar pedido ARP (broadcast), reintentar con timeout
```

La caché ARP tiene entradas con vencimiento (unos minutos). Al recibir un pedido
dirigido a tu IP, además de responder conviene aprender la MAC del emisor: casi
seguro vas a contestarle.

### 8. UDP y la tabla de sockets

UDP es casi solo demultiplexado: buscás el socket por `(ip_local, puerto_local)`
y encolás el datagrama con la dirección de origen. Si no existe, respondés ICMP
*port unreachable* (tipo 3, código 3), que es lo que hace que `nc -u` del otro
lado se entere.

### 9. TCP

TCP convierte un servicio de datagramas que pierde, duplica y desordena en un
flujo de bytes confiable. Tres mecanismos:

**Números de secuencia**: cada byte tiene un número de 32 bits; `SYN` y `FIN`
consumen uno cada uno. El *ack* indica el próximo byte que se espera. Las
comparaciones se hacen con aritmética modular:

```rust
fn seq_lt(a: u32, b: u32) -> bool { (a.wrapping_sub(b) as i32) < 0 }
```

El número inicial (ISN) debe ser impredecible (RFC 6528); un contador fijo es un
problema de seguridad conocido.

**Máquina de estados** (simplificada de RFC 9293):

```
                              ┌────────┐
               ┌──────────────│ CLOSED │──────────────┐
     listen()  │              └────────┘              │ connect() / enviar SYN
               ▼                                      ▼
          ┌────────┐  recibir SYN /           ┌──────────┐
          │ LISTEN │  enviar SYN+ACK          │ SYN-SENT │
          └────────┘ ──────────┐              └──────────┘
                               ▼                    │ recibir SYN+ACK / enviar ACK
                        ┌──────────┐                │
                        │ SYN-RCVD │ recibir ACK    │
                        └──────────┘ ─────┐         │
                                          ▼         ▼
                                      ┌─────────────────┐
                                      │   ESTABLISHED   │
                                      └─────────────────┘
                 close() / enviar FIN  │              │  recibir FIN / enviar ACK
                                       ▼              ▼
                               ┌────────────┐   ┌────────────┐
                               │ FIN-WAIT-1 │   │ CLOSE-WAIT │
                               └────────────┘   └────────────┘
                     recibir ACK │       │ recibir FIN    │ close() / enviar FIN
                                 ▼       ▼ / enviar ACK   ▼
                       ┌────────────┐ ┌─────────┐   ┌──────────┐
                       │ FIN-WAIT-2 │ │ CLOSING │   │ LAST-ACK │
                       └────────────┘ └─────────┘   └──────────┘
                  recibir FIN │            │ recibir ACK  │ recibir ACK
                  / enviar ACK▼            ▼              ▼
                           ┌───────────────────┐      ┌────────┐
                           │ TIME-WAIT (2·MSL) │ ───► │ CLOSED │
                           └───────────────────┘      └────────┘
```

Un `RST` válido lleva cualquier estado sincronizado a `CLOSED`. *Válido* quiere
decir con número de secuencia dentro de la ventana: aceptar cualquier `RST`
permite cortar conexiones ajenas.

**Ventanas, retransmisión y congestión**:

- **Ventana del receptor** (*flow control*): cuántos bytes puede aceptar el
  otro lado; con la opción de escala de ventana (RFC 7323) supera los 64 KiB.
- **Retransmisión por tiempo** (RFC 6298): se mantiene un RTT suavizado y su
  variación.

  ```
  primera medición R:  SRTT = R;  RTTVAR = R/2
  siguientes:          RTTVAR = 3/4·RTTVAR + 1/4·|SRTT − R|
                       SRTT   = 7/8·SRTT   + 1/8·R
  RTO = SRTT + max(G, 4·RTTVAR)     (mínimo recomendado 1 s; inicial 1 s)
  ```

  Al vencer el RTO se retransmite y se duplica el RTO (*backoff*). **Algoritmo
  de Karn**: no medir RTT sobre segmentos retransmitidos (no sabés a cuál
  transmisión corresponde el ack).
- **Control de congestión** (RFC 5681): una ventana de congestión `cwnd` limita
  lo enviado sin confirmar a `min(cwnd, ventana_receptor)`. *Slow start*: `cwnd`
  crece un MSS por ack (se duplica por RTT) hasta `ssthresh`; después
  *congestion avoidance*: crece un MSS por RTT. Tres acks duplicados →
  *fast retransmit* y `ssthresh = cwnd/2`. Vencimiento del RTO → `cwnd = 1 MSS`.
- **Detalles que muerden**: Nagle (agrupar segmentos chicos), *delayed ACK* y
  su interacción, *zero window probes* cuando el receptor anuncia ventana 0, y
  *TIME-WAIT* para no confundir segmentos viejos con una conexión nueva.

Por todo esto, la recomendación es escribir el stack propio hasta UDP y usar
`smoltcp` para TCP, o escribir un TCP propio como proyecto aparte con tests
exhaustivos en el host.

### 10. Sockets como archivos

Si el socket implementa el mismo trait que un archivo del VFS (lección 13),
`read`, `write`, `close` y `dup` funcionan sin código extra. Lo nuevo es que
`read` puede **bloquear** hasta que lleguen datos: el socket tiene una cola de
recepción y una `WaitQueue` (lección 08); la tarea de red encola y despierta.
Para atender muchas conexiones con una tarea, hace falta `poll`: cada objeto
expone "¿estás listo para leer/escribir?" y permite registrarse en su cola de espera.

## Práctica guiada

### Parte A — Driver

**Paso 1 — Elegir la primera placa: virtio-net.** Dispositivo paravirtualizado
con especificación pública y clara, el más simple de implementar y el más rápido
en máquinas virtuales. Reutiliza la infraestructura virtio de la lección 13. La
alternativa es el Intel e1000, que emula hardware real y está muy documentado.
Hacer uno bien y el otro después enseña qué partes del diseño eran generales.

**Paso 2 — Inicialización.** Reset, `ACKNOWLEDGE`, `DRIVER`, negociar
características (`VERSION_1` y `MAC`, nada más), `FEATURES_OK`, crear las colas 0
y 1, leer la MAC, `DRIVER_OK`. `disable-legacy=on` en QEMU fuerza la interfaz
moderna.

**Paso 3 — Recepción.** Preasigná N buffers (por ejemplo 256 de 2 KiB) de
memoria DMA y entregalos todos a la cola 0 como descriptores `WRITE`.

```rust
pub fn poll_rx(&mut self, mut deliver: impl FnMut(&[u8])) -> usize {
    let mut n = 0;
    while let Some((head, len)) = self.rxq.pop_used() {
        let buf = &self.rx_bufs[head as usize];
        let frame = &buf.as_slice()[NET_HDR_LEN..len as usize];   // saltear virtio_net_hdr
        deliver(frame);
        self.rxq.push_chain(&[buf.as_device_writable()]).unwrap(); // reponer el MISMO buffer
        n += 1;
    }
    if n > 0 { self.rxq.notify(); }
    n
}
```

Reponer el buffer en el mismo ciclo es lo que evita que la placa "se quede sin
lugar" después de unas pocas tramas.

**Paso 4 — Transmisión.** `send(frame)`: tomar un buffer libre del pool de TX,
copiar cabecera virtio en cero + trama (rellenada a 60 bytes), encolar,
notificar. Antes de cada envío, recuperar los buffers que el dispositivo ya
devolvió por el anillo *used*.

**Paso 5 — Trait `NetDevice`**, del que depende todo el stack:

```rust
pub trait NetDevice: Send {
    fn mac(&self) -> [u8; 6];
    fn mtu(&self) -> usize { 1500 }
    fn send(&mut self, frame: &[u8]) -> Result<(), NetError>;
    fn poll_rx(&mut self, deliver: &mut dyn FnMut(&[u8])) -> usize;
    fn link_up(&self) -> bool;
}
```

Un `LoopbackDevice` que implemente el mismo trait te permite probar el stack sin
placa.

**Paso 6 — Verificación mínima.** Imprimir en hexadecimal cada trama recibida.
Con la red de usuario de QEMU, lo primero que se ve es tráfico ARP y DHCP. Abrí
la captura en Wireshark en paralelo.

### Parte B — Protocolos

Dos caminos, combinables:

- **Usar `smoltcp`**: stack TCP/IP `no_std`. Se le implementa su trait de
  dispositivo (`phy::Device`) sobre tu `NetDevice` y funciona en poco tiempo.
  Sirve para validar el driver y para tener TCP sin escribirlo.
- **Escribirlo**: recomendado hasta UDP inclusive, porque es accesible y es donde
  más se aprende. TCP es un orden de magnitud más complejo.

Organizá el código de protocolos para que **no dependa del kernel**: funciones
que reciben `&[u8]` y devuelven resultados. Así corren como tests unitarios en
el host con `cargo test` normal.

**Paso 7 — Ethernet.** Parsear y construir la cabecera; despachar por
EtherType. Descartar tramas cuyo destino no sea tu MAC ni broadcast.

**Paso 8 — ARP.** Responder pedidos por tu IP; caché IP → MAC con vencimiento;
emitir pedidos y encolar el paquete que espera la respuesta (cola pequeña por
destino; si se llena, descartar).

**Paso 9 — IPv4.** Validar versión 4, `IHL >= 5`, longitud total ≤ largo
recibido, checksum; filtrar por destino; despachar por protocolo. Para enviar,
la decisión de ruteo de la sección 7. Rechazar fragmentos al principio.

**Paso 10 — ICMP.** Responder *echo request* copiando identificador, secuencia
y datos, con tipo 0 y checksum recalculado. En ese momento el kernel contesta
`ping`: primer hito visible. Agregá el comando `ping` a la shell, midiendo el
RTT con el reloj de la lección 06.

**Paso 11 — UDP.** Tabla de puertos abiertos, entrega a una cola por socket,
envío con checksum y pseudo-cabecera. Servidor de eco como prueba.

**Paso 12 — Configuración.** IP estática primero (`10.0.2.15/24`, gateway
`10.0.2.2` en la red de usuario de QEMU). Después un cliente DHCP (RFC 2131:
`DISCOVER` → `OFFER` → `REQUEST` → `ACK`, puertos 68 cliente y 67 servidor,
*magic cookie* `0x63825363` al inicio de las opciones) y un resolvedor DNS
básico (RFC 1035, consultas tipo A sobre UDP 53).

**Paso 13 — TCP**, por partes, con tests en el host en cada una:

1. Parseo y construcción de segmentos, checksum.
2. Máquina de estados: apertura en tres pasos, cierre, `RST`.
3. Números de secuencia y confirmaciones; ventana deslizante de envío y de recepción.
4. Retransmisión por tiempo con RFC 6298 y Karn.
5. Reordenamiento de segmentos fuera de orden (guardarlos hasta que llene el hueco).
6. Control de flujo (ventana del receptor) y de congestión (slow start, Reno).
7. Opciones: MSS primero; después escala de ventana, timestamps, SACK (RFC 2018).

Estructura sugerida del bloque de control de una conexión (TCB):

```rust
struct Tcb {
    state: State,
    local: SocketAddr, remote: SocketAddr,
    snd_una: u32, snd_nxt: u32, snd_wnd: u32, iss: u32,   // emisor
    rcv_nxt: u32, rcv_wnd: u32, irs: u32,                 // receptor
    cwnd: u32, ssthresh: u32,
    srtt: Option<Duration>, rttvar: Duration, rto: Duration,
    tx_buf: RingBuffer, rx_buf: RingBuffer,
    ooo: BTreeMap<u32, Vec<u8>>,                          // fuera de orden
    rx_wait: WaitQueue, tx_wait: WaitQueue,
}
```

**Paso 14 — API de sockets.** Syscalls `socket`, `bind`, `connect`, `listen`,
`accept`, `send`, `recv`, `close` (los mismos nombres que POSIX te dejan
portar programas). Un socket es un descriptor de archivo más. Las operaciones se
bloquean con las colas de espera de la lección 08.

**Paso 15 — Recepción por interrupciones al estilo NAPI.** El handler MSI-X de
la placa enmascara su interrupción y despierta a la tarea de red; la tarea hace
`poll_rx` con presupuesto, entrega a los protocolos, despierta a los procesos, y
rehabilita la interrupción cuando vacía el anillo (sección 6).

**Paso 16 — Esperar sobre varios descriptores.** `poll` (o `select`), necesario
para cualquier servidor que atienda más de una conexión.

## Configuración de QEMU

Red de usuario, sin privilegios. El invitado es `10.0.2.15`, el gateway
`10.0.2.2` y el DNS `10.0.2.3`:

```
-netdev user,id=n0,hostfwd=udp::5555-:5555,hostfwd=tcp::8080-:80
-device virtio-net-pci,netdev=n0,disable-legacy=on
-object filter-dump,id=d0,netdev=n0,file=red.pcap
```

- `hostfwd` redirige un puerto del host hacia el invitado. Es la única forma de
  iniciar conexiones desde afuera en este modo.
- `filter-dump` guarda todo el tráfico en un archivo que se abre con Wireshark.
  **Es la herramienta de depuración más importante de esta lección**: muestra
  exactamente qué bytes salieron y marca los checksums incorrectos (activá la
  validación de checksums en las preferencias de cada protocolo).
- En la red de usuario, el `ping` del invitado al gateway funciona; hacia
  Internet puede no funcionar, según la configuración del host.

Para pruebas realistas y mediciones, usar un dispositivo TAP con un puente
(`-netdev tap,...`): el invitado queda en la red del host como una máquina más y
se le puede hacer `ping` desde afuera.

## Cómo probarlo

- La captura muestra respuestas ARP bien formadas.
- `ping` desde el host (con TAP) o hacia `10.0.2.2` desde el kernel.
- Eco UDP: `nc -u localhost 5555` desde el host.
- Servidor TCP mínimo que responde un texto fijo: `curl localhost:8080`.
- Transferir varios megabytes por TCP y comparar un hash en ambos extremos.
- Tests unitarios de parseo y de checksum con paquetes capturados (exportá bytes
  desde Wireshark): corren en el host, sin QEMU.
- Pérdida simulada: un `NetDevice` envoltorio que descarta o reordena un
  porcentaje de tramas. TCP debe seguir entregando los datos íntegros.

## Errores típicos

- Orden de bytes: puertos, longitudes y direcciones invertidos.
- Checksum de UDP o TCP sin la pseudo-cabecera, o calculado con el campo de
  checksum sin poner en cero.
- Tramas de menos de 60 bytes sin relleno.
- virtio-net antepone una cabecera propia a cada paquete, en ambos sentidos;
  olvidarla, o usar 10 bytes en lugar de 12 con `VERSION_1`, desplaza todo.
- No reponer los buffers de recepción: la placa recibe unas cuantas tramas y se
  detiene.
- Barreras de memoria faltantes al publicar índices en los anillos compartidos.
- No responder ARP: desde afuera parece que "la red no anda", aunque IP esté bien.
- Comparar números de secuencia TCP con `<` en vez de aritmética modular: todo
  funciona hasta que la secuencia da la vuelta.
- Procesar protocolos dentro del handler de interrupción: latencias enormes y
  deadlocks con los locks de los sockets.
- Medir RTT sobre retransmisiones (sin Karn): el RTO se dispara o colapsa.

## Ejercicios

### Básicos

1. Comando `arp` en la shell que liste la caché con edad de cada entrada.
2. Contadores por capa (`rx_frames`, `rx_bad_checksum`, `rx_unknown_proto`,
   `tx_frames`) y un comando `netstat` que los muestre.
3. Respondé ICMP *port unreachable* a datagramas UDP sin socket, y verificalo
   con `nc -u` desde el host.

### Intermedios

1. Driver e1000 detrás del mismo trait `NetDevice`; el stack no debe cambiar.
2. Cliente DHCP completo, con renovación del *lease* usando los timers de la
   lección 06.
3. Reensamblado de fragmentos IPv4 con timeout y límite de memoria.
4. Medí el costo de recibir un paquete con interrupción vs. con polling usando
   el TSC, y graficá la latencia del eco UDP en ambos modos.

### Avanzados

1. TCP propio que pase una transferencia de 100 MiB con 1 % de pérdida simulada
   y compare el hash.
2. Implementá *fast retransmit* y *fast recovery* (Reno) y compará el tiempo de
   transferencia contra solo RTO bajo pérdida.
3. `poll` sobre sockets y un servidor HTTP mínimo que atienda varias conexiones
   desde un único proceso de usuario.

## Autoevaluación

1. ¿Por qué una trama Ethernet de 42 bytes (un pedido ARP) se envía como 60?
   <details><summary>Respuesta</summary>El mínimo de Ethernet es 64 bytes con
   FCS (60 sin él). Las más cortas se rellenan con ceros; algunas placas lo hacen
   solas, virtio no garantiza que el otro extremo lo haga.</details>
2. Recibís un paquete IPv4 cuyo primer byte es `0x46`. ¿Dónde empieza la carga?
   <details><summary>Respuesta</summary>IHL = 6 palabras de 32 bits = 24 bytes:
   hay 4 bytes de opciones. La carga empieza en el byte 24 de la cabecera
   IP.</details>
3. ¿Qué protege la pseudo-cabecera del checksum UDP/TCP?
   <details><summary>Respuesta</summary>Que un segmento correcto se entregue a la
   dirección o protocolo equivocados (por ejemplo, por una cabecera IP corrupta
   que pasó su propio checksum). Liga el segmento a sus IPs, protocolo y
   largo.</details>
4. ¿Qué es *receive livelock* y cómo lo evita NAPI?
   <details><summary>Respuesta</summary>A alta tasa, el CPU dedica todo el tiempo
   a entrar y salir de interrupciones de recepción y nunca procesa los paquetes,
   así que el rendimiento útil cae a cero. NAPI deshabilita la interrupción al
   primer aviso y procesa por sondeo con presupuesto hasta vaciar el
   anillo.</details>
5. `snd_una = 0xFFFF_FF00` y llega un ack `0x0000_0010`. ¿Es nuevo?
   <details><summary>Respuesta</summary>Sí: `0x10.wrapping_sub(0xFFFFFF00) =
   0x110`, positivo como `i32`, así que el ack está 272 bytes por delante. Con
   `<` sin módulo lo descartarías.</details>
6. ¿Por qué no se mide RTT sobre un segmento retransmitido?
   <details><summary>Respuesta</summary>El ack no dice a cuál de las
   transmisiones responde; tomar la medición puede subestimar o sobreestimar
   el RTT (ambigüedad de retransmisión, resuelta por el algoritmo de
   Karn).</details>
7. ¿Para qué sirve el estado TIME-WAIT?
   <details><summary>Respuesta</summary>Para poder retransmitir el último ACK si
   se perdió, y para que segmentos retrasados de la conexión vieja no se
   confundan con una nueva con los mismos puertos: se espera 2·MSL.</details>
8. En el driver, ¿por qué el buffer recibido se repone en la cola en el mismo
   ciclo de `poll_rx`?
   <details><summary>Respuesta</summary>Porque la placa solo puede escribir en
   buffers que le entregaste; si no se reponen, el anillo se vacía y la placa
   descarta todo lo que llega después.</details>

## Listo cuando

- [ ] El kernel responde `ping`.
- [ ] Hay un eco UDP funcionando.
- [ ] Hay TCP (propio o con `smoltcp`) capaz de transferir datos sin errores.
- [ ] Un programa de usuario abre un socket y atiende conexiones.

## Bibliografía

### Esencial

- **Fall & Stevens, *TCP/IP Illustrated, Volume 1: The Protocols*** (2ª ed.,
  Addison-Wesley, 2011), capítulos de enlace, ARP, IP, ICMP, UDP y los de TCP. —
  La explicación de referencia de cada protocolo, con trazas reales.
- **RFCs del camino mínimo**: 826 (ARP), 791 (IPv4), 792 (ICMP), 768 (UDP),
  1071 (checksum), 9293 (TCP; reemplaza a 793). — La fuente normativa; cortas y
  legibles salvo TCP.
- **OASIS, *Virtual I/O Device (VIRTIO) Version 1.2***, sección *Network Device*.
  — Cabecera, colas y *features* de virtio-net.
- **RFC 1122, *Requirements for Internet Hosts — Communication Layers***. — Qué
  *debe* hacer un host (ARP, IP, ICMP, TCP) más allá de los formatos; una lista
  de control para tu stack.

### Complementaria

- **Wright & Stevens, *TCP/IP Illustrated, Volume 2: The Implementation***
  (Addison-Wesley, 1995). — El stack de BSD comentado línea por línea: la mejor
  guía para escribir el tuyo, sobre todo TCP.
- **Stevens, Fenner & Rudoff, *UNIX Network Programming, Volume 1: The Sockets
  Networking API*** (3ª ed., 2003). — La API de sockets desde el lado del
  usuario: qué semántica tiene que ofrecer tu kernel.
- **RFCs de TCP avanzado**: 6298 (RTO), 5681 (congestión), 7323 (escala de
  ventana y timestamps), 2018 (SACK), 6528 (ISN), 1624 (checksum incremental);
  y de configuración: 2131 (DHCP), 1035 (DNS).
- **Intel, *PCI/PCI-X Family of Gigabit Ethernet Controllers Software
  Developer's Manual*** (8254x). — Registros y descriptores del e1000.
- **Corbet, Rubini & Kroah-Hartman, *Linux Device Drivers*** (3ª ed., 2005,
  gratis), capítulo *Network Drivers*. — Cómo se estructura un driver de red
  en Linux (algo desactualizado en NAPI, pero claro).

### Papers y artículos

- **Jacobson, "Congestion Avoidance and Control"**, SIGCOMM 1988. — De dónde
  salen slow start, la estimación de RTO y el control de congestión.
- **Mogul & Ramakrishnan, "Eliminating Receive Livelock in an Interrupt-Driven
  Kernel"**, ACM TOCS, 1997. — El problema y la solución que inspiran NAPI.
- **Emmerich et al., "The Case for Writing Network Drivers in High-Level
  Programming Languages"**, ANCS 2019. — El proyecto ixy: drivers de red en
  varios lenguajes, incluido Rust, escritos para ser leídos.
- **Rizzo, "netmap: A Novel Framework for Fast Packet I/O"**, USENIX ATC 2012. —
  Anillos compartidos con el usuario y procesamiento por lotes; anticipa la
  lección 15.

### Código para leer

- **smoltcp** (Rust, `no_std`): stack completo, muy legible; mirá `wire/` para
  parseo de cabeceras y `socket/tcp.rs` para la máquina de estados.
- **ixy.rs** y **ixy** (C): drivers ixgbe y virtio en modo polling, en pocos
  cientos de líneas.
- **Crate `virtio-drivers`**: implementación de virtio-net `no_std`.
- **lwIP** (C): stack TCP/IP para sistemas embebidos, alternativa a smoltcp para
  comparar.
- **Labs de MIT 6.1810 (xv6)**: el lab *networking* pide completar un driver
  e1000 para xv6; su enunciado es una buena guía paso a paso.

Bibliografía general del curso: [recursos.md](#recursos). Conceptos de base:
[00-fundamentos.md](#lec-00).


---

<a id="lec-15"></a>

# 15 — Rendimiento y baja latencia (opcional)

> **Prerrequisitos:** lecciones 03 (paginación), 05–06 (APIC, TSC), 07–08
> (scheduler, colas SPSC), 10 (SMP, datos por CPU), 12 y 14 (drivers y red) ·
> **Archivos que vas a tocar:** `src/perf/` (nuevo: `hist.rs`, `tsc_gap.rs`,
> `pmu.rs`), el scheduler, el driver de red y el mapa de memoria virtual ·
> **Dificultad:** ★★★

Esta lección **no forma parte del camino hacia un sistema de uso general**: las
lecciones 01 a 14 lo completan. Es una referencia para cuando quieras dedicar
algunos núcleos a cargas sensibles a la latencia (red de alto rendimiento,
tiempo real, trading), que es lo que en Linux se logra con `isolcpus` y
`nohz_full`. Varias técnicas van en contra de lo que conviene en uso general
(sondear en lugar de dormir gasta un núcleo entero), así que se aplican de forma
selectiva y nunca como comportamiento por defecto. Lo que sí vale siempre es la
primera parte: **medir antes de optimizar**.

## Objetivos de aprendizaje

Al terminar vas a poder:

- Medir latencias con el TSC de forma correcta (serialización, costo propio de
  la medición) y resumirlas en histogramas con percentiles, sin asignar memoria.
- Distinguir latencia de *jitter*, y explicar por qué en este dominio importan
  el p99,9 y el máximo más que el promedio.
- Encontrar fuentes de variabilidad (interrupciones, SMI, hipervisor, estados
  de energía, fallos de TLB y de caché) con instrumentos propios.
- Diseñar núcleos aislados con un bucle de sondeo, sin tick, sin interrupciones
  y sin IPI.
- Aplicar técnicas de memoria (páginas grandes, alineación, separación de datos
  calientes y fríos, NUMA) y verificarlas con contadores de hardware.

## Lectura previa

1. **Drepper, *What Every Programmer Should Know About Memory*** (2007),
   secciones 3 (cachés), 4 (memoria virtual y TLB) y 6 (qué pueden hacer los
   programadores). Todo lo que pase en el camino crítico es un problema de
   memoria antes que de instrucciones.
2. **Paoloni, *How to Benchmark Code Execution Times on Intel IA-32 and IA-64
   Instruction Set Architectures*** (Intel, 2010). El *white paper* que explica
   por qué `rdtsc` solo no alcanza y cómo serializar. Corto y directo.
3. **Gil Tene, *How NOT to Measure Latency*** (charla, varias ediciones desde
   2015). Percentiles, histogramas y el error de *coordinated omission*.
4. **Dean & Barroso, "The Tail at Scale"** (CACM, 2013). Por qué la cola de la
   distribución domina cuando un resultado depende de muchas operaciones.

## Teoría

### 1. Latencia, jitter y la cola

La latencia mínima de un camino de código la fija el hardware. Lo que agrega el
software es **variabilidad** (*jitter*): algo interrumpe o demora al camino
crítico de vez en cuando. Un sistema con mediana de 2 µs y p99,9 de 80 µs es,
para estas cargas, un sistema de 80 µs.

Por qué no sirve el promedio: si 999 de cada 1000 operaciones tardan 2 µs y una
tarda 10 ms, el promedio es ~12 µs, un número que **no le ocurre a ninguna
operación** y que esconde por completo el problema real. Reportá siempre:
mínimo, mediana (p50), p99, p99,9, p99,99 y máximo, con la cantidad de muestras
(un p99,99 con 10 000 muestras es una sola medición).

| Fuente de variabilidad | Magnitud típica | Remedio |
|---|---|---|
| Interrupciones (timer, dispositivos) | 1–10 µs cada una | Polling; núcleos sin interrupciones |
| Cambios de contexto y scheduler | µs, más el costo de caché fría | Una tarea fija por núcleo, sin preempción |
| Cambios de privilegio (syscalls) | cientos de ns, más con mitigaciones de Spectre/Meltdown | Aplicación en ring 0 (unikernel) o sin syscalls en el camino |
| Fallos de TLB | decenas a cientos de ciclos por recorrido | Páginas de 2 MiB o 1 GiB |
| Fallos de caché | ~100 ns a RAM; más en NUMA remoto | Datos compactos y alineados; precalentamiento |
| Asignación de memoria | variable, con locks | Todo preasignado; pools de tamaño fijo |
| Locks y contención | de ns a ms | Datos por núcleo; colas SPSC sin locks |
| Copias de datos | proporcional al tamaño | Camino sin copias (*zero-copy*) |
| Estados de energía del CPU | salir de un estado C profundo: decenas de µs | Deshabilitar estados C y cambios de frecuencia |
| Firmware (SMI) | decenas de µs a ms | Configuración del BIOS; se detectan, no se evitan desde el kernel |
| Page faults | µs | Todo mapeado y tocado al arrancar |
| Hipervisor (en VMs) | arbitraria | Medir en hardware real |

Las magnitudes son órdenes de magnitud orientativos; dependen del procesador.
Medilas vos en tu máquina con las herramientas de la práctica.

### 2. Medir con el TSC

`rdtsc` no es una instrucción serializante: el procesador puede ejecutarla antes
de que terminen instrucciones anteriores o después de que empiecen las
siguientes, y la medición queda corrida. El patrón recomendado por Intel
(Paoloni) es:

```rust
use core::arch::asm;

#[inline(always)]
fn tsc_start() -> u64 {
    let (lo, hi): (u32, u32);
    // lfence: espera a que terminen las instrucciones anteriores antes de leer el TSC
    unsafe { asm!("lfence", "rdtsc", out("eax") lo, out("edx") hi, options(nomem, nostack)) };
    ((hi as u64) << 32) | lo as u64
}

#[inline(always)]
fn tsc_end() -> u64 {
    let (lo, hi): (u32, u32);
    // rdtscp espera a lo anterior; el lfence final impide adelantar lo siguiente
    unsafe { asm!("rdtscp", "lfence", out("eax") lo, out("edx") hi, out("ecx") _,
                  options(nomem, nostack)) };
    ((hi as u64) << 32) | lo as u64
}
```

Se usa `asm!` en vez de los intrínsecos de `core::arch` porque `_mm_lfence`
exige la *feature* SSE2, que el target [x86_64-hft.json](https://github.com/PTechSoftware/hft_kernel/blob/main/x86_64-hft.json)
deshabilita (`lfence` en sí funciona igual).

Cuatro reglas:

- **Medí el costo de medir**: corré `tsc_end() - tsc_start()` sin nada en el medio
  muchas veces y restá la mediana (o reportala aparte).
- **TSC invariante** (lección 06): sin él, los ciclos no son tiempo.
- **Convertí a nanosegundos fuera del camino crítico**: guardá ciclos y
  convertí al reportar.
- **Mismo núcleo**: comparar TSC de núcleos distintos supone que están
  sincronizados; verificalo (lección 10) antes de medir latencias entre núcleos.

### 3. Histogramas sin asignar memoria

Guardar cada muestra no escala y perturba lo que medís. Un histograma de
cubetas **log-lineales** (la idea de HdrHistogram) da error relativo acotado
con memoria fija: cada potencia de dos se divide en `2^S` subcubetas.

```rust
const SUB_BITS: u32 = 5;                 // 32 subcubetas por octava → error < 1/32 ≈ 3 %
const SUB: u64 = 1 << SUB_BITS;
const BUCKETS: usize = 64 * SUB as usize;

pub struct Hist { counts: [u64; BUCKETS], max: u64, total: u64 }

impl Hist {
    #[inline]
    pub fn record(&mut self, v: u64) {
        let idx = if v < SUB {
            v as usize                                   // valores chicos: exactos
        } else {
            let msb = 63 - v.leading_zeros();            // octava
            let shift = msb - SUB_BITS;
            let sub = (v >> shift) & (SUB - 1);          // posición dentro de la octava
            ((shift as u64 + 1) * SUB + sub) as usize
        };
        self.counts[idx] += 1;
        self.total += 1;
        if v > self.max { self.max = v; }
    }
    // percentile(p): recorrer acumulando hasta superar p·total y devolver el
    // límite superior de esa cubeta.
}
```

Un histograma por núcleo, sin locks; otro núcleo (o la shell) los lee y los
fusiona sumando cubetas. Comprobá la función de índice con tests en el host
(monotonía, límites de cada octava): es fácil equivocarse por uno.

### 4. Coordinated omission

Si tu generador de carga envía la siguiente petición **cuando llega la
respuesta anterior**, una pausa de 10 ms del sistema produce *una* muestra mala
en vez de las cientos que habrían ocurrido con tráfico real a tasa constante: el
medidor "coordinó" con el sistema y omitió justo las mediciones malas. Remedio:
generar la carga con un calendario fijo (enviar en `t0 + k·periodo`) y medir
cada respuesta contra su hora **planificada** de envío, no contra la real.

### 5. Detectar tiempo robado

Un bucle que solo lee el TSC debería ver saltos de unos pocos ciclos. Cualquier
salto grande es tiempo en que el núcleo hizo otra cosa: una interrupción, una
SMI del firmware, el hipervisor, una salida de un estado de energía.

```rust
pub fn tsc_gap_detector(duration_cycles: u64, threshold: u64, hist: &mut Hist) -> u64 {
    let start = tsc_start();
    let mut prev = start;
    let mut worst = 0;
    while prev - start < duration_cycles {
        let now = unsafe { core::arch::x86_64::_rdtsc() }; // sin serializar: solo buscamos saltos
        let gap = now - prev;
        if gap > threshold { hist.record(gap); worst = worst.max(gap); }
        prev = now;
    }
    worst
}
```

Es la misma idea que `hwlatdetect` y el *osnoise tracer* de Linux. En Intel,
el MSR `MSR_SMI_COUNT` (`0x34`) cuenta las SMI desde el reset: leerlo antes y
después de un salto inexplicado dice si fue el firmware.

### 6. Aislamiento de núcleos

```
         núcleos de servicio                   núcleos aislados
  ┌──────────┬──────────┐        ┌──────────────┬──────────────┐
  │  cpu0    │  cpu1    │        │  cpu2        │  cpu3        │
  │ timer    │ shell    │        │ sin tick     │ sin tick     │
  │ IRQs     │ tareas   │        │ sin IRQs     │ sin IRQs     │
  │ consola  │ generales│        │ 1 tarea      │ 1 tarea      │
  │ volcado  │          │        │ bucle de     │ bucle de     │
  │ de logs  │          │        │ sondeo       │ sondeo       │
  └──────────┴──────────┘        └──────────────┴──────────────┘
```

En un núcleo aislado:

- **Sin tick**: el timer del LAPIC enmascarado (o en *one-shot* sin programar).
  El scheduler de ese núcleo no corre porque hay una única tarea.
- **Sin interrupciones de dispositivos**: la afinidad de cada vector MSI-X
  (lección 12) apunta a núcleos de servicio.
- **Sin IPI** salvo las indispensables. La fuente más común son los *TLB
  shootdown* (lección 10): si nadie desmapea memoria que ese núcleo usa, no
  llegan. Evitá desmapear en caliente.
- **Sin balanceo de carga**: el *work stealing* no toca núcleos aislados.
- **Hyperthreading**: los dos hilos lógicos de un núcleo comparten unidades de
  ejecución, cachés L1/L2 y TLB. Dejá ocioso al hermano (sin `hlt` si querés
  evitar transiciones, o deshabilitado en el firmware). La topología sale de
  `CPUID` (hojas `0xB`/`0x1F`) o de la MADT más los APIC ID.

### 7. El camino de red por polling

```rust
loop {                                    // núcleo aislado, nunca cede el CPU
    let n = nic.rx_burst(&mut pkts[..32]);       // hasta 32 punteros a buffers del pool
    for i in 0..n {
        if i + 1 < n { prefetch(pkts[i + 1].data()); }
        let t0 = tsc_start();
        let reply = app.on_packet(&mut pkts[i]); // procesa en el mismo buffer
        if let Some(r) = reply { nic.tx_enqueue(r); }
        hist.record(tsc_end() - t0);
    }
    nic.tx_flush();                       // una sola notificación / escritura de TDT por lote
    nic.rx_refill();
}
```

- Interrupciones de la placa deshabilitadas en esa cola.
- Buffers de un **pool preasignado** sobre páginas grandes; la aplicación
  procesa el paquete en el buffer donde lo dejó la placa (*zero-copy*) y lo
  devuelve al pool.
- **Lotes**: una escritura al registro de cola (*doorbell*) por lote, no por
  paquete. Las escrituras MMIO no se cachean y son caras.
- **Una cola por núcleo** (RSS o filtros de flujo por hardware) para que cada
  conexión caiga siempre en el mismo núcleo y no haya estado compartido.
- **Stack especializado**: con pocas conexiones conocidas, un camino rápido que
  asume el caso común (segmento en orden, sin opciones inesperadas) y deriva todo
  lo demás al stack general de la lección 14.
- **Cabeceras precalculadas**: la respuesta reutiliza una plantilla y solo se
  completan los campos variables; el checksum se ajusta de forma incremental
  (RFC 1624).

### 8. Memoria

- **Alcance del TLB**: con páginas de 4 KiB, un TLB de unos pocos miles de
  entradas cubre algunos MiB; con páginas de 2 MiB cubre varios GiB. Páginas de
  2 MiB para el kernel, el heap y los pools; de 1 GiB para el mapeo de memoria
  física (lección 03; verificá el bit `PDPE1GB` en `CPUID 0x8000_0001`, `EDX` bit 26).
- **Línea de caché de 64 bytes**: estructuras del camino crítico alineadas
  (`#[repr(align(64))]`) y sin *false sharing*: los índices de productor y
  consumidor de una cola SPSC en líneas distintas (lección 08).
- **Datos calientes y fríos separados**: lo que se lee por paquete, junto y
  compacto; estadísticas y configuración en otra parte.
- **Precalentar**: tocar todas las páginas y estructuras al arrancar, para que
  no haya page faults ni fallos de TLB en el primer paquete real.
- **NUMA**: en máquinas con varios zócalos, la memoria de cada tarea se toma del
  nodo de su núcleo y de su placa de red. La topología viene en las tablas ACPI
  `SRAT` (qué memoria y qué CPUs pertenecen a cada nodo) y `SLIT` (distancias
  relativas entre nodos).

### 9. Control del procesador

- **Estados C**: el núcleo aislado nunca ejecuta `hlt` ni `mwait`. Salir de un
  estado profundo cuesta decenas de µs. Dentro del bucle de espera activa,
  `pause` reduce consumo y es amable con el hilo hermano sin dormir el núcleo.
- **Frecuencia**: sin escalado dinámico; decidir sobre el modo turbo (más rápido,
  pero con variaciones según temperatura y núcleos activos).
- **Instrucciones vectoriales anchas**: en varios modelos, AVX-512 (y en algunos
  AVX2 intensivo) bajan la frecuencia del núcleo por un tiempo. Evitalas en el
  camino crítico salvo que midas que convienen.
- Muchas de estas opciones solo se controlan desde la configuración del
  firmware (estados C, turbo, SMT, perfiles de "baja latencia").

### 10. Reloj y marcas de tiempo

- TSC invariante como único reloj en el camino crítico.
- Marcas de tiempo por hardware en la placa de red (recepción y transmisión):
  miden lo que pasa antes de que el paquete llegue al software.
- PTP (IEEE 1588) si hace falta correlacionar con relojes externos.

### 11. Contadores de rendimiento (PMU)

La PMU arquitectural de Intel (descubierta con `CPUID` hoja `0xA`) tiene
contadores fijos y programables, accesibles por MSR:

| MSR | Dirección | Uso |
|---|---|---|
| `IA32_FIXED_CTR0` | `0x309` | Instrucciones retiradas |
| `IA32_FIXED_CTR1` | `0x30A` | Ciclos de núcleo no detenido |
| `IA32_FIXED_CTR2` | `0x30B` | Ciclos de referencia no detenido |
| `IA32_FIXED_CTR_CTRL` | `0x38D` | Habilitar los fijos por anillo |
| `IA32_PERF_GLOBAL_CTRL` | `0x38F` | Habilitación global |
| `IA32_PERFEVTSEL0..` / `IA32_PMC0..` | `0x186..` / `0xC1..` | Contadores programables (evento + máscara) |

Con los programables medís fallos de caché de último nivel, de TLB y de
predicción de saltos; los códigos de evento dependen de la microarquitectura
(SDM volumen 3B y las tablas de eventos de Intel). IPC = instrucciones /
ciclos es la primera métrica para saber si un camino está limitado por memoria.
En AMD los MSR son otros: consultá su manual.

### 12. Observabilidad sin perturbar

- Registro de eventos en un **buffer circular por núcleo**, binario y sin
  formatear (marca de TSC + id de evento + un par de argumentos). Otro núcleo lo
  vuelca. Nunca imprimir desde el camino crítico: una línea por serie tarda
  milisegundos.
- Contadores por núcleo, leídos desde afuera (sin atómicos con `SeqCst` en el
  camino: un `Relaxed` del dueño y lectura `Relaxed` del observador alcanza para
  estadísticas).

## Práctica guiada

### Paso 1 — Medir antes de cambiar nada

1. Implementá `tsc_start`/`tsc_end` y medí su costo propio.
2. Implementá el histograma log-lineal con tests en el host.
3. Comando `lat` en la shell que imprima min / p50 / p99 / p99,9 / max en
   ciclos y en ns.
4. Qué medir: el tiempo desde que el paquete está en el anillo de recepción
   hasta que la respuesta está en el de transmisión (*tick-to-trade* interno).
5. **Medir en hardware real**. En una VM, el hipervisor y el sistema anfitrión
   dominan la variabilidad. QEMU (incluso con KVM) sirve para verificar que el
   código es correcto, no para conclusiones de rendimiento.

### Paso 2 — Detector de tiempo robado

Corré `tsc_gap_detector` durante 60 s en cada núcleo, primero sin cambiar nada:
vas a ver el tick del timer, las interrupciones de teclado y serie, y lo que
aporte el firmware. Guardá este histograma como línea de base: cada paso
siguiente tiene que mejorarlo.

### Paso 3 — Aislar núcleos

- Parámetro de arranque (o constante) con la máscara de núcleos aislados.
- El scheduler no pone tareas en ellos salvo las fijadas explícitamente.
- Al lanzar la tarea aislada: enmascarar el timer del LAPIC en ese núcleo,
  verificar que ningún vector MSI-X apunta a él, y entrar al bucle.
- Repetir el detector: lo que quede debería ser atribuible al firmware
  (contrastalo con `MSR_SMI_COUNT`).

### Paso 4 — Camino de red por polling y sin copias

1. Pool de buffers sobre páginas de 2 MiB, con lista libre SPSC por núcleo.
2. Modo polling en el driver de la lección 14, con API por lotes (`rx_burst`,
   `tx_enqueue`, `tx_flush`).
3. Eco UDP en el núcleo aislado, con histograma por paquete.
4. Comparar contra el eco de la lección 14 (interrupciones + stack general).

### Paso 5 — Memoria

- Mapear kernel, heap y pools con páginas de 2 MiB.
- Auditar las estructuras del camino crítico: `size_of`, `align_of`, y en qué
  líneas de caché caen sus campos.
- Precalentar todo al arrancar.
- Medir con la PMU fallos de TLB y de caché antes y después.

### Paso 6 — Placas de red reales

virtio no existe fuera de las VMs. Para hardware real hay que escribir un driver
para una familia concreta: las Intel (`igb`, `ixgbe`, `i40e`, `ice`) tienen
documentación pública detallada y son el punto de partida habitual. Los drivers
de DPDK y el proyecto académico `ixy` son buenas referencias de drivers en modo
polling.

## Cómo probarlo

- El detector de saltos de TSC en un núcleo aislado no registra nada durante
  minutos, salvo lo atribuible al firmware.
- El histograma del eco UDP muestra p99,9 cercano a la mediana.
- Cada optimización se valida comparando histogramas antes y después, con la
  misma carga y la misma cantidad de muestras. Si no se ve en el histograma, no
  se integra.
- El generador de carga trabaja a tasa fija y mide contra la hora planificada
  (sin *coordinated omission*).

## Errores típicos

- Optimizar el promedio y empeorar la cola.
- Medir bajo emulación y sacar conclusiones.
- Tiempos que solo valen con la caché caliente: medir también el primer paquete
  después de un período de inactividad.
- Incluir el costo de medir dentro de lo medido: `rdtscp` y `lfence` tienen un
  costo propio.
- Comparar TSC de núcleos distintos sin verificar su sincronización.
- Un generador de carga de lazo cerrado (envía al recibir): *coordinated omission*.
- Reportar p99,99 con pocas muestras.
- Imprimir o asignar memoria "solo para depurar" dentro del bucle aislado.
- Olvidar que el hilo hermano de *hyperthreading* comparte el núcleo.

## Ejercicios

### Básicos

1. Medí el costo de `tsc_start`/`tsc_end` vacíos y de un `rdtsc` solo. Explicá
   la diferencia.
2. Medí el costo de una entrada y salida de interrupción: un handler vacío
   disparado con `int` desde un bucle, en ciclos, con histograma.
3. Agregá a la shell un comando que corra el detector de tiempo robado en un
   núcleo dado y muestre el histograma.

### Intermedios

1. Medí el costo de un cambio de contexto (dos tareas que se ceden el CPU) y de
   una syscall vacía (lección 11). Compará con y sin `swapgs` / cambio de `CR3`.
2. Escribí un microbenchmark que recorra un arreglo con saltos aleatorios de
   tamaño creciente (4 KiB … 1 GiB) y graficá ciclos por acceso: vas a ver los
   escalones de L1, L2, L3, RAM y TLB. Repetilo con páginas de 2 MiB.
3. Demostrá *false sharing*: dos núcleos incrementando contadores en la misma
   línea y en líneas distintas.

### Avanzados

1. Driver `ixgbe` o `igb` en modo polling en hardware real, con eco UDP y
   comparación de histogramas contra Linux con el mismo hardware.
2. Registro de eventos binario por núcleo, volcado por un núcleo de servicio, y
   un decodificador en el host que reconstruya una línea de tiempo.
3. Integrar la PMU: comando `perf <evento>` que mida un fragmento de código y
   reporte IPC y fallos de caché.

## Autoevaluación

1. ¿Por qué no alcanza con `rdtsc` al inicio y al final de un fragmento?
   <details><summary>Respuesta</summary>Porque no es serializante: la ejecución
   fuera de orden puede adelantar o atrasar la lectura respecto del código medido.
   Se usa `lfence; rdtsc` al inicio y `rdtscp; lfence` al final.</details>
2. Mediana 2 µs, promedio 4 µs, p99,9 120 µs. ¿Qué número informás primero y
   qué buscás?
   <details><summary>Respuesta</summary>La cola (p99,9 y máximo). Buscás la fuente
   de esos eventos raros: interrupciones, SMI, page faults, cambios de contexto;
   el promedio no ayuda a encontrarlos.</details>
3. Explicá *coordinated omission* con un ejemplo.
   <details><summary>Respuesta</summary>Un cliente que envía la próxima petición
   al recibir la anterior: si el servidor se congela 50 ms, el cliente registra
   una sola respuesta lenta, aunque con tráfico a tasa fija habrían quedado
   decenas de peticiones esperando. Se corrige midiendo contra la hora planificada
   de envío.</details>
4. ¿Qué ventaja tiene un histograma log-lineal sobre guardar todas las muestras?
   <details><summary>Respuesta</summary>Memoria fija y sin asignaciones, registro
   en O(1) con pocas instrucciones, error relativo acotado, y fusión trivial entre
   núcleos sumando cubetas.</details>
5. El detector de saltos muestra un salto de 150 µs cada pocos segundos en un
   núcleo aislado, sin IRQs ni tick. ¿Cómo confirmás que es el firmware?
   <details><summary>Respuesta</summary>Leyendo `MSR_SMI_COUNT` antes y después:
   si aumentó, hubo una SMI. También verificando que no llegó ningún vector
   (contadores por vector en la IDT).</details>
6. ¿Por qué las páginas de 2 MiB reducen la latencia en la cola y no solo en
   promedio?
   <details><summary>Respuesta</summary>Porque los fallos de TLB aparecen de forma
   irregular según el patrón de acceso; con más alcance de TLB desaparecen los
   recorridos de tablas que producen los picos, además de bajar el costo
   medio.</details>
7. ¿Por qué un núcleo aislado no debería ejecutar `hlt`?
   <details><summary>Respuesta</summary>Porque entra en un estado de bajo consumo
   del que salir cuesta tiempo variable, y además necesita una interrupción para
   despertar. El bucle de sondeo con `pause` mantiene el núcleo activo.</details>
8. ¿Qué IPI pueden seguir llegando a un núcleo aislado y cómo las evitás?
   <details><summary>Respuesta</summary>Principalmente TLB shootdowns y pedidos
   de replanificación. Se evitan no desmapeando memoria compartida en caliente,
   no despertando tareas en ese núcleo y excluyéndolo del balanceo.</details>

## Listo cuando

Esta lección no termina; es un ciclo de medir, identificar la mayor fuente de
variabilidad, eliminarla y volver a medir. Como hitos:

- [ ] Hay histogramas de latencia por núcleo y un comando para verlos.
- [ ] El detector de tiempo robado tiene una línea de base documentada.
- [ ] Un núcleo aislado corre un eco UDP por polling con p99,9 cercano a la mediana.

## Bibliografía

### Esencial

- **Drepper, *What Every Programmer Should Know About Memory*** (Red Hat, 2007,
  gratis). — Cachés, TLB, NUMA y prefetch: la base física de casi todas las
  optimizaciones de esta lección.
- **Paoloni, *How to Benchmark Code Execution Times on Intel IA-32 and IA-64
  Instruction Set Architectures*** (Intel, 2010). — Cómo usar `rdtsc`/`rdtscp`
  correctamente.
- **Gregg, *Systems Performance: Enterprise and the Cloud*** (2ª ed.,
  Addison-Wesley, 2020), capítulos sobre metodologías, CPU y memoria. —
  Metodología de análisis (USE, *drill-down*) y cómo leer contadores.
- **Tene, *How NOT to Measure Latency*** (charla) y la documentación de
  **HdrHistogram**. — Percentiles, histogramas y *coordinated omission*.

### Complementaria

- **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual***,
  volumen 3, capítulos *Performance Monitoring* y la descripción de `RDTSC`,
  `RDTSCP` y el TSC invariante. — Referencia de PMU y TSC.
- **Intel, *Intel 64 and IA-32 Architectures Optimization Reference Manual***. —
  Cómo se comporta la microarquitectura: cachés, prefetch, penalidades.
- **Fog, *Optimization manuals*** (agner.org), en especial *The
  microarchitecture of Intel, AMD and VIA CPUs* e *Instruction tables*. —
  Latencias por instrucción y detalles de cada generación.
- **Documentación del kernel Linux**: `Documentation/timers/no_hz.rst`
  (*NO_HZ: Reducing Scheduling-Clock Ticks*), los parámetros `isolcpus`,
  `nohz_full` e `irqaffinity` en *kernel-parameters*, y el *osnoise tracer*. —
  Cómo resuelve los mismos problemas un kernel de propósito general.
- **IEEE 1588 (PTP)**. — Sincronización de relojes con marcas de hardware.
- **Documentación de DPDK** (*Programmer's Guide*: *Poll Mode Driver*,
  *Mempool Library*, *Ring Library*). — El diseño de referencia de la industria
  para todo el paso 4.

### Papers y artículos

- **Dean & Barroso, "The Tail at Scale"**, CACM, 2013. — Por qué la cola domina.
- **Li, Sharma, Ports & Gribble, "Tales of the Tail: Hardware, OS, and
  Application-level Sources of Tail Latency"**, SoCC 2014. — Estudio sistemático
  de fuentes de latencia de cola, muchas de la tabla de la sección 1.
- **Mogul & Ramakrishnan, "Eliminating Receive Livelock in an Interrupt-Driven
  Kernel"**, ACM TOCS, 1997. — Interrupciones vs. polling.
- **Rizzo, "netmap: A Novel Framework for Fast Packet I/O"**, USENIX ATC 2012. —
  Lotes y anillos compartidos.
- **Belay et al., "IX: A Protected Dataplane Operating System for High
  Throughput and Low Latency"**, OSDI 2014. — Núcleos dedicados con polling y
  procesamiento hasta completar.
- **Peter et al., "Arrakis: The Operating System is the Control Plane"**,
  OSDI 2014. — Sacar al kernel del camino de datos.
- **Ousterhout et al., "Shenango: Achieving High CPU Efficiency for
  Latency-sensitive Datacenter Workloads"**, NSDI 2019. — Reasignar núcleos en
  microsegundos sin perder latencia.
- **Kaffes et al., "Shinjuku: Preemptive Scheduling for µsecond-scale Tail
  Latency"**, NSDI 2019. — Preempción a escala de microsegundos.
- **Emmerich et al., "The Case for Writing Network Drivers in High-Level
  Programming Languages"**, ANCS 2019. — Drivers de polling en Rust y su costo
  real.

### Código para leer

- **ixy / ixy.rs**: drivers ixgbe y virtio por polling, pequeños y comentados.
- **DPDK**: `drivers/net/ixgbe/` y `lib/ring/` (anillo SPSC/MPMC sin locks).
- **HdrHistogram** (implementaciones en C y en Rust, crate `hdrhistogram`). —
  Referencia para el histograma del paso 1.
- **rt-tests** (`cyclictest`, `hwlatdetect`). — Herramientas de Linux para medir
  latencia y tiempo robado; misma idea que el detector de la sección 5.

Bibliografía general del curso: [recursos.md](#recursos). Conceptos de base:
[00-fundamentos.md](#lec-00).


---

<a id="glosario"></a>

# Apéndice A — Glosario

| Término | Significado |
|---|---|
| ABI | Convención binaria: cómo se pasan argumentos, qué registros se preservan |
| ACPI | Tablas del firmware que describen el hardware |
| AP | *Application Processor*: cualquier núcleo que no es el que arrancó el sistema |
| APIC | Controlador de interrupciones moderno; ver LAPIC e I/O APIC |
| BAR | Registro PCI que indica dónde están los registros de un dispositivo |
| BSP | *Bootstrap Processor*: el núcleo que arranca el sistema |
| Callee-saved | Registros que una función debe devolver intactos (`rbx`, `rbp`, `r12`–`r15`) |
| CR2 | Registro con la dirección que provocó el último page fault |
| CR3 | Registro con la dirección física de la tabla de páginas de nivel 4 |
| DMA | Acceso directo del dispositivo a la RAM, sin pasar por el CPU |
| ECAM | Acceso al espacio de configuración PCIe mapeado en memoria |
| EFER | MSR que habilita modo largo (`LME`), `syscall` (`SCE`) y el bit NX (`NXE`) |
| EOI | Aviso de fin de interrupción al controlador |
| False sharing | Dos núcleos escribiendo variables distintas que comparten línea de caché |
| Fault / trap / abort | Clases de excepción: se reintenta la instrucción, se continúa con la siguiente, o no se puede retomar |
| Frame | Bloque de memoria física, normalmente de 4 KiB |
| GDT | Tabla de segmentos; en 64 bits define sobre todo niveles de privilegio y el TSS |
| GSI | Número global de una entrada de interrupción en los I/O APIC |
| HPET | Timer de alta precisión, accedido por memoria |
| I/O APIC | Recibe interrupciones de dispositivos y las reparte entre núcleos |
| ICW | Palabras de inicialización del PIC 8259 (ICW1 a ICW4) |
| IDT | Tabla que asocia cada vector de interrupción con su handler |
| IF | Bit 9 de `RFLAGS`; en 0 el CPU no acepta interrupciones enmascarables |
| Interrupt gate / trap gate | Tipos de entrada de la IDT; la primera deshabilita interrupciones al entrar |
| IPI | Interrupción enviada de un núcleo a otro |
| IRQ | Línea de pedido de interrupción de un dispositivo |
| IST | Pilas alternativas definidas en el TSS para ciertas interrupciones |
| Jitter | Variabilidad de la latencia |
| LAPIC | Controlador de interrupciones local de cada núcleo, con su timer |
| LBA | Número de bloque lógico en un disco |
| MADT | Tabla ACPI con la lista de CPUs y controladores de interrupciones |
| MMIO | Registros de dispositivo accedidos como si fueran memoria |
| MSI / MSI-X | Interrupciones que el dispositivo envía directamente al LAPIC |
| MSR | Registros de configuración del CPU, leídos con `rdmsr` y escritos con `wrmsr` |
| NUMA | Arquitectura donde cada zócalo tiene memoria más cercana que el resto |
| PIC | Controlador de interrupciones antiguo (8259); el que usa hoy el proyecto |
| PIT | Timer antiguo (8254) de 1 193 182 Hz |
| Polling | Consultar el dispositivo en bucle en lugar de esperar una interrupción |
| Preempción | Quitarle el CPU a una tarea sin que lo ceda |
| Página | Bloque de memoria virtual |
| Quantum | Tiempo máximo que corre una tarea antes de ser desalojada |
| Red zone | 128 bytes debajo de `rsp` que la ABI deja usar sin moverlo; deshabilitada en el kernel |
| Ring 0 / ring 3 | Niveles de privilegio del kernel y del usuario |
| RSDP | Puntero raíz a las tablas ACPI |
| RSS | Reparto de paquetes entrantes en varias colas según un hash del flujo |
| Scancode | Código que envía el teclado al apretar (*make*) o soltar (*break*) una tecla |
| Selector | Valor de un registro de segmento: índice en la GDT, tabla y nivel de privilegio pedido (RPL) |
| SIPI | Interrupción que hace arrancar a un AP |
| SMI | Interrupción del firmware, invisible para el kernel |
| SMP | Multiprocesamiento simétrico: varios núcleos equivalentes |
| SPSC | Cola de un productor y un consumidor |
| Tickless | Kernel sin interrupción periódica de timer |
| TLB shootdown | Invalidar una entrada de TLB en los demás núcleos |
| TLB | Caché de traducciones de direcciones virtuales a físicas |
| Trampolín | Código breve que lleva al CPU de un modo o contexto a otro |
| TSC | Contador de ciclos del CPU, leído con `rdtsc` |
| TSS | Estructura con las pilas que usa el CPU al cambiar de privilegio |
| Unikernel | Kernel y aplicación compilados juntos, en un solo espacio de direcciones |
| Vector | Número (0–255) que identifica una interrupción en la IDT |
| VFS | Capa de abstracción común a todos los sistemas de archivos |
| virtio | Familia de dispositivos paravirtualizados para máquinas virtuales |
| Virtqueue | Cola compartida entre driver y dispositivo en virtio |
| Zero-copy | Procesar los datos en el buffer donde llegaron, sin copiarlos |


---

<a id="recursos"></a>

# Apéndice B — Bibliografía y recursos

Cada lección tiene al final su propia bibliografía, con capítulos concretos. Esta
página es la vista general: qué leer de base, en qué orden y dónde está cada
especificación.

Convenciones: **★** = esencial para el curso · *(gratis)* = disponible en línea
sin costo, de forma legal.

## Ruta de lectura sugerida

Si solo vas a leer una cosa por módulo, que sea esta:

| Momento | Lectura | Para qué |
|---|---|---|
| Antes de empezar | ★ Oppermann, *Writing an OS in Rust*, posts 1 a 7 | Entender el código que ya existe (lección 00) |
| Antes de empezar | ★ Bryant y O'Hallaron, *CSAPP*, caps. 3, 8 y 9 | Ensamblador x86-64, control de flujo excepcional, memoria virtual |
| Módulo II (memoria) | ★ OSTEP, caps. 13 a 23 (*Virtualization*, memoria) | Espacios de direcciones, paginación, TLB, asignación |
| Módulo III (interrupciones) | ★ Intel SDM Vol. 3A, capítulo del APIC + OSDev Wiki | Registros del LAPIC e I/O APIC |
| Módulo IV (concurrencia) | ★ OSTEP, parte *Concurrency* + ★ Bos, *Rust Atomics and Locks* | Locks, condiciones, atómicos y orden de memoria |
| Módulo VI (procesos) | ★ xv6 book, caps. 1 a 4 | Cómo encajan procesos, page tables y syscalls en un Unix real |
| Módulo VII (E/S) | ★ VIRTIO spec + ★ OSTEP, parte *Persistence* + Fall y Stevens, *TCP/IP Illustrated Vol. 1* | Drivers, sistemas de archivos, protocolos |
| Módulo VIII (rendimiento) | Drepper, *What Every Programmer Should Know About Memory* + Gregg, *Systems Performance* | Cachés, TLB, NUMA, metodología de medición |

## Libros de texto de sistemas operativos

- ★ **Remzi H. Arpaci-Dusseau y Andrea C. Arpaci-Dusseau, *Operating Systems:
  Three Easy Pieces*** (`ostep.org`, *gratis*). La mejor explicación conceptual
  de memoria virtual, scheduling, concurrencia y sistemas de archivos. Capítulos
  cortos con ejercicios y simuladores.
- ★ **Russ Cox, Frans Kaashoek y Robert Morris, *xv6: a simple, Unix-like
  teaching operating system*** (MIT, *gratis*, junto con el código). Un Unix
  completo en unas pocas miles de líneas. La versión actual es para RISC-V; los
  conceptos se trasladan directamente. Existe una edición anterior para x86.
- **Andrew S. Tanenbaum y Herbert Bos, *Modern Operating Systems***, 4.ª ed.
  (Pearson, 2014). Panorama amplio; buenos capítulos de E/S, multiprocesadores
  y seguridad.
- **Abraham Silberschatz, Peter B. Galvin y Greg Gagne, *Operating System
  Concepts***, 10.ª ed. (Wiley, 2018). El libro de texto clásico de grado.
- **Thomas Anderson y Michael Dahlin, *Operating Systems: Principles and
  Practice***, 2.ª ed. (Recursive Books, 2014). Muy bueno en concurrencia y en
  diseño de sistemas de archivos.
- **Maurice J. Bach, *The Design of the UNIX Operating System*** (Prentice
  Hall, 1986). Estructuras internas del Unix clásico: buffer cache, inodos,
  procesos. Sigue siendo la referencia para la lección 13.
- **John Lions, *Lions' Commentary on UNIX 6th Edition, with Source Code***
  (1977; reedición Peer-to-Peer, 1996). El código del Unix v6 comentado línea por línea.
- **Marshall Kirk McKusick, George V. Neville-Neil y Robert N. M. Watson, *The
  Design and Implementation of the FreeBSD Operating System***, 2.ª ed.
  (Addison-Wesley, 2014). Un kernel de producción explicado por sus autores.

## Kernels de producción (Linux)

- **Robert Love, *Linux Kernel Development***, 3.ª ed. (Addison-Wesley, 2010).
  Corto y claro: scheduler, syscalls, interrupciones, sincronización, timers,
  memoria, VFS.
- **Daniel P. Bovet y Marco Cesati, *Understanding the Linux Kernel***, 3.ª ed.
  (O'Reilly, 2005). Mucho más detallado; centrado en x86.
- **Mel Gorman, *Understanding the Linux Virtual Memory Manager*** (Prentice
  Hall, 2004, *gratis*). Asignador buddy, slab, tablas de páginas, reemplazo.
- **Jonathan Corbet, Alessandro Rubini y Greg Kroah-Hartman, *Linux Device
  Drivers***, 3.ª ed. (O'Reilly, 2005, *gratis*). PCI, interrupciones, DMA y
  mapeo de memoria desde el lado del driver.
- **Documentación del kernel Linux** (`docs.kernel.org`). En particular:
  `memory-barriers.txt`, *Unreliable Guide To Locking*, *CFS Scheduler*,
  *EEVDF Scheduler*, *NO_HZ: Reducing Scheduling-Clock Ticks*, la sección
  *x86-specific documentation* y *PCI Bus Subsystem*.

## Arquitectura x86_64 y programación a bajo nivel

- ★ **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual***,
  Vol. 3A–3D (*System Programming Guide*) y Vol. 2 (referencia de
  instrucciones), *gratis*. La fuente definitiva sobre paginación,
  interrupciones, APIC, MSR, `syscall`, arranque multiprocesador. Se consulta,
  no se lee de corrido. Citar siempre por título de capítulo: la numeración
  cambia entre ediciones.
- **AMD, *AMD64 Architecture Programmer's Manual***, Vol. 2 (*System
  Programming*) y Vol. 3 (instrucciones), *gratis*. Cubre lo mismo; en varios
  temas es más claro que el de Intel.
- ★ **Randal E. Bryant y David R. O'Hallaron, *Computer Systems: A Programmer's
  Perspective***, 3.ª ed. (Pearson, 2015). Caps. 3 (código máquina x86-64),
  7 (enlazado), 8 (control de flujo excepcional) y 9 (memoria virtual).
- **System V Application Binary Interface, AMD64 Architecture Processor
  Supplement** (*gratis*). Convención de llamadas, registros preservados,
  alineación de pila, red zone, formato ELF específico de x86-64.
- **John L. Hennessy y David A. Patterson, *Computer Architecture: A Quantitative
  Approach***, 6.ª ed. (Morgan Kaufmann, 2017). Jerarquía de memoria, coherencia,
  ejecución fuera de orden.
- **Vijay Nagarajan, Daniel J. Sorin, Mark D. Hill y David A. Wood, *A Primer on Memory
  Consistency and Cache Coherence***, 2.ª ed. (Morgan & Claypool, 2020). Qué
  garantiza el hardware al compartir memoria entre núcleos.
- **John R. Levine, *Linkers and Loaders*** (Morgan Kaufmann, 1999). ELF,
  reubicaciones, cargadores: base de la lección 11.
- **Agner Fog, *Optimization manuals*** (`agner.org/optimize`, *gratis*):
  microarquitectura y latencias de instrucciones por modelo de CPU.

## Rust para sistemas

- ★ **Philipp Oppermann, *Writing an OS in Rust*** (`os.phil-opp.com`, *gratis*).
  Principal para las lecciones 00 a 04 y para la alternativa `async` de la 07.
- ★ **Mara Bos, *Rust Atomics and Locks*** (O'Reilly, 2023, *gratis* en
  `marabos.nl/atomics`). Atómicos, orden de memoria, construcción de spinlocks,
  canales y `Arc`. Principal para la lección 08.
- ***The Rustonomicon*** (*gratis*): `unsafe`, aliasing, `PhantomData`,
  representación en memoria.
- ***The Embedonomicon*** (*gratis*): binarios sin `std`, linker scripts, puntos
  de entrada.
- ***The Rust Reference***, sección *Inline assembly*, y ***The Rust Unstable
  Book*** (`custom_test_frameworks`, `abi_x86_interrupt`).
- **Jon Gjengset, *Rust for Rustaceans*** (No Starch, 2021). Rust intermedio y
  avanzado: `unsafe`, `no_std`, diseño de APIs.

## Especificaciones

| Tema | Documento | Lecciones |
|---|---|---|
| ACPI | *Advanced Configuration and Power Interface Specification* (UEFI Forum) | 05, 06, 12, 15 |
| UEFI | *Unified Extensible Firmware Interface Specification* (UEFI Forum) | 09, 13 (GPT) |
| Limine | *Limine Boot Protocol*, en el repositorio de Limine | 09, 10 |
| Multiboot2 | *Multiboot2 Specification* (GNU) | 09 (alternativa) |
| Multiprocesador | *Intel MultiProcessor Specification* v1.4 (histórica) | 10 |
| I/O APIC | *Intel 82093AA I/O Advanced Programmable Interrupt Controller* (hoja de datos) | 05 |
| HPET | *IA-PC HPET (High Precision Event Timers) Specification* 1.0a (Intel) | 06 |
| PCI | *PCI Local Bus Specification* 3.0 y *PCI Express Base Specification* (PCI-SIG) | 12 |
| IOMMU | *Intel Virtualization Technology for Directed I/O Architecture Specification* | 12 |
| virtio | *Virtual I/O Device (VIRTIO) Specification* v1.2 o posterior (OASIS) | 12, 13, 14 |
| NVMe | *NVM Express Base Specification* | 13 |
| FAT32 | *Microsoft FAT Specification* (`fatgen103`) | 13 |
| ELF | *Tool Interface Standard ELF Specification* + suplemento x86-64 de la ABI System V | 11 |
| UART | *PC16550D Universal Asynchronous Receiver/Transmitter with FIFOs* (hoja de datos TI) | 01 |
| e1000 | *PCI/PCI-X Family of Gigabit Ethernet Controllers Software Developer's Manual* (Intel 8254x) | 14 |
| PTP | IEEE 1588 *Precision Time Protocol* | 15 |

## Concurrencia y sincronización

- ★ **Paul E. McKenney, *Is Parallel Programming Hard, And, If So, What Can You
  Do About It?*** (*gratis*). Locks, RCU, estructuras sin locks, barreras.
- **Maurice Herlihy, Nir Shavit, Victor Luchangco y Michael Spear, *The Art of
  Multiprocessor Programming***, 2.ª ed. (Morgan Kaufmann, 2020).
- **Paul E. McKenney, *Memory Barriers: a Hardware View for Software Hackers***
  (2010, *gratis*). Por qué existen las barreras, desde el protocolo de coherencia.
- Papers clásicos:
  - E. W. Dijkstra, *Cooperating Sequential Processes* (1965).
  - C. A. R. Hoare, *Monitors: An Operating System Structuring Concept*, CACM 1974.
  - B. Lampson y D. Redell, *Experience with Processes and Monitors in Mesa*,
    CACM 1980 (por qué una variable de condición se espera en un `while`).
  - J. Mellor-Crummey y M. Scott, *Algorithms for Scalable Synchronization on
    Shared-Memory Multiprocessors*, ACM TOCS 1991 (locks MCS).
  - L. Sha, R. Rajkumar y J. Lehoczky, *Priority Inheritance Protocols*, IEEE
    Transactions on Computers 1990.
  - P. Sewell et al., *x86-TSO: A Rigorous and Usable Programmer's Model for x86
    Multiprocessors*, CACM 2010.

## Memoria

- D. E. Knuth, *The Art of Computer Programming*, Vol. 1, §2.5 *Dynamic Storage
  Allocation* (sistema buddy, listas libres).
- P. Denning, *Virtual Memory*, ACM Computing Surveys 1970.
- P. Wilson, M. Johnstone, M. Neely y D. Boles, *Dynamic Storage Allocation: A
  Survey and Critical Review*, IWMM 1995.
- J. Bonwick, *The Slab Allocator: An Object-Caching Kernel Memory Allocator*,
  USENIX Summer 1994; y J. Bonwick y J. Adams, *Magazines and Vmem*, USENIX 2001.
- J. Evans, *A Scalable Concurrent malloc(3) Implementation for FreeBSD* (jemalloc), BSDCan 2006.
- D. Leijen, B. Zorn y L. de Moura, *Mimalloc: Free List Sharding in Action*, APLAS 2019.
- A. Bhattacharjee y D. Lustig, *Architectural and Operating System Support for
  Virtual Memory*, Synthesis Lectures on Computer Architecture (2017).

## Scheduling y tiempo

- F. J. Corbató, M. Merwin-Daggett y R. C. Daley, *An Experimental Time-Sharing
  System*, AFIPS 1962 (origen de la cola multinivel).
- C. L. Liu y J. Layland, *Scheduling Algorithms for Multiprogramming in a Hard
  Real-Time Environment*, JACM 1973 (rate-monotonic y EDF).
- C. Waldspurger y W. Weihl, *Lottery Scheduling: Flexible Proportional-Share
  Resource Management*, OSDI 1994.
- I. Stoica y H. Abdel-Wahab, *Earliest Eligible Virtual Deadline First: A
  Flexible and Accurate Mechanism for Proportional Share Resource Allocation* (1995).
- G. Varghese y T. Lauck, *Hashed and Hierarchical Timing Wheels*, SOSP 1987.
- T. Gleixner y D. Niehaus, *Hrtimers and Beyond: Transforming the Linux Time
  Subsystems*, Ottawa Linux Symposium 2006.

## Almacenamiento y sistemas de archivos

- ★ OSTEP, parte *Persistence* (caps. 36 a 44).
- S. Kleiman, *Vnodes: An Architecture for Multiple File System Types in Sun
  UNIX*, USENIX Summer 1986 (el origen del VFS).
- M. K. McKusick, W. Joy, S. Leffler y R. Fabry, *A Fast File System for UNIX*,
  ACM TOCS 1984.
- M. Rosenblum y J. Ousterhout, *The Design and Implementation of a
  Log-Structured File System*, ACM TOCS 1992.
- R. Card, T. Ts'o y S. Tweedie, *Design and Implementation of the Second
  Extended Filesystem* (1994); y D. Poirier, *The Second Extended File System:
  Internal Layout* (*gratis*).
- D. Giampaolo, *Practical File System Design with the Be File System* (Morgan
  Kaufmann, 1999; PDF *gratis* del autor).

## Redes

- **RFC** esenciales: 826 (ARP), 791 (IPv4), 792 (ICMP), 768 (UDP), 9293 (TCP,
  reemplaza al 793), 1071 y 1624 (checksum), 1122 (requisitos para hosts),
  2131 (DHCP), 1035 (DNS), 5681 (control de congestión), 6298 (temporizador de
  retransmisión), 7323 (escala de ventana y timestamps), 2018 (SACK).
- ★ **Kevin R. Fall y W. Richard Stevens, *TCP/IP Illustrated, Volume 1: The
  Protocols***, 2.ª ed. (Addison-Wesley, 2011).
- **Gary R. Wright y W. Richard Stevens, *TCP/IP Illustrated, Volume 2: The
  Implementation*** (Addison-Wesley, 1995). El stack de BSD comentado línea por
  línea: la mejor guía para escribir uno propio.
- **W. Richard Stevens, Bill Fenner y Andrew M. Rudoff, *UNIX Network
  Programming, Volume 1***, 3.ª ed. (2003). La API de sockets desde el lado del usuario.
- V. Jacobson, *Congestion Avoidance and Control*, SIGCOMM 1988.
- J. Mogul y K. K. Ramakrishnan, *Eliminating Receive Livelock in an
  Interrupt-Driven Kernel*, ACM TOCS 1997 (la idea detrás de NAPI).
- **smoltcp**: stack TCP/IP en Rust para `no_std`; dependencia y código para leer.

## Rendimiento y baja latencia

- U. Drepper, *What Every Programmer Should Know About Memory* (2007, *gratis*).
- B. Gregg, *Systems Performance: Enterprise and the Cloud*, 2.ª ed.
  (Addison-Wesley, 2020). Metodología de medición.
- G. Tene, *How NOT to Measure Latency* (charla). *Coordinated omission* y por
  qué los promedios engañan; y la biblioteca HdrHistogram.
- *Intel 64 and IA-32 Architectures Optimization Reference Manual*.
- L. Rizzo, *netmap: A Novel Framework for Fast Packet I/O*, USENIX ATC 2012.
- A. Belay et al., *IX: A Protected Dataplane Operating System for High
  Throughput and Low Latency*, OSDI 2014.
- S. Peter et al., *Arrakis: The Operating System is the Control Plane*, OSDI 2014.
- A. Ousterhout et al., *Shenango: Achieving High CPU Efficiency for
  Latency-sensitive Datacenter Workloads*, NSDI 2019.
- K. Kaffes et al., *Shinjuku: Preemptive Scheduling for µsecond-scale Tail
  Latency*, NSDI 2019.
- P. Emmerich et al., *The Case for Writing Network Drivers in High-Level
  Programming Languages*, ANCS 2019 (el proyecto **ixy**, con versión en Rust).
- **DPDK**: referencia de la industria para redes por polling en espacio de usuario.

## Diseño de kernels: papers para leer con calma

- D. Ritchie y K. Thompson, *The UNIX Time-Sharing System*, CACM 1974.
- B. Lampson, *Hints for Computer System Design*, SOSP 1983.
- J. Saltzer, D. Reed y D. Clark, *End-to-End Arguments in System Design*, ACM TOCS 1984.
- J. Liedtke, *On µ-Kernel Construction*, SOSP 1995.
- D. Engler, F. Kaashoek y J. O'Toole, *Exokernel: An Operating System
  Architecture for Application-Level Resource Management*, SOSP 1995.
- G. Klein et al., *seL4: Formal Verification of an OS Kernel*, SOSP 2009.
- A. Baumann et al., *The Multikernel: A New OS Architecture for Scalable
  Multicore Systems*, SOSP 2009.
- S. Boyd-Wickizer et al., *An Analysis of Linux Scalability to Many Cores*, OSDI 2010.
- A. Madhavapeddy et al., *Unikernels: Library Operating Systems for the Cloud*, ASPLOS 2013.
- A. Levy et al., *Multiprogramming a 64 kB Computer Safely and Efficiently*
  (Tock), SOSP 2017.
- A. Baumann, J. Appavoo, O. Krieger y T. Roscoe, *A fork() in the road*, HotOS 2019.
- K. Boos, N. Liyanage, R. Ijaz y L. Zhong, *Theseus: an Experiment in Operating
  System Structure and State Management*, OSDI 2020.
- V. Narayanan et al., *RedLeaf: Isolation and Communication in a Safe Operating
  System*, OSDI 2020.

## Kernels en Rust para leer

- **Redox OS**: microkernel completo, de uso general.
- **Asterinas** y **Maestro**: kernels monolíticos de uso general con interfaz
  compatible con Linux; los más cercanos al camino propuesto acá.
- **Theseus**: diseño experimental de espacio de direcciones único.
- **Hermit**: unikernel.
- **rCore** y su tutorial: pensado para enseñanza.
- **Tock**: sistema operativo para microcontroladores, con buen uso del sistema de tipos.

## Cursos universitarios con material abierto

- **MIT 6.1810 *Operating System Engineering*** (antes 6.S081 y 6.828): labs
  sobre xv6 (page tables, traps, copy-on-write, locks, sistema de archivos, red).
  Sus labs son un excelente complemento de las lecciones 03, 08, 11, 13 y 14.
- **UW–Madison CS 537**: el curso de los autores de OSTEP, con proyectos sobre xv6.
- **Stanford CS 140 / CS 212**: proyectos sobre Pintos (threads, user programs,
  memoria virtual, sistema de archivos).
- **CMU 15-410 *Operating System Design and Implementation***: se escribe un
  kernel x86 desde cero; su material sobre depuración y concurrencia es muy bueno.
- **UC Berkeley CS 162**: también sobre Pintos, con buenas notas de clase.

## Herramientas

- **QEMU**: `-d int,cpu_reset` (traza de interrupciones y reinicios), `-no-reboot`,
  `-s -S` (GDB), `-monitor stdio` con `info registers`, `info tlb`, `info mem`,
  `info pci`, `info lapic`, `info pic`. Documentación en `qemu.org/docs`.
- **GDB** con los símbolos del kernel (*Debugging with GDB*, manual oficial), o
  **LLDB** desde VS Code como está configurado en el proyecto.
- **Wireshark** sobre las capturas de `filter-dump`.
- **Bochs**: emulador más lento, con un depurador integrado muy estricto, que
  detecta errores que QEMU tolera.
- `objdump -d`, `readelf` y `nm` para inspeccionar el binario.
- **OSDev Wiki** (`wiki.osdev.org`) y su foro: la referencia más completa sobre
  hardware de PC desde el punto de vista del que escribe un kernel. Desparejo en
  calidad: contrastar con la especificación cuando algo no cierra.

## Lista de libros para seguimiento

Solo libros, sin papers, especificaciones, RFC ni manuales de fabricantes. Los
**requeridos** alcanzan para hacer el curso completo; los **opcionales** sirven
para profundizar en un tema. La columna *Estado* es para que marques tu
avance (☐ pendiente, ◐ leyendo, ☑ leído).

### Requeridos

| # | Título | Autores | Edición · Editorial · Año | Gratis | Lecciones | Estado |
|---|---|---|---|---|---|---|
| R1 | *Writing an OS in Rust* | Philipp Oppermann | 2.ª ed. · `os.phil-opp.com` (serie en línea) | Sí | 00–04, 07 | ☐ |
| R2 | *Operating Systems: Three Easy Pieces* | Remzi H. Arpaci-Dusseau, Andrea C. Arpaci-Dusseau | Arpaci-Dusseau Books · `ostep.org` (edición en línea) | Sí | 00, 02–04, 07, 08, 11, 13 | ☐ |
| R3 | *xv6: a simple, Unix-like teaching operating system* | Russ Cox, M. Frans Kaashoek, Robert Morris | Edición RISC-V · MIT · `pdos.csail.mit.edu/6.1810` | Sí | 00, 03, 07, 08, 11, 13 | ☐ |
| R4 | *Computer Systems: A Programmer's Perspective* | Randal E. Bryant, David R. O'Hallaron | 3.ª ed. · Pearson · 2015 | No | 00, 03, 11 | ☐ |
| R5 | *Rust Atomics and Locks: Low-Level Concurrency in Practice* | Mara Bos | 1.ª ed. · O'Reilly · 2023 | Sí (`marabos.nl/atomics`) | 08, 10 | ☐ |
| R6 | *Is Parallel Programming Hard, And, If So, What Can You Do About It?* | Paul E. McKenney | Edición en línea · kernel.org (*perfbook*) | Sí | 08, 10, 15 | ☐ |
| R7 | *TCP/IP Illustrated, Volume 1: The Protocols* | Kevin R. Fall, W. Richard Stevens | 2.ª ed. · Addison-Wesley · 2011 | No | 14 | ☐ |

### Opcionales

**Sistemas operativos en general**

| # | Título | Autores | Edición · Editorial · Año | Gratis | Lecciones | Estado |
|---|---|---|---|---|---|---|
| O1 | *Modern Operating Systems* | Andrew S. Tanenbaum, Herbert Bos | 4.ª ed. · Pearson · 2014 | No | General | ☐ |
| O2 | *Operating System Concepts* | Abraham Silberschatz, Peter Baer Galvin, Greg Gagne | 10.ª ed. · Wiley · 2018 | No | General | ☐ |
| O3 | *Operating Systems: Principles and Practice* | Thomas Anderson, Michael Dahlin | 2.ª ed. · Recursive Books · 2014 | No | 08, 13 | ☐ |
| O4 | *The Design of the UNIX Operating System* | Maurice J. Bach | 1.ª ed. · Prentice Hall · 1986 | No | 11, 13 | ☐ |
| O5 | *Lions' Commentary on UNIX 6th Edition, with Source Code* | John Lions | Reedición · Peer-to-Peer Communications · 1996 | No | 11, 13 | ☐ |
| O6 | *The Design and Implementation of the FreeBSD Operating System* | Marshall Kirk McKusick, George V. Neville-Neil, Robert N. M. Watson | 2.ª ed. · Addison-Wesley · 2014 | No | 07, 11–14 | ☐ |

**Kernel Linux**

| # | Título | Autores | Edición · Editorial · Año | Gratis | Lecciones | Estado |
|---|---|---|---|---|---|---|
| O7 | *Linux Kernel Development* | Robert Love | 3.ª ed. · Addison-Wesley · 2010 | No | 04, 06–08, 11, 13 | ☐ |
| O8 | *Understanding the Linux Kernel* | Daniel P. Bovet, Marco Cesati | 3.ª ed. · O'Reilly · 2005 | No | 03–05, 07, 11 | ☐ |
| O9 | *Understanding the Linux Virtual Memory Manager* | Mel Gorman | 1.ª ed. · Prentice Hall · 2004 | Sí | 02–04 | ☐ |
| O10 | *Linux Device Drivers* | Jonathan Corbet, Alessandro Rubini, Greg Kroah-Hartman | 3.ª ed. · O'Reilly · 2005 | Sí | 12–14 | ☐ |

**Arquitectura y bajo nivel**

| # | Título | Autores | Edición · Editorial · Año | Gratis | Lecciones | Estado |
|---|---|---|---|---|---|---|
| O11 | *Computer Architecture: A Quantitative Approach* | John L. Hennessy, David A. Patterson | 6.ª ed. · Morgan Kaufmann · 2017 | No | 03, 10, 15 | ☐ |
| O12 | *A Primer on Memory Consistency and Cache Coherence* | Vijay Nagarajan, Daniel J. Sorin, Mark D. Hill, David A. Wood | 2.ª ed. · Morgan & Claypool · 2020 | No | 08, 10 | ☐ |
| O13 | *Architectural and Operating System Support for Virtual Memory* | Abhishek Bhattacharjee, Daniel Lustig | 1.ª ed. · Morgan & Claypool · 2017 | No | 03, 15 | ☐ |
| O14 | *Linkers and Loaders* | John R. Levine | 1.ª ed. · Morgan Kaufmann · 1999 | No | 09, 11 | ☐ |
| O15 | *PCI Express System Architecture* | Ravi Budruk, Don Anderson, Tom Shanley | 1.ª ed. · MindShare / Addison-Wesley · 2003 | No | 12 | ☐ |
| O16 | *The Art of Computer Programming, Vol. 1: Fundamental Algorithms* (§2.5) | Donald E. Knuth | 3.ª ed. · Addison-Wesley · 1997 | No | 02, 04 | ☐ |

**Rust**

| # | Título | Autores | Edición · Editorial · Año | Gratis | Lecciones | Estado |
|---|---|---|---|---|---|---|
| O17 | *Rust for Rustaceans: Idiomatic Programming for Experienced Developers* | Jon Gjengset | 1.ª ed. · No Starch Press · 2021 | No | General | ☐ |
| O18 | *The Rustonomicon* | The Rust Project Developers | Edición en línea · `doc.rust-lang.org/nomicon` | Sí | 04, 07, 08 | ☐ |
| O19 | *The Embedonomicon* | Rust Embedded Working Group | Edición en línea · `docs.rust-embedded.org/embedonomicon` | Sí | 00, 01, 09 | ☐ |

**Concurrencia**

| # | Título | Autores | Edición · Editorial · Año | Gratis | Lecciones | Estado |
|---|---|---|---|---|---|---|
| O20 | *The Art of Multiprocessor Programming* | Maurice Herlihy, Nir Shavit, Victor Luchangco, Michael Spear | 2.ª ed. · Morgan Kaufmann · 2020 | No | 08, 10 | ☐ |

**Almacenamiento**

| # | Título | Autores | Edición · Editorial · Año | Gratis | Lecciones | Estado |
|---|---|---|---|---|---|---|
| O21 | *Practical File System Design with the Be File System* | Dominic Giampaolo | 1.ª ed. · Morgan Kaufmann · 1999 | Sí (PDF del autor) | 13 | ☐ |

**Redes**

| # | Título | Autores | Edición · Editorial · Año | Gratis | Lecciones | Estado |
|---|---|---|---|---|---|---|
| O22 | *TCP/IP Illustrated, Volume 2: The Implementation* | Gary R. Wright, W. Richard Stevens | 1.ª ed. · Addison-Wesley · 1995 | No | 14 | ☐ |
| O23 | *UNIX Network Programming, Volume 1: The Sockets Networking API* | W. Richard Stevens, Bill Fenner, Andrew M. Rudoff | 3.ª ed. · Addison-Wesley · 2003 | No | 14 | ☐ |

**Rendimiento**

| # | Título | Autores | Edición · Editorial · Año | Gratis | Lecciones | Estado |
|---|---|---|---|---|---|---|
| O24 | *Systems Performance: Enterprise and the Cloud* | Brendan Gregg | 2.ª ed. · Addison-Wesley · 2020 | No | 15 | ☐ |
