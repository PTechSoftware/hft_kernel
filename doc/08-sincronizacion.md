# 08 — Sincronización

## Objetivo

Tener las primitivas correctas para compartir datos entre tareas, entre tareas e
interrupciones y, en la etapa 10, entre núcleos. Hasta ahora alcanzó con
`spin::Mutex` y deshabilitar interrupciones a mano; con preempción eso deja de
ser suficiente.

## Conceptos

- **Condición de carrera**: el resultado depende del orden en que se intercalan
  dos ejecuciones.
- **Tres contextos** que pueden competir por un dato: otra tarea en el mismo
  núcleo (por preempción), un handler de interrupción, y otro núcleo.
- **Spinlock**: espera activa. Correcto solo si la sección crítica es corta y
  quien tiene el lock no puede ser desalojado ni interrumpido por alguien que lo
  quiera.
- **Mutex que duerme**: si está tomado, la tarea se bloquea y cede el CPU.
  Apropiado para secciones largas. No se puede usar desde un handler.
- **Inversión de prioridades**: una tarea de alta prioridad espera un lock que
  tiene una de baja, que a su vez no corre porque hay una de prioridad media.
- **Estructuras sin locks** (*lock-free*): se coordinan con operaciones atómicas.
  La más útil en este proyecto es la cola de un productor y un consumidor (SPSC).
- **Orden de memoria**: `Relaxed`, `Acquire`, `Release`, `SeqCst`. En x86 casi
  todo "anda" con `Relaxed` por el modelo de memoria fuerte del procesador, lo que
  esconde errores que el compilador sí puede explotar. Conviene usar el orden correcto.

## Qué primitiva usar en cada caso

| Quiénes comparten el dato | Primitiva |
|---|---|
| Un contador o una bandera | `AtomicU64`, `AtomicBool` |
| Tareas, sección corta | Spinlock que deshabilita preempción |
| Tareas e interrupciones | Spinlock que deshabilita interrupciones (*irqsave*) |
| Tareas, sección larga o que bloquea | Mutex que duerme |
| Un productor y un consumidor (IRQ → tarea, tarea → tarea) | Cola SPSC sin locks |
| Muchos lectores, escrituras raras | `RwLock`, seqlock o RCU |
| Datos de un solo núcleo | Variable por CPU, sin lock |

## Pasos

1. **`IrqSpinLock`**: un spinlock propio cuyo `lock()` guarda el estado de las
   interrupciones, las deshabilita y toma el lock; al soltar el *guard* restaura
   el estado anterior. Reemplaza todos los `without_interrupts(|| X.lock())`
   dispersos en [shell.rs](../src/shell.rs) y en los drivers. Restaurar el estado
   anterior (y no habilitar sin más) es importante: el lock puede tomarse con las
   interrupciones ya deshabilitadas.

2. **Spinlock con preempción deshabilitada**: `lock()` incrementa el contador de
   preempción de la etapa 07 y `unlock()` lo decrementa.

3. **Cola de espera** (`WaitQueue`): lista de tareas bloqueadas, con `wait()` y
   `wake_one()` / `wake_all()`. El detalle difícil es el *despertar perdido*: si
   la condición cambia entre que la tarea la revisa y se bloquea, duerme para
   siempre. Solución: revisar la condición con el lock de la cola tomado.

4. **Mutex que duerme**, semáforo y variable de condición, construidos sobre la
   cola de espera.

5. **Cola SPSC sin locks**: buffer circular de tamaño potencia de dos, con un
   índice de escritura y uno de lectura atómicos, cada uno en su propia línea de
   caché (alineación a 64 bytes) para evitar *false sharing*. Reemplaza al
   `ShellBuffer` del teclado y será la base de las colas de paquetes de red.

6. **Canales**: `send`/`recv` entre tareas, combinando una cola y una cola de espera.

7. **Detección de errores en debug**: registrar qué tarea tiene cada lock,
   abortar con un mensaje claro si una tarea toma dos veces el mismo, y si
   alguien intenta dormir con un spinlock tomado o desde un handler.

## Cómo probarlo

- N tareas que incrementan un contador protegido un millón de veces cada una: el
  resultado es exacto con el lock y falla sin él (verificar que el test detecta
  el error cuando el lock se quita).
- Productor y consumidor sobre la cola SPSC transfiriendo una secuencia numerada:
  sin pérdidas ni repetidos.
- Los mismos tests de nuevo después de la etapa 10, con varios núcleos. Muchos
  errores de concurrencia son invisibles con un solo CPU.

## Errores típicos

- Tomar dos locks en distinto orden en dos lugares del código: deadlock. Definir
  y documentar un orden global de adquisición.
- Mantener un spinlock mientras se llama a algo que puede bloquear o asignar memoria.
- Usar `lazy_static` + `spin::Mutex` para datos que toca un handler sin
  deshabilitar interrupciones.
- Creer que una estructura sin locks es automáticamente más rápida: bajo poca
  contención, un spinlock bien usado suele rendir igual y es mucho más fácil de
  verificar.

## Listo cuando

- [ ] Existen `IrqSpinLock`, mutex que duerme, cola de espera y cola SPSC.
- [ ] El buffer de teclado usa la cola SPSC.
- [ ] Hay un orden de locks documentado.
