# 08 — Sincronización

> **Prerrequisitos:** lección [07](07-scheduler.md) (tareas, bloqueo, preempción) · **Archivos que vas a tocar:** nuevo `src/sync/` (o dentro de [execution/](../src/execution/mod.rs)), [shell.rs](../src/shell.rs), [vga.rs](../src/drivers/vga_drivers/vga.rs), [idt.rs](../src/processor/idt.rs) · **Dificultad:** ★★★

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
(lección [10](10-smp.md)) deshabilitar interrupciones ya no da exclusión mutua.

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
   [shell.rs](../src/shell.rs), en [vga.rs](../src/drivers/vga_drivers/vga.rs) y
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
   [shell.rs](../src/shell.rs).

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

Bibliografía general del curso: [recursos.md](recursos.md).
