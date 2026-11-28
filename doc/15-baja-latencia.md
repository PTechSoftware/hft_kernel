# 15 — Rendimiento y baja latencia (opcional)

## Objetivo

Medir y afinar el kernel una vez que funciona. **No forma parte del camino hacia
un sistema de uso general**: las etapas 01 a 14 lo completan. Este documento
queda como referencia por si más adelante querés dedicar algunos núcleos a
cargas sensibles a la latencia (red de alto rendimiento, tiempo real), que es lo
que en Linux se logra con `isolcpus` y `nohz_full`.

Varias de las técnicas van en contra de lo que conviene para uso general (por
ejemplo, sondear en lugar de dormir gasta un núcleo entero), así que se aplican
de forma selectiva y nunca como comportamiento por defecto. Lo que sí vale
siempre es la primera parte: medir antes de optimizar.

En este dominio importa menos el promedio que la cola de la distribución: el
percentil 99,9 y el peor caso.

## Principio general

La latencia mínima de un camino de código la fija el hardware. Lo que agrega el
software es **variabilidad** (*jitter*), y viene de que algo interrumpe o demora
al camino crítico. El trabajo consiste en encontrar cada fuente y eliminarla:

| Fuente de variabilidad | Remedio |
|---|---|
| Interrupciones (timer, dispositivos) | Polling; núcleos sin interrupciones |
| Cambios de contexto y scheduler | Una tarea fija por núcleo, sin preempción |
| Cambios de privilegio (syscalls) | Aplicación en ring 0 (unikernel) |
| Fallos de TLB | Páginas de 2 MiB o 1 GiB |
| Fallos de caché | Datos compactos y alineados; precalentamiento |
| Asignación de memoria | Todo preasignado; pools de tamaño fijo |
| Locks y contención | Datos por núcleo; colas SPSC sin locks |
| Copias de datos | Camino sin copias (*zero-copy*) |
| Estados de energía del CPU | Deshabilitar estados C y cambios de frecuencia |
| Firmware (SMI) | Configuración del BIOS; se detectan, no se evitan desde el kernel |
| Page faults | Todo mapeado y tocado al arrancar |

## Pasos

### 1. Medir antes de cambiar nada

- **Histogramas de latencia**: registrar tiempos con `rdtsc` en un histograma de
  cubetas logarítmicas (al estilo HdrHistogram), sin asignar memoria. Informar
  mínimo, mediana, p99, p99,9 y máximo.
- **Qué medir**: tiempo desde que el paquete está en el anillo de recepción
  hasta que la respuesta está en el de transmisión (*tick-to-trade* interno).
- **Detector de interrupciones invisibles**: un bucle que lee el TSC sin parar y
  registra los saltos mayores a un umbral. Lo que aparezca es tiempo robado por
  interrupciones, por el firmware (SMI) o por el hipervisor.
- **Medir en hardware real**. En una máquina virtual, el hipervisor y el sistema
  anfitrión dominan la variabilidad. QEMU sirve para verificar que el código es
  correcto, no para conclusiones de rendimiento.

### 2. Aislar núcleos

- Clasificar los núcleos: de servicio (interrupciones, consola, tareas
  generales) y aislados (una única tarea cada uno).
- En los aislados: sin tick de timer, sin balanceo de carga, sin interrupciones
  de dispositivos (afinidad de MSI-X hacia los de servicio), sin IPI salvo las
  indispensables.
- La tarea aislada corre en un bucle de sondeo que nunca cede el CPU.
- Cuidar los hilos hermanos de *hyperthreading*: comparten recursos físicos del
  núcleo. Dejar ocioso al hermano, o deshabilitarlo.

### 3. Camino de red por polling y sin copias

- Driver en modo polling, con las interrupciones de la placa deshabilitadas.
- Los buffers de paquetes salen de un pool preasignado sobre páginas grandes; la
  aplicación procesa el paquete en el mismo buffer donde lo dejó la placa y
  devuelve el buffer al pool.
- Procesamiento por lotes pequeños, y *prefetch* del paquete siguiente.
- Una cola de recepción por núcleo (RSS, o filtros de flujo por hardware) para
  que cada conexión caiga siempre en el mismo núcleo.
- Stack especializado: si la aplicación usa unas pocas conexiones conocidas,
  hay un camino rápido que asume el caso común (segmento en orden, sin opciones
  inesperadas) y deriva todo lo demás al camino general.
- Cabeceras de respuesta precalculadas: solo se completan los campos variables.

### 4. Memoria

- Páginas de 2 MiB para el kernel, el heap y los pools; de 1 GiB para el mapeo
  de memoria física.
- Estructuras del camino crítico alineadas a 64 bytes, y sin *false sharing*.
- Separar físicamente los datos "calientes" (leídos en cada paquete) de los "fríos".
- En máquinas con varios zócalos (NUMA): la memoria de cada tarea se toma del
  mismo nodo que su núcleo y que su placa de red. La topología viene en las
  tablas ACPI `SRAT` y `SLIT`.

### 5. Control del procesador

- Deshabilitar los estados C profundos: el núcleo aislado nunca ejecuta `hlt` ni
  `mwait`. Salir de un estado de bajo consumo cuesta decenas de microsegundos.
- Fijar la frecuencia: deshabilitar el escalado, y decidir sobre el modo turbo
  (da más velocidad, pero con variaciones).
- Evitar instrucciones AVX-512 en el camino crítico si provocan reducción de
  frecuencia en el modelo de CPU usado.
- Varias de estas opciones solo se controlan desde la configuración del firmware.

### 6. Reloj y marcas de tiempo

- TSC invariante como único reloj en el camino crítico.
- Marcas de tiempo por hardware en la placa de red, en recepción y transmisión.
- Sincronización con PTP (IEEE 1588) si hace falta correlacionar con relojes
  externos.

### 7. Placas de red reales

virtio no existe fuera de las máquinas virtuales. Para hardware real hay que
escribir un driver para una familia concreta: las Intel (`igb`, `ixgbe`, `i40e`,
`ice`) tienen documentación pública detallada y son el punto de partida
habitual. El código de los drivers de DPDK y el proyecto académico `ixy` son
buenas referencias de drivers en modo polling.

### 8. Observabilidad sin perturbar

- Registro de eventos en un buffer circular por núcleo, en binario y sin
  formatear; otro núcleo lo vuelca. Nunca imprimir desde el camino crítico.
- Contadores por núcleo, leídos desde afuera.
- Contadores de rendimiento del procesador (PMU) para fallos de caché, de TLB y
  de predicción de saltos.

## Cómo probarlo

- El detector de saltos de TSC en un núcleo aislado no registra nada durante
  minutos, salvo lo atribuible al firmware.
- El histograma del eco UDP muestra p99,9 cercano a la mediana.
- Cada optimización se valida comparando histogramas antes y después, con la
  misma carga. Si no se ve en el histograma, no se integra.

## Errores típicos

- Optimizar el promedio y empeorar la cola.
- Medir bajo emulación y sacar conclusiones.
- Tiempos que solo valen con la caché caliente: medir también el primer paquete
  después de un período de inactividad.
- Incluir el costo de medir dentro de lo medido: `rdtscp` y las instrucciones de
  serialización tienen un costo propio.

## Listo cuando

Esta etapa no termina; es un ciclo de medir, identificar la mayor fuente de
variabilidad, eliminarla y volver a medir.
