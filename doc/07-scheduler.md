# 07 — Tareas y scheduler

> **Prerrequisitos:** lecciones [04](04-heap.md) (heap, para pilas y colas) y [06](06-tiempo.md) (timer, para la preempción); conviene repasar la convención de llamadas en [00-fundamentos.md](00-fundamentos.md) · **Archivos que vas a tocar:** [execution/mod.rs](../src/execution/mod.rs), [idt.rs](../src/processor/idt.rs), [shell.rs](../src/shell.rs), [main.rs](../src/main.rs) · **Dificultad:** ★★★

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
estructurar el código ya con esta forma para que la lección [10](10-smp.md) no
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
   guarda debajo, usando la API de la lección [03](03-paginacion.md)) y un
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
   10 ms, usando el reloj de la lección [06](06-tiempo.md)), envía EOI y, si
   corresponde y `preempt_count == 0`, llama a `schedule()`. Agregá
   `preempt_disable()` / `preempt_enable()`; este último, si el contador llega a
   cero y había `need_resched`, replanifica.

7. **Bloqueo y despertar**: `block_current()` marca la actual `Blocked` y
   cambia a otra sin ponerla en la cola; `wake(task)` la pasa a `Ready` y la
   encola. Sobre esto se construyen `sleep` (con la cola de timers), las colas de
   espera y los mutex que duermen ([08](08-sincronizacion.md)).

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

10. **Reemplazar el bucle de la shell**: que [shell.rs](../src/shell.rs) sea una
    tarea que se bloquea esperando teclas (el handler de teclado la despierta),
    en lugar de hacer `hlt` y sondear. Agregar el comando `ps` con id, nombre,
    estado y tiempo de CPU consumido.

### Sobre el punto flotante

El target [x86_64-hft.json](../x86_64-hft.json) deshabilita SSE y usa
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

Bibliografía general del curso: [recursos.md](recursos.md).
