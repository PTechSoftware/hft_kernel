# 07 — Tareas y scheduler

## Objetivo

Que el kernel ejecute varias cosas "a la vez": crear hilos de kernel, cambiar de
uno a otro y decidir cuál corre. Es lo que va en
[execution/mod.rs](../src/execution/mod.rs).

## Conceptos

- **Tarea (hilo)**: un flujo de ejecución con su propia pila y su propio conjunto
  de registros. Los hilos de kernel comparten el espacio de direcciones.
- **Cambio de contexto**: guardar los registros de la tarea que sale, cargar los
  de la que entra. En la práctica se reduce a guardar los registros
  *callee-saved* en la pila, intercambiar el puntero de pila (`rsp`) y retornar:
  el `ret` vuelve a donde la otra tarea había llamado al cambio.
- **Estados**: lista (*ready*), corriendo, bloqueada (esperando algo), terminada.
- **Cooperativo vs. preemptivo**: en el primero la tarea cede el CPU
  voluntariamente (`yield`); en el segundo el timer se lo quita.
- **Política**: a quién le toca. Round-robin, prioridades fijas, colas
  multinivel, *fair* (CFS), por plazos (EDF).
- **Alternativa: `async`/`await`**: multitarea cooperativa donde el compilador
  genera máquinas de estado en lugar de usar una pila por tarea. La serie
  *Writing an OS in Rust* toma ese camino. Es una opción válida para E/S, pero no
  reemplaza entender el cambio de contexto, que hace falta para preempción, SMP
  y modo usuario. Se pueden tener las dos cosas: un executor async corriendo
  dentro de un hilo de kernel.

## Pasos

1. **Estructura `Task`**: identificador, estado, puntero de pila guardado, la
   pila (un bloque del heap o, mejor, páginas mapeadas con página de guarda),
   nombre para depurar.

2. **Cambio de contexto** en ensamblador, con una función `naked`:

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

   Solo se guardan los registros que la convención de llamada obliga a
   preservar; el compilador ya se ocupó del resto antes de llamar.

3. **Pila inicial de una tarea nueva**: armarla a mano para que el primer
   `switch` hacia ella "retorne" a una función de entrada: seis ceros para los
   registros y la dirección de un trampolín que habilita interrupciones, llama a
   la función de la tarea y, cuando esta termina, llama a `exit`.

4. **Scheduler cooperativo**: una cola de tareas listas (`VecDeque`) y
   `yield_now()`, que pone la actual al final y cambia a la primera. Probarlo
   con dos tareas que imprimen alternadamente.

5. **Tarea idle**: una por CPU, que ejecuta `hlt` en bucle. Corre cuando no hay
   nada más. Así el scheduler nunca se queda sin candidato.

6. **Preempción**: el handler del timer llama al scheduler. Puntos delicados:
   - Enviar el EOI **antes** de cambiar de contexto, o la tarea nueva nunca
     recibe otro tick.
   - Definir un *quantum* (por ejemplo 10 ms) con el timer de la etapa 06.
   - Un contador de "preempción deshabilitada" para las secciones críticas.

7. **Bloqueo y despertar**: `block_current()` saca la tarea de la cola de listas;
   `wake(task)` la devuelve. Sobre esto se construyen `sleep` (con la cola de
   timers), las colas de espera y los mutex que duermen (etapa 08).

8. **Terminación**: una tarea no puede liberar su propia pila mientras la está
   usando. Marcarla como terminada y que otra (la idle, o una tarea "reaper")
   libere sus recursos. `join` para esperar a que termine.

9. **Políticas**: empezar con round-robin; después prioridades fijas. Para uso
   general el objetivo es que las tareas interactivas respondan rápido sin
   dejar sin CPU a las de cómputo. Las dos soluciones clásicas son la cola
   multinivel con realimentación (MLFQ), que baja la prioridad de las tareas
   que agotan su quantum, y el reparto equitativo por tiempo virtual, como CFS
   y EEVDF en Linux. MLFQ es más simple de implementar primero.

10. **Reemplazar el bucle de la shell**: que [shell.rs](../src/shell.rs) sea una
    tarea que se bloquea esperando teclas, en lugar de hacer `hlt` y sondear. Agregar
    el comando `ps`.

## Sobre el punto flotante

El target [x86_64-hft.json](../x86_64-hft.json) deshabilita SSE y usa
*soft-float*, de modo que el kernel no toca registros vectoriales y el cambio de
contexto no necesita guardarlos. Si más adelante habilitás SSE o AVX (para la
aplicación, o para modo usuario), cada tarea necesita un área `fxsave`/`xsave` y
el cambio de contexto se vuelve más caro.

## Cómo probarlo

- Dos tareas que imprimen `A` y `B`: con `yield` se alternan; sin `yield` y con
  preempción también.
- Mil tareas que incrementan un contador atómico y terminan: el total es correcto
  y la memoria libre vuelve al valor inicial (detecta fugas de pilas).
- Una tarea en bucle infinito sin `yield` no congela la shell.
- `sleep(100 ms)` en una tarea no frena a las demás.

## Errores típicos

- Cambiar de contexto con un spinlock tomado: la tarea siguiente intenta tomarlo
  y se cuelga. Regla: soltar los locks del scheduler de forma controlada
  alrededor del cambio, y nunca dormir con un spinlock.
- Pila desalineada: la ABI exige `rsp` alineado a 16 bytes antes de un `call`.
  Los síntomas aparecen lejos de la causa.
- Pilas demasiado chicas: el modo debug de Rust usa mucha pila. Empezar con
  64 KiB y página de guarda.
- Interrupciones deshabilitadas en la tarea nueva porque nació dentro del handler
  del timer y nadie las rehabilitó.

## Listo cuando

- [ ] Se pueden crear, bloquear, despertar y terminar hilos de kernel.
- [ ] La preempción por timer funciona.
- [ ] La shell es una tarea más y `ps` lista las tareas.
