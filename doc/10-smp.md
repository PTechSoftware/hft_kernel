# 10 — Multiprocesador (SMP)

## Objetivo

Usar todos los núcleos: arrancarlos, darle a cada uno su propio estado, y que el
scheduler reparta tareas entre ellos.

## Conceptos

- **BSP y AP**: el núcleo que arranca el sistema es el *bootstrap processor*; los
  demás son *application processors* y quedan detenidos hasta que el BSP los despierta.
- **Secuencia INIT–SIPI–SIPI**: el BSP envía por su LAPIC una interrupción INIT
  y dos de arranque (SIPI) al AP, indicando una página por debajo de 1 MiB donde
  empezar a ejecutar. El AP arranca en modo real de 16 bits, y un *trampolín*
  lo lleva a modo protegido y luego a modo largo.
- **Estado por CPU**: cada núcleo necesita su propia GDT y TSS (por las pilas de
  interrupción), su propio LAPIC habilitado, su tarea actual, su tarea idle y su
  cola de tareas. Se accede mediante el registro de segmento `GS`, cuya base se
  fija con el MSR `IA32_GS_BASE` (`0xC000_0101`).
- **IPI**: interrupción que un núcleo le envía a otro. Usos: pedirle que
  replanifique, que invalide su TLB, o que se detenga (en un panic).
- **TLB shootdown**: al desmapear una página, los demás núcleos pueden tenerla
  en su TLB. Hay que avisarles con una IPI y esperar la confirmación.

## Pasos

1. **Estructura por CPU**: `PerCpu { id, apic_id, tarea_actual, tarea_idle,
   cola, contador_de_preempción, ... }`, una por núcleo, alineada a línea de
   caché. Función `this_cpu()` que la obtiene por `GS`. Hacerlo primero con un
   solo núcleo y migrar las variables globales del scheduler a esta estructura.

2. **GDT, TSS y pilas de interrupción por núcleo**. Hoy
   [gdt.rs](../src/processor/gdt.rs) tiene una única GDT y un único TSS
   estáticos; hay que crearlos dinámicamente, uno por CPU. La IDT puede ser
   compartida.

3. **Arrancar los AP**.
   - Con Limine (etapa 09): la respuesta de multiprocesador trae una entrada por
     núcleo; escribir en ella la dirección de la función de entrada y el núcleo
     salta ahí, en modo largo y con pila propia.
   - A mano: copiar el trampolín a un frame bajo, pasarle `CR3`, la pila y la
     dirección de entrada, y enviar INIT–SIPI–SIPI con las esperas
     correspondientes (10 ms y 200 µs).

4. **Inicialización del AP**: cargar su GDT, TSS y la IDT, fijar `GS`, habilitar
   su LAPIC y su timer, verificar que su TSC está sincronizado con el del BSP,
   marcarse como activo y entrar en su tarea idle.

5. **Revisar todos los locks**. Con un solo núcleo, deshabilitar interrupciones
   equivalía a exclusión mutua; ya no. Cada dato global necesita un lock real o
   pasar a ser por CPU. Volver a correr los tests de la etapa 08.

6. **Scheduler multinúcleo**: una cola por CPU (menos contención y mejor uso de
   caché que una cola global). Agregar:
   - **Afinidad**: máscara de núcleos permitidos por tarea.
   - **IPI de replanificación**: para despertar una tarea en otro núcleo.
   - **Balanceo** (*work stealing*): un núcleo ocioso roba tareas de otro.

7. **TLB shootdown**: IPI con la dirección a invalidar. Con un solo espacio de
   direcciones y pocas operaciones de desmapeo, una implementación simple que
   avisa a todos los núcleos es suficiente.

8. **Panic multinúcleo**: enviar una IPI (o NMI) para detener a los demás, y que
   solo un núcleo imprima.

9. **Consola**: prefijo `[cpuN]` en los logs y un lock para que las líneas de
   distintos núcleos no se mezclen.

## Cómo probarlo

- `qemu -smp 4`: el kernel informa cuatro núcleos activos.
- Una tarea fijada por núcleo imprimiendo su identificador de CPU.
- Los tests de contadores y colas de la etapa 08 con tareas en núcleos distintos.
- Tarea que hace `sleep` en un núcleo y es despertada desde otro.
- Repetir todo con `-smp 1`, `-smp 2` y `-smp 16`: los errores de concurrencia
  dependen de la cantidad de núcleos.

## Errores típicos

- Dos AP arrancando a la vez con la misma pila del trampolín. Arrancarlos de a
  uno, o darle a cada uno su pila.
- `this_cpu()` usado con preempción habilitada: la tarea migra a otro núcleo
  entre la lectura y el uso. Debe usarse con preempción deshabilitada.
- Estado que seguía siendo global sin querer: el `lazy_static` del teclado, el
  mapper de páginas, el asignador.
- Olvidar habilitar el LAPIC en el AP: el núcleo arranca pero no recibe timer ni IPI.
- *False sharing*: dos variables de núcleos distintos en la misma línea de caché.
  No rompe nada, pero degrada el rendimiento de forma difícil de ver.

## Listo cuando

- [ ] Todos los núcleos arrancan y corren su tarea idle.
- [ ] Las tareas se pueden fijar a un núcleo y despertar desde otro.
- [ ] Los tests de concurrencia pasan con varios núcleos.
