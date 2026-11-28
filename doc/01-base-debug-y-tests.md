# 01 — Base: puerto serie, logging, tests y correcciones

## Objetivo

Poder depurar con comodidad antes de tocar memoria: salida por puerto serie hacia
la terminal del host, un panic que no se pierda, tests automáticos que corren en
QEMU, y corregir algunos problemas del código actual que más adelante causan
cuelgues difíciles de diagnosticar.

## Conceptos

- **Puerto serie (UART 16550)**: dispositivo en el puerto de E/S `0x3F8` (COM1).
  QEMU lo redirige a tu terminal con `-serial stdio`, que ya está configurado en
  [Cargo.toml](../Cargo.toml). A diferencia de VGA, el texto no se pierde al hacer
  scroll y se puede guardar en un archivo.
- **Deadlock con interrupciones**: si el código normal tiene tomado un spinlock y
  llega una interrupción cuyo handler pide el mismo lock, el handler espera para
  siempre, porque el dueño del lock no vuelve a ejecutar hasta que el handler
  termine.
- **Fault vs. trap**: en un *fault* (page fault, GPF, división por cero) el CPU
  guarda la dirección de la instrucción que falló, y al volver del handler la
  reintenta. Si el handler solo imprime y retorna, falla de nuevo, indefinidamente.

## Pasos

### 1. Punto de entrada con `BootInfo`

Hoy [main.rs](../src/main.rs) define `_start` a mano. Funciona, pero descarta la
estructura `BootInfo` que el bootloader pasa como argumento, y ahí viene el mapa
de memoria que necesita la etapa 02. Cambiarlo por:

```rust
use bootloader::{entry_point, BootInfo};

entry_point!(kernel_main);

fn kernel_main(boot_info: &'static BootInfo) -> ! { /* ... */ }
```

La macro además verifica la firma en tiempo de compilación.

### 2. Driver serie y macros `serial_print!` / `serial_println!`

Crear `src/drivers/serial.rs` con un `SerialPort` de `uart_16550` en `0x3F8`
detrás de un `Mutex`, igual que el `WRITER` de VGA. Hacer que el panic handler
escriba también por serie.

### 3. Corregir el deadlock de `print!`

`_print` en [vga.rs](../src/drivers/vga_drivers/vga.rs) toma `WRITER.lock()` con
las interrupciones habilitadas. Si entra una interrupción cuyo handler imprime
mientras la shell está imprimiendo, el kernel se cuelga. La solución es envolver
la escritura:

```rust
x86_64::instructions::interrupts::without_interrupts(|| {
    WRITER.lock().write_fmt(args).unwrap();
});
```

Lo mismo para el driver serie.

### 4. Corregir los handlers de excepciones

En [idt.rs](../src/processor/idt.rs):

- Los handlers de *faults* (divide error, invalid opcode, GPF, segment not
  present, stack segment, etc.) imprimen y retornan, lo que produce un bucle
  infinito de la misma excepción. Mientras no haya procesos que matar, deben
  terminar en `panic!`. Solo `breakpoint` (y `debug`/`overflow`, que son traps)
  pueden retornar.
- `page_fault_handler` y el panic handler usan `loop {}`, que deja el CPU al
  100%. Usar un bucle con `hlt`.
- `default_interrupt_handler` no envía EOI. No hace falta arreglarlo ahora: se
  resuelve en la etapa 05 con el vector espurio del APIC.

### 5. Tests en QEMU

- Agregar `#![feature(custom_test_frameworks)]`, un `test_runner` propio y
  `#![reexport_test_harness_main = "test_main"]`.
- Para que QEMU termine solo: dispositivo `isa-debug-exit`. Escribir un valor en
  el puerto `0xf4` cierra QEMU con código `(valor << 1) | 1`.
- En `Cargo.toml`:

```toml
[package.metadata.bootimage]
test-args = ["-device", "isa-debug-exit,iobase=0xf4,iosize=0x04",
             "-serial", "stdio", "-display", "none"]
test-success-exit-code = 33   # (0x10 << 1) | 1
test-timeout = 60
```

- Para tests de integración (carpeta `tests/`) hay que partir el crate en
  `lib.rs` + `main.rs`, de modo que los tests puedan importar el kernel.

### 6. Logging con niveles

Un `log!(nivel, ...)` simple con prefijo (`[INFO]`, `[WARN]`, `[ERR]`) que salga
por serie. Más adelante le vas a agregar timestamp (etapa 06) y número de CPU
(etapa 10).

### 7. Mejorar la shell (opcional)

Parser que separe comando y argumentos sobre el buffer, backspace que borre en
pantalla, y una tabla de comandos. Conviene tenerla porque es la forma más rápida
de probar a mano cada etapa nueva (`mem`, `ps`, `ping`, etc.). Con heap (etapa 04)
se simplifica mucho.

### 8. Depuración con GDB

QEMU con `-s -S` espera una conexión de GDB en el puerto 1234. Cargar los
símbolos del binario en `target/x86_64-hft/debug/kernel_ptechos`. Otras opciones
útiles de QEMU: `-d int,cpu_reset` (traza cada interrupción y cada reinicio) y
`-no-reboot` (se detiene en un triple fault en vez de reiniciar en bucle).

## Cómo probarlo

- `cargo run` muestra los logs en la terminal del host.
- `cargo test` abre QEMU sin ventana, corre los tests y termina con código 0.
- Un test que ejecuta `int3` y continúa; otro que provoca un desbordamiento de
  pila y verifica que entra al handler de double fault.
- Mantener una tecla apretada mientras el kernel imprime en bucle: no debe colgarse.

## Errores típicos

- Triple fault (QEMU reinicia en bucle): casi siempre es una excepción sin
  handler válido o con la pila rota. `-d int -no-reboot` muestra cuál fue.
- Los tests se cuelgan en vez de fallar: falta `test-timeout` o el panic handler
  de test no llama a la salida de QEMU.

## Listo cuando

- [ ] `kernel_main` recibe `BootInfo`.
- [ ] Hay salida serie y el panic se ve en la terminal del host.
- [ ] `cargo test` corre al menos tres tests y sale solo.
- [ ] `print!` es seguro frente a interrupciones.
- [ ] Ningún fault retorna en silencio.
