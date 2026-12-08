# 10 — Multiprocesador (SMP)

> **Prerrequisitos:** lecciones 05 (APIC), 06 (tiempo), 07 (scheduler), 08 (sincronización); idealmente 09 (arranque moderno) · **Archivos que vas a tocar:** [gdt.rs](../src/processor/gdt.rs), [idt.rs](../src/processor/idt.rs), `src/execution/`, un módulo nuevo `src/smp/` · **Dificultad:** ★★★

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

2. **GDT, TSS y pilas de interrupción por núcleo.** Hoy [gdt.rs](../src/processor/gdt.rs) tiene una única GDT y un único TSS en `lazy_static`. Convertilo en una función `init_for_cpu(id)` que reserve (con el heap de la lección 04) una GDT, un TSS y una pila de double fault **con página de guarda** por núcleo, y que los guarde en `PerCpu`. Una GDT tiene que vivir para siempre (`'static`): usá `Box::leak`.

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

Ver también [recursos.md](recursos.md) y, para el repaso de modos del procesador, [00-fundamentos.md](00-fundamentos.md).
