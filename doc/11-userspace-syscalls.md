# 11 — Modo usuario y syscalls

## Objetivo

Ejecutar programas en ring 3, aislados del kernel y entre sí, que piden servicios
mediante llamadas al sistema.

Es la etapa que convierte al kernel en un sistema de uso general: hasta acá todo
el código corre con privilegio total y un error en cualquier parte lo tira abajo.

## Conceptos

- **Anillos de privilegio**: el kernel corre en ring 0 y las aplicaciones en
  ring 3, donde no pueden ejecutar instrucciones privilegiadas ni acceder a
  páginas sin el flag `USER_ACCESSIBLE`.
- **Entrar a ring 3**: no hay una instrucción directa. Se arma en la pila un
  marco de interrupción (SS, RSP, RFLAGS, CS, RIP) con los selectores de usuario
  y se ejecuta `iretq`, o se usa `sysretq`.
- **Volver a ring 0**: por una interrupción, una excepción o una syscall. En los
  dos primeros casos el CPU cambia a la pila indicada en `TSS.rsp0`
  (`privilege_stack_table[0]`), que debe apuntar a la pila de kernel de la tarea
  actual y actualizarse en cada cambio de contexto.
- **`syscall` / `sysret`**: el mecanismo rápido. `syscall` guarda `RIP` en `RCX`
  y `RFLAGS` en `R11`, carga los selectores de kernel y salta a la dirección del
  MSR `LSTAR`. **No cambia de pila**: lo tiene que hacer el handler.
- **Espacio de direcciones**: cada proceso tiene su propia tabla de nivel 4. La
  mitad alta (kernel) es idéntica en todos; la mitad baja es propia.
- **ELF**: formato de los ejecutables. El cargador lee los *program headers* y
  mapea cada segmento `PT_LOAD` con sus permisos.

## Pasos

1. **Verificar la GDT**. El orden que ya tiene
   [gdt.rs](../src/processor/gdt.rs) es el correcto para `syscall`/`sysret`:
   código de kernel, datos de kernel, datos de usuario, código de usuario.
   `sysret` exige que el segmento de datos de usuario esté inmediatamente antes
   del de código de usuario. No cambiarlo.

2. **Primer salto a ring 3**: mapear una página con `USER_ACCESSIBLE`, copiar
   unas pocas instrucciones (un bucle infinito), mapear una pila de usuario, y
   entrar con `iretq`. Verificar que el timer sigue interrumpiendo, lo que prueba
   que `TSS.rsp0` está bien.

3. **Habilitar `syscall`**:
   - Bit `SCE` (bit 0) del MSR `EFER` (`0xC000_0080`).
   - `STAR` (`0xC000_0081`): selectores base de kernel y de usuario.
   - `LSTAR` (`0xC000_0082`): dirección del punto de entrada.
   - `SFMASK` (`0xC000_0084`): flags a limpiar al entrar; como mínimo el de
     interrupciones.

4. **Punto de entrada en ensamblador**: `swapgs` para obtener la estructura por
   CPU (etapa 10), guardar el `rsp` de usuario, cargar la pila de kernel,
   guardar registros, despachar según el número en `rax`, restaurar, `swapgs`,
   `sysretq`.

5. **Tabla de syscalls**, empezando por lo mínimo: `write` (a la consola),
   `exit`, `yield`, `sleep`. Definir la convención de argumentos (la de Linux es
   una buena referencia: `rdi`, `rsi`, `rdx`, `r10`, `r8`, `r9`).

6. **Validar los punteros de usuario**: toda dirección que llega por una syscall
   es no confiable. Comprobar que el rango está en la mitad baja y mapeado como
   usuario antes de leer o escribir. Habilitar SMEP y SMAP (bits 20 y 21 de
   `CR4`) para que el CPU impida que el kernel ejecute o acceda por error a
   memoria de usuario.

7. **Procesos**: una estructura `Process` con su tabla de páginas, sus hilos y
   sus recursos. El cambio de contexto entre tareas de procesos distintos
   recarga `CR3`.

8. **Cargador ELF**: programas enlazados estáticamente, embebidos en el kernel
   con `include_bytes!` hasta tener sistema de archivos (etapa 13). El crate
   `xmas-elf` o `goblin` resuelve el parseo.

9. **Excepciones en modo usuario**: un page fault o un GPF en ring 3 mata al
   proceso en lugar de hacer panic. Con esto, los handlers de la etapa 01 toman
   su forma definitiva.

10. **Ciclo de vida de procesos**: `spawn` (o `fork` + `exec`), `exit`, `wait`
    y el identificador de proceso. `fork` exige duplicar el espacio de
    direcciones; hacerlo bien implica *copy-on-write*, que se apoya en el
    handler de page fault. `spawn` (crear un proceso nuevo a partir de un
    ejecutable) es bastante más simple para empezar.

11. **Descriptores de archivo**: tabla por proceso que asocia un número con un
    objeto del kernel. Con solo la consola en los descriptores 0, 1 y 2 ya se
    pueden correr programas que leen y escriben texto; en la etapa 13 se
    conecta con el VFS.

12. **Memoria de usuario**: `brk` o `mmap` para que el proceso pida memoria, y
    asignación perezosa (mapear la página recién en el primer page fault).

13. **Biblioteca de usuario**: un crate `no_std` con los envoltorios de las
    syscalls, el punto de entrada `_start` y un asignador, para escribir
    programas en Rust contra tu kernel. La shell actual puede pasar a ser el
    primer programa de usuario.

14. **Después**: tuberías, señales, memoria compartida, hilos de usuario,
    usuarios y permisos. Cada uno es un tema en sí mismo.

## Cómo probarlo

- Un programa de usuario imprime por `write` y termina por `exit`.
- Un programa que ejecuta `cli` o `hlt` recibe un GPF y es terminado, sin
  afectar al kernel.
- Un programa que escribe en una dirección del kernel recibe un page fault.
- Una syscall con un puntero al kernel como argumento devuelve error.
- Dos procesos con la misma dirección virtual ven datos distintos.

## Errores típicos

- No actualizar `TSS.rsp0` al cambiar de tarea: la interrupción siguiente pisa la
  pila de otra tarea.
- `swapgs` desbalanceado: una interrupción que llega justo en la entrada de la
  syscall encuentra el `GS` equivocado. Los handlers deben decidir si hacer
  `swapgs` según el `CS` guardado.
- `sysret` con un `RCX` no canónico provoca un GPF en ring 0 con la pila de
  usuario: es una vulnerabilidad clásica. Validar la dirección de retorno o
  volver con `iretq` en ese caso.
- Páginas intermedias sin `USER_ACCESSIBLE`: el flag tiene que estar en los
  cuatro niveles.
- Código de usuario que usa SSE con el kernel compilado sin soporte: hay que
  habilitarlo en `CR0`/`CR4` y guardar el estado por tarea (ver etapa 07).

## Listo cuando

- [ ] Un ELF estático corre en ring 3 y usa syscalls.
- [ ] Un proceso que falla no afecta al kernel.
- [ ] Hay más de un proceso con espacios de direcciones separados.
- [ ] Un proceso puede lanzar a otro y esperar a que termine.
