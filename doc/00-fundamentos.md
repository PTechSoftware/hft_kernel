# 00 — Fundamentos: qué hace el kernel que ya tenés

> **Prerrequisitos:** Rust intermedio (traits, `unsafe`, macros), nociones de C o
> ensamblador · **Archivos que vas a leer:** [main.rs](../src/main.rs),
> [gdt.rs](../src/processor/gdt.rs), [idt.rs](../src/processor/idt.rs),
> [vga.rs](../src/drivers/vga_drivers/vga.rs), [shell.rs](../src/shell.rs),
> [x86_64-hft.json](../x86_64-hft.json) · **Dificultad:** ★☆☆

Esta lección no agrega código. Explica con detalle lo que el kernel **ya hace**,
porque cada etapa siguiente se apoya en eso. Si alguna vez algo de la GDT, la IDT
o el PIC "funciona pero no sabés por qué", volvé acá.

## Objetivos de aprendizaje

Al terminar vas a poder:

- Contar qué pasa desde que la máquina se enciende hasta que se ejecuta `_start`.
- Justificar cada campo del target [x86_64-hft.json](../x86_64-hft.json).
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
[.cargo/config.toml](../.cargo/config.toml).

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
- `build-std` (en [.cargo/config.toml](../.cargo/config.toml)) recompila `core`
  y `compiler_builtins` para el target propio, que no viene precompilado.
  `compiler-builtins-mem` aporta `memcpy`, `memset`, `memmove` y `memcmp`, que el
  compilador llama implícitamente y que normalmente vendrían de la libc.

El target [x86_64-hft.json](../x86_64-hft.json), campo por campo:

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

La GDT que arma [gdt.rs](../src/processor/gdt.rs) queda así:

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
`#VC` (29), `#SX` (30). Por eso en [idt.rs](../src/processor/idt.rs) esos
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

**La carrera del `hlt`.** En [shell.rs](../src/shell.rs):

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
   `run-args` en [Cargo.toml](../Cargo.toml), en lugar de `-serial stdio`) y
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
