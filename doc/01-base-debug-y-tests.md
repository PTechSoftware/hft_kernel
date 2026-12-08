# 01 — Base: puerto serie, logging, tests y correcciones

> **Prerrequisitos:** lección [00](00-fundamentos.md) · **Archivos que vas a tocar:**
> [main.rs](../src/main.rs), [idt.rs](../src/processor/idt.rs),
> [vga.rs](../src/drivers/vga_drivers/vga.rs), `src/drivers/serial.rs` (nuevo),
> `src/lib.rs` (nuevo), [Cargo.toml](../Cargo.toml), `tests/` (nuevo) ·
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
   [idt.rs](../src/processor/idt.rs).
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

Las excepciones que usa hoy [idt.rs](../src/processor/idt.rs):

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
separada de la IST (ya configurada en [gdt.rs](../src/processor/gdt.rs)). En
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

En [vga.rs](../src/drivers/vga_drivers/vga.rs):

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

En [Cargo.toml](../Cargo.toml):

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
  (ver [README.md](../README.md)).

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
