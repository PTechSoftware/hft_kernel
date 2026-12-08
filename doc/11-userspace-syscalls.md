# 11 — Modo usuario y syscalls

> **Prerrequisitos:** lecciones 03 (paginación), 04 (heap), 07 (scheduler), 08 (sincronización); 10 si ya tenés SMP · **Archivos que vas a tocar:** [gdt.rs](../src/processor/gdt.rs), [idt.rs](../src/processor/idt.rs), `src/memory/`, `src/execution/`, módulos nuevos `src/syscall/` y `src/process/`, un crate nuevo para la biblioteca de usuario · **Dificultad:** ★★★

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

[gdt.rs](../src/processor/gdt.rs) agrega las entradas en este orden, que es exactamente el que exige `sysret`:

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

1. **Verificar la GDT.** No cambies el orden de [gdt.rs](../src/processor/gdt.rs): `sysret` exige datos de usuario inmediatamente antes que código de usuario. Imprimí los selectores al arrancar y compará con la tabla de la teoría.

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

Ver también [recursos.md](recursos.md) y el repaso de modos y privilegios en [00-fundamentos.md](00-fundamentos.md).
