# 15 — Rendimiento y baja latencia (opcional)

> **Prerrequisitos:** lecciones 03 (paginación), 05–06 (APIC, TSC), 07–08
> (scheduler, colas SPSC), 10 (SMP, datos por CPU), 12 y 14 (drivers y red) ·
> **Archivos que vas a tocar:** `src/perf/` (nuevo: `hist.rs`, `tsc_gap.rs`,
> `pmu.rs`), el scheduler, el driver de red y el mapa de memoria virtual ·
> **Dificultad:** ★★★

Esta lección **no forma parte del camino hacia un sistema de uso general**: las
lecciones 01 a 14 lo completan. Es una referencia para cuando quieras dedicar
algunos núcleos a cargas sensibles a la latencia (red de alto rendimiento,
tiempo real, trading), que es lo que en Linux se logra con `isolcpus` y
`nohz_full`. Varias técnicas van en contra de lo que conviene en uso general
(sondear en lugar de dormir gasta un núcleo entero), así que se aplican de forma
selectiva y nunca como comportamiento por defecto. Lo que sí vale siempre es la
primera parte: **medir antes de optimizar**.

## Objetivos de aprendizaje

Al terminar vas a poder:

- Medir latencias con el TSC de forma correcta (serialización, costo propio de
  la medición) y resumirlas en histogramas con percentiles, sin asignar memoria.
- Distinguir latencia de *jitter*, y explicar por qué en este dominio importan
  el p99,9 y el máximo más que el promedio.
- Encontrar fuentes de variabilidad (interrupciones, SMI, hipervisor, estados
  de energía, fallos de TLB y de caché) con instrumentos propios.
- Diseñar núcleos aislados con un bucle de sondeo, sin tick, sin interrupciones
  y sin IPI.
- Aplicar técnicas de memoria (páginas grandes, alineación, separación de datos
  calientes y fríos, NUMA) y verificarlas con contadores de hardware.

## Lectura previa

1. **Drepper, *What Every Programmer Should Know About Memory*** (2007),
   secciones 3 (cachés), 4 (memoria virtual y TLB) y 6 (qué pueden hacer los
   programadores). Todo lo que pase en el camino crítico es un problema de
   memoria antes que de instrucciones.
2. **Paoloni, *How to Benchmark Code Execution Times on Intel IA-32 and IA-64
   Instruction Set Architectures*** (Intel, 2010). El *white paper* que explica
   por qué `rdtsc` solo no alcanza y cómo serializar. Corto y directo.
3. **Gil Tene, *How NOT to Measure Latency*** (charla, varias ediciones desde
   2015). Percentiles, histogramas y el error de *coordinated omission*.
4. **Dean & Barroso, "The Tail at Scale"** (CACM, 2013). Por qué la cola de la
   distribución domina cuando un resultado depende de muchas operaciones.

## Teoría

### 1. Latencia, jitter y la cola

La latencia mínima de un camino de código la fija el hardware. Lo que agrega el
software es **variabilidad** (*jitter*): algo interrumpe o demora al camino
crítico de vez en cuando. Un sistema con mediana de 2 µs y p99,9 de 80 µs es,
para estas cargas, un sistema de 80 µs.

Por qué no sirve el promedio: si 999 de cada 1000 operaciones tardan 2 µs y una
tarda 10 ms, el promedio es ~12 µs, un número que **no le ocurre a ninguna
operación** y que esconde por completo el problema real. Reportá siempre:
mínimo, mediana (p50), p99, p99,9, p99,99 y máximo, con la cantidad de muestras
(un p99,99 con 10 000 muestras es una sola medición).

| Fuente de variabilidad | Magnitud típica | Remedio |
|---|---|---|
| Interrupciones (timer, dispositivos) | 1–10 µs cada una | Polling; núcleos sin interrupciones |
| Cambios de contexto y scheduler | µs, más el costo de caché fría | Una tarea fija por núcleo, sin preempción |
| Cambios de privilegio (syscalls) | cientos de ns, más con mitigaciones de Spectre/Meltdown | Aplicación en ring 0 (unikernel) o sin syscalls en el camino |
| Fallos de TLB | decenas a cientos de ciclos por recorrido | Páginas de 2 MiB o 1 GiB |
| Fallos de caché | ~100 ns a RAM; más en NUMA remoto | Datos compactos y alineados; precalentamiento |
| Asignación de memoria | variable, con locks | Todo preasignado; pools de tamaño fijo |
| Locks y contención | de ns a ms | Datos por núcleo; colas SPSC sin locks |
| Copias de datos | proporcional al tamaño | Camino sin copias (*zero-copy*) |
| Estados de energía del CPU | salir de un estado C profundo: decenas de µs | Deshabilitar estados C y cambios de frecuencia |
| Firmware (SMI) | decenas de µs a ms | Configuración del BIOS; se detectan, no se evitan desde el kernel |
| Page faults | µs | Todo mapeado y tocado al arrancar |
| Hipervisor (en VMs) | arbitraria | Medir en hardware real |

Las magnitudes son órdenes de magnitud orientativos; dependen del procesador.
Medilas vos en tu máquina con las herramientas de la práctica.

### 2. Medir con el TSC

`rdtsc` no es una instrucción serializante: el procesador puede ejecutarla antes
de que terminen instrucciones anteriores o después de que empiecen las
siguientes, y la medición queda corrida. El patrón recomendado por Intel
(Paoloni) es:

```rust
use core::arch::asm;

#[inline(always)]
fn tsc_start() -> u64 {
    let (lo, hi): (u32, u32);
    // lfence: espera a que terminen las instrucciones anteriores antes de leer el TSC
    unsafe { asm!("lfence", "rdtsc", out("eax") lo, out("edx") hi, options(nomem, nostack)) };
    ((hi as u64) << 32) | lo as u64
}

#[inline(always)]
fn tsc_end() -> u64 {
    let (lo, hi): (u32, u32);
    // rdtscp espera a lo anterior; el lfence final impide adelantar lo siguiente
    unsafe { asm!("rdtscp", "lfence", out("eax") lo, out("edx") hi, out("ecx") _,
                  options(nomem, nostack)) };
    ((hi as u64) << 32) | lo as u64
}
```

Se usa `asm!` en vez de los intrínsecos de `core::arch` porque `_mm_lfence`
exige la *feature* SSE2, que el target [x86_64-hft.json](../x86_64-hft.json)
deshabilita (`lfence` en sí funciona igual).

Cuatro reglas:

- **Medí el costo de medir**: corré `tsc_end() - tsc_start()` sin nada en el medio
  muchas veces y restá la mediana (o reportala aparte).
- **TSC invariante** (lección 06): sin él, los ciclos no son tiempo.
- **Convertí a nanosegundos fuera del camino crítico**: guardá ciclos y
  convertí al reportar.
- **Mismo núcleo**: comparar TSC de núcleos distintos supone que están
  sincronizados; verificalo (lección 10) antes de medir latencias entre núcleos.

### 3. Histogramas sin asignar memoria

Guardar cada muestra no escala y perturba lo que medís. Un histograma de
cubetas **log-lineales** (la idea de HdrHistogram) da error relativo acotado
con memoria fija: cada potencia de dos se divide en `2^S` subcubetas.

```rust
const SUB_BITS: u32 = 5;                 // 32 subcubetas por octava → error < 1/32 ≈ 3 %
const SUB: u64 = 1 << SUB_BITS;
const BUCKETS: usize = 64 * SUB as usize;

pub struct Hist { counts: [u64; BUCKETS], max: u64, total: u64 }

impl Hist {
    #[inline]
    pub fn record(&mut self, v: u64) {
        let idx = if v < SUB {
            v as usize                                   // valores chicos: exactos
        } else {
            let msb = 63 - v.leading_zeros();            // octava
            let shift = msb - SUB_BITS;
            let sub = (v >> shift) & (SUB - 1);          // posición dentro de la octava
            ((shift as u64 + 1) * SUB + sub) as usize
        };
        self.counts[idx] += 1;
        self.total += 1;
        if v > self.max { self.max = v; }
    }
    // percentile(p): recorrer acumulando hasta superar p·total y devolver el
    // límite superior de esa cubeta.
}
```

Un histograma por núcleo, sin locks; otro núcleo (o la shell) los lee y los
fusiona sumando cubetas. Comprobá la función de índice con tests en el host
(monotonía, límites de cada octava): es fácil equivocarse por uno.

### 4. Coordinated omission

Si tu generador de carga envía la siguiente petición **cuando llega la
respuesta anterior**, una pausa de 10 ms del sistema produce *una* muestra mala
en vez de las cientos que habrían ocurrido con tráfico real a tasa constante: el
medidor "coordinó" con el sistema y omitió justo las mediciones malas. Remedio:
generar la carga con un calendario fijo (enviar en `t0 + k·periodo`) y medir
cada respuesta contra su hora **planificada** de envío, no contra la real.

### 5. Detectar tiempo robado

Un bucle que solo lee el TSC debería ver saltos de unos pocos ciclos. Cualquier
salto grande es tiempo en que el núcleo hizo otra cosa: una interrupción, una
SMI del firmware, el hipervisor, una salida de un estado de energía.

```rust
pub fn tsc_gap_detector(duration_cycles: u64, threshold: u64, hist: &mut Hist) -> u64 {
    let start = tsc_start();
    let mut prev = start;
    let mut worst = 0;
    while prev - start < duration_cycles {
        let now = unsafe { core::arch::x86_64::_rdtsc() }; // sin serializar: solo buscamos saltos
        let gap = now - prev;
        if gap > threshold { hist.record(gap); worst = worst.max(gap); }
        prev = now;
    }
    worst
}
```

Es la misma idea que `hwlatdetect` y el *osnoise tracer* de Linux. En Intel,
el MSR `MSR_SMI_COUNT` (`0x34`) cuenta las SMI desde el reset: leerlo antes y
después de un salto inexplicado dice si fue el firmware.

### 6. Aislamiento de núcleos

```
         núcleos de servicio                   núcleos aislados
  ┌──────────┬──────────┐        ┌──────────────┬──────────────┐
  │  cpu0    │  cpu1    │        │  cpu2        │  cpu3        │
  │ timer    │ shell    │        │ sin tick     │ sin tick     │
  │ IRQs     │ tareas   │        │ sin IRQs     │ sin IRQs     │
  │ consola  │ generales│        │ 1 tarea      │ 1 tarea      │
  │ volcado  │          │        │ bucle de     │ bucle de     │
  │ de logs  │          │        │ sondeo       │ sondeo       │
  └──────────┴──────────┘        └──────────────┴──────────────┘
```

En un núcleo aislado:

- **Sin tick**: el timer del LAPIC enmascarado (o en *one-shot* sin programar).
  El scheduler de ese núcleo no corre porque hay una única tarea.
- **Sin interrupciones de dispositivos**: la afinidad de cada vector MSI-X
  (lección 12) apunta a núcleos de servicio.
- **Sin IPI** salvo las indispensables. La fuente más común son los *TLB
  shootdown* (lección 10): si nadie desmapea memoria que ese núcleo usa, no
  llegan. Evitá desmapear en caliente.
- **Sin balanceo de carga**: el *work stealing* no toca núcleos aislados.
- **Hyperthreading**: los dos hilos lógicos de un núcleo comparten unidades de
  ejecución, cachés L1/L2 y TLB. Dejá ocioso al hermano (sin `hlt` si querés
  evitar transiciones, o deshabilitado en el firmware). La topología sale de
  `CPUID` (hojas `0xB`/`0x1F`) o de la MADT más los APIC ID.

### 7. El camino de red por polling

```rust
loop {                                    // núcleo aislado, nunca cede el CPU
    let n = nic.rx_burst(&mut pkts[..32]);       // hasta 32 punteros a buffers del pool
    for i in 0..n {
        if i + 1 < n { prefetch(pkts[i + 1].data()); }
        let t0 = tsc_start();
        let reply = app.on_packet(&mut pkts[i]); // procesa en el mismo buffer
        if let Some(r) = reply { nic.tx_enqueue(r); }
        hist.record(tsc_end() - t0);
    }
    nic.tx_flush();                       // una sola notificación / escritura de TDT por lote
    nic.rx_refill();
}
```

- Interrupciones de la placa deshabilitadas en esa cola.
- Buffers de un **pool preasignado** sobre páginas grandes; la aplicación
  procesa el paquete en el buffer donde lo dejó la placa (*zero-copy*) y lo
  devuelve al pool.
- **Lotes**: una escritura al registro de cola (*doorbell*) por lote, no por
  paquete. Las escrituras MMIO no se cachean y son caras.
- **Una cola por núcleo** (RSS o filtros de flujo por hardware) para que cada
  conexión caiga siempre en el mismo núcleo y no haya estado compartido.
- **Stack especializado**: con pocas conexiones conocidas, un camino rápido que
  asume el caso común (segmento en orden, sin opciones inesperadas) y deriva todo
  lo demás al stack general de la lección 14.
- **Cabeceras precalculadas**: la respuesta reutiliza una plantilla y solo se
  completan los campos variables; el checksum se ajusta de forma incremental
  (RFC 1624).

### 8. Memoria

- **Alcance del TLB**: con páginas de 4 KiB, un TLB de unos pocos miles de
  entradas cubre algunos MiB; con páginas de 2 MiB cubre varios GiB. Páginas de
  2 MiB para el kernel, el heap y los pools; de 1 GiB para el mapeo de memoria
  física (lección 03; verificá el bit `PDPE1GB` en `CPUID 0x8000_0001`, `EDX` bit 26).
- **Línea de caché de 64 bytes**: estructuras del camino crítico alineadas
  (`#[repr(align(64))]`) y sin *false sharing*: los índices de productor y
  consumidor de una cola SPSC en líneas distintas (lección 08).
- **Datos calientes y fríos separados**: lo que se lee por paquete, junto y
  compacto; estadísticas y configuración en otra parte.
- **Precalentar**: tocar todas las páginas y estructuras al arrancar, para que
  no haya page faults ni fallos de TLB en el primer paquete real.
- **NUMA**: en máquinas con varios zócalos, la memoria de cada tarea se toma del
  nodo de su núcleo y de su placa de red. La topología viene en las tablas ACPI
  `SRAT` (qué memoria y qué CPUs pertenecen a cada nodo) y `SLIT` (distancias
  relativas entre nodos).

### 9. Control del procesador

- **Estados C**: el núcleo aislado nunca ejecuta `hlt` ni `mwait`. Salir de un
  estado profundo cuesta decenas de µs. Dentro del bucle de espera activa,
  `pause` reduce consumo y es amable con el hilo hermano sin dormir el núcleo.
- **Frecuencia**: sin escalado dinámico; decidir sobre el modo turbo (más rápido,
  pero con variaciones según temperatura y núcleos activos).
- **Instrucciones vectoriales anchas**: en varios modelos, AVX-512 (y en algunos
  AVX2 intensivo) bajan la frecuencia del núcleo por un tiempo. Evitalas en el
  camino crítico salvo que midas que convienen.
- Muchas de estas opciones solo se controlan desde la configuración del
  firmware (estados C, turbo, SMT, perfiles de "baja latencia").

### 10. Reloj y marcas de tiempo

- TSC invariante como único reloj en el camino crítico.
- Marcas de tiempo por hardware en la placa de red (recepción y transmisión):
  miden lo que pasa antes de que el paquete llegue al software.
- PTP (IEEE 1588) si hace falta correlacionar con relojes externos.

### 11. Contadores de rendimiento (PMU)

La PMU arquitectural de Intel (descubierta con `CPUID` hoja `0xA`) tiene
contadores fijos y programables, accesibles por MSR:

| MSR | Dirección | Uso |
|---|---|---|
| `IA32_FIXED_CTR0` | `0x309` | Instrucciones retiradas |
| `IA32_FIXED_CTR1` | `0x30A` | Ciclos de núcleo no detenido |
| `IA32_FIXED_CTR2` | `0x30B` | Ciclos de referencia no detenido |
| `IA32_FIXED_CTR_CTRL` | `0x38D` | Habilitar los fijos por anillo |
| `IA32_PERF_GLOBAL_CTRL` | `0x38F` | Habilitación global |
| `IA32_PERFEVTSEL0..` / `IA32_PMC0..` | `0x186..` / `0xC1..` | Contadores programables (evento + máscara) |

Con los programables medís fallos de caché de último nivel, de TLB y de
predicción de saltos; los códigos de evento dependen de la microarquitectura
(SDM volumen 3B y las tablas de eventos de Intel). IPC = instrucciones /
ciclos es la primera métrica para saber si un camino está limitado por memoria.
En AMD los MSR son otros: consultá su manual.

### 12. Observabilidad sin perturbar

- Registro de eventos en un **buffer circular por núcleo**, binario y sin
  formatear (marca de TSC + id de evento + un par de argumentos). Otro núcleo lo
  vuelca. Nunca imprimir desde el camino crítico: una línea por serie tarda
  milisegundos.
- Contadores por núcleo, leídos desde afuera (sin atómicos con `SeqCst` en el
  camino: un `Relaxed` del dueño y lectura `Relaxed` del observador alcanza para
  estadísticas).

## Práctica guiada

### Paso 1 — Medir antes de cambiar nada

1. Implementá `tsc_start`/`tsc_end` y medí su costo propio.
2. Implementá el histograma log-lineal con tests en el host.
3. Comando `lat` en la shell que imprima min / p50 / p99 / p99,9 / max en
   ciclos y en ns.
4. Qué medir: el tiempo desde que el paquete está en el anillo de recepción
   hasta que la respuesta está en el de transmisión (*tick-to-trade* interno).
5. **Medir en hardware real**. En una VM, el hipervisor y el sistema anfitrión
   dominan la variabilidad. QEMU (incluso con KVM) sirve para verificar que el
   código es correcto, no para conclusiones de rendimiento.

### Paso 2 — Detector de tiempo robado

Corré `tsc_gap_detector` durante 60 s en cada núcleo, primero sin cambiar nada:
vas a ver el tick del timer, las interrupciones de teclado y serie, y lo que
aporte el firmware. Guardá este histograma como línea de base: cada paso
siguiente tiene que mejorarlo.

### Paso 3 — Aislar núcleos

- Parámetro de arranque (o constante) con la máscara de núcleos aislados.
- El scheduler no pone tareas en ellos salvo las fijadas explícitamente.
- Al lanzar la tarea aislada: enmascarar el timer del LAPIC en ese núcleo,
  verificar que ningún vector MSI-X apunta a él, y entrar al bucle.
- Repetir el detector: lo que quede debería ser atribuible al firmware
  (contrastalo con `MSR_SMI_COUNT`).

### Paso 4 — Camino de red por polling y sin copias

1. Pool de buffers sobre páginas de 2 MiB, con lista libre SPSC por núcleo.
2. Modo polling en el driver de la lección 14, con API por lotes (`rx_burst`,
   `tx_enqueue`, `tx_flush`).
3. Eco UDP en el núcleo aislado, con histograma por paquete.
4. Comparar contra el eco de la lección 14 (interrupciones + stack general).

### Paso 5 — Memoria

- Mapear kernel, heap y pools con páginas de 2 MiB.
- Auditar las estructuras del camino crítico: `size_of`, `align_of`, y en qué
  líneas de caché caen sus campos.
- Precalentar todo al arrancar.
- Medir con la PMU fallos de TLB y de caché antes y después.

### Paso 6 — Placas de red reales

virtio no existe fuera de las VMs. Para hardware real hay que escribir un driver
para una familia concreta: las Intel (`igb`, `ixgbe`, `i40e`, `ice`) tienen
documentación pública detallada y son el punto de partida habitual. Los drivers
de DPDK y el proyecto académico `ixy` son buenas referencias de drivers en modo
polling.

## Cómo probarlo

- El detector de saltos de TSC en un núcleo aislado no registra nada durante
  minutos, salvo lo atribuible al firmware.
- El histograma del eco UDP muestra p99,9 cercano a la mediana.
- Cada optimización se valida comparando histogramas antes y después, con la
  misma carga y la misma cantidad de muestras. Si no se ve en el histograma, no
  se integra.
- El generador de carga trabaja a tasa fija y mide contra la hora planificada
  (sin *coordinated omission*).

## Errores típicos

- Optimizar el promedio y empeorar la cola.
- Medir bajo emulación y sacar conclusiones.
- Tiempos que solo valen con la caché caliente: medir también el primer paquete
  después de un período de inactividad.
- Incluir el costo de medir dentro de lo medido: `rdtscp` y `lfence` tienen un
  costo propio.
- Comparar TSC de núcleos distintos sin verificar su sincronización.
- Un generador de carga de lazo cerrado (envía al recibir): *coordinated omission*.
- Reportar p99,99 con pocas muestras.
- Imprimir o asignar memoria "solo para depurar" dentro del bucle aislado.
- Olvidar que el hilo hermano de *hyperthreading* comparte el núcleo.

## Ejercicios

### Básicos

1. Medí el costo de `tsc_start`/`tsc_end` vacíos y de un `rdtsc` solo. Explicá
   la diferencia.
2. Medí el costo de una entrada y salida de interrupción: un handler vacío
   disparado con `int` desde un bucle, en ciclos, con histograma.
3. Agregá a la shell un comando que corra el detector de tiempo robado en un
   núcleo dado y muestre el histograma.

### Intermedios

1. Medí el costo de un cambio de contexto (dos tareas que se ceden el CPU) y de
   una syscall vacía (lección 11). Compará con y sin `swapgs` / cambio de `CR3`.
2. Escribí un microbenchmark que recorra un arreglo con saltos aleatorios de
   tamaño creciente (4 KiB … 1 GiB) y graficá ciclos por acceso: vas a ver los
   escalones de L1, L2, L3, RAM y TLB. Repetilo con páginas de 2 MiB.
3. Demostrá *false sharing*: dos núcleos incrementando contadores en la misma
   línea y en líneas distintas.

### Avanzados

1. Driver `ixgbe` o `igb` en modo polling en hardware real, con eco UDP y
   comparación de histogramas contra Linux con el mismo hardware.
2. Registro de eventos binario por núcleo, volcado por un núcleo de servicio, y
   un decodificador en el host que reconstruya una línea de tiempo.
3. Integrar la PMU: comando `perf <evento>` que mida un fragmento de código y
   reporte IPC y fallos de caché.

## Autoevaluación

1. ¿Por qué no alcanza con `rdtsc` al inicio y al final de un fragmento?
   <details><summary>Respuesta</summary>Porque no es serializante: la ejecución
   fuera de orden puede adelantar o atrasar la lectura respecto del código medido.
   Se usa `lfence; rdtsc` al inicio y `rdtscp; lfence` al final.</details>
2. Mediana 2 µs, promedio 4 µs, p99,9 120 µs. ¿Qué número informás primero y
   qué buscás?
   <details><summary>Respuesta</summary>La cola (p99,9 y máximo). Buscás la fuente
   de esos eventos raros: interrupciones, SMI, page faults, cambios de contexto;
   el promedio no ayuda a encontrarlos.</details>
3. Explicá *coordinated omission* con un ejemplo.
   <details><summary>Respuesta</summary>Un cliente que envía la próxima petición
   al recibir la anterior: si el servidor se congela 50 ms, el cliente registra
   una sola respuesta lenta, aunque con tráfico a tasa fija habrían quedado
   decenas de peticiones esperando. Se corrige midiendo contra la hora planificada
   de envío.</details>
4. ¿Qué ventaja tiene un histograma log-lineal sobre guardar todas las muestras?
   <details><summary>Respuesta</summary>Memoria fija y sin asignaciones, registro
   en O(1) con pocas instrucciones, error relativo acotado, y fusión trivial entre
   núcleos sumando cubetas.</details>
5. El detector de saltos muestra un salto de 150 µs cada pocos segundos en un
   núcleo aislado, sin IRQs ni tick. ¿Cómo confirmás que es el firmware?
   <details><summary>Respuesta</summary>Leyendo `MSR_SMI_COUNT` antes y después:
   si aumentó, hubo una SMI. También verificando que no llegó ningún vector
   (contadores por vector en la IDT).</details>
6. ¿Por qué las páginas de 2 MiB reducen la latencia en la cola y no solo en
   promedio?
   <details><summary>Respuesta</summary>Porque los fallos de TLB aparecen de forma
   irregular según el patrón de acceso; con más alcance de TLB desaparecen los
   recorridos de tablas que producen los picos, además de bajar el costo
   medio.</details>
7. ¿Por qué un núcleo aislado no debería ejecutar `hlt`?
   <details><summary>Respuesta</summary>Porque entra en un estado de bajo consumo
   del que salir cuesta tiempo variable, y además necesita una interrupción para
   despertar. El bucle de sondeo con `pause` mantiene el núcleo activo.</details>
8. ¿Qué IPI pueden seguir llegando a un núcleo aislado y cómo las evitás?
   <details><summary>Respuesta</summary>Principalmente TLB shootdowns y pedidos
   de replanificación. Se evitan no desmapeando memoria compartida en caliente,
   no despertando tareas en ese núcleo y excluyéndolo del balanceo.</details>

## Listo cuando

Esta lección no termina; es un ciclo de medir, identificar la mayor fuente de
variabilidad, eliminarla y volver a medir. Como hitos:

- [ ] Hay histogramas de latencia por núcleo y un comando para verlos.
- [ ] El detector de tiempo robado tiene una línea de base documentada.
- [ ] Un núcleo aislado corre un eco UDP por polling con p99,9 cercano a la mediana.

## Bibliografía

### Esencial

- **Drepper, *What Every Programmer Should Know About Memory*** (Red Hat, 2007,
  gratis). — Cachés, TLB, NUMA y prefetch: la base física de casi todas las
  optimizaciones de esta lección.
- **Paoloni, *How to Benchmark Code Execution Times on Intel IA-32 and IA-64
  Instruction Set Architectures*** (Intel, 2010). — Cómo usar `rdtsc`/`rdtscp`
  correctamente.
- **Gregg, *Systems Performance: Enterprise and the Cloud*** (2ª ed.,
  Addison-Wesley, 2020), capítulos sobre metodologías, CPU y memoria. —
  Metodología de análisis (USE, *drill-down*) y cómo leer contadores.
- **Tene, *How NOT to Measure Latency*** (charla) y la documentación de
  **HdrHistogram**. — Percentiles, histogramas y *coordinated omission*.

### Complementaria

- **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual***,
  volumen 3, capítulos *Performance Monitoring* y la descripción de `RDTSC`,
  `RDTSCP` y el TSC invariante. — Referencia de PMU y TSC.
- **Intel, *Intel 64 and IA-32 Architectures Optimization Reference Manual***. —
  Cómo se comporta la microarquitectura: cachés, prefetch, penalidades.
- **Fog, *Optimization manuals*** (agner.org), en especial *The
  microarchitecture of Intel, AMD and VIA CPUs* e *Instruction tables*. —
  Latencias por instrucción y detalles de cada generación.
- **Documentación del kernel Linux**: `Documentation/timers/no_hz.rst`
  (*NO_HZ: Reducing Scheduling-Clock Ticks*), los parámetros `isolcpus`,
  `nohz_full` e `irqaffinity` en *kernel-parameters*, y el *osnoise tracer*. —
  Cómo resuelve los mismos problemas un kernel de propósito general.
- **IEEE 1588 (PTP)**. — Sincronización de relojes con marcas de hardware.
- **Documentación de DPDK** (*Programmer's Guide*: *Poll Mode Driver*,
  *Mempool Library*, *Ring Library*). — El diseño de referencia de la industria
  para todo el paso 4.

### Papers y artículos

- **Dean & Barroso, "The Tail at Scale"**, CACM, 2013. — Por qué la cola domina.
- **Li, Sharma, Ports & Gribble, "Tales of the Tail: Hardware, OS, and
  Application-level Sources of Tail Latency"**, SoCC 2014. — Estudio sistemático
  de fuentes de latencia de cola, muchas de la tabla de la sección 1.
- **Mogul & Ramakrishnan, "Eliminating Receive Livelock in an Interrupt-Driven
  Kernel"**, ACM TOCS, 1997. — Interrupciones vs. polling.
- **Rizzo, "netmap: A Novel Framework for Fast Packet I/O"**, USENIX ATC 2012. —
  Lotes y anillos compartidos.
- **Belay et al., "IX: A Protected Dataplane Operating System for High
  Throughput and Low Latency"**, OSDI 2014. — Núcleos dedicados con polling y
  procesamiento hasta completar.
- **Peter et al., "Arrakis: The Operating System is the Control Plane"**,
  OSDI 2014. — Sacar al kernel del camino de datos.
- **Ousterhout et al., "Shenango: Achieving High CPU Efficiency for
  Latency-sensitive Datacenter Workloads"**, NSDI 2019. — Reasignar núcleos en
  microsegundos sin perder latencia.
- **Kaffes et al., "Shinjuku: Preemptive Scheduling for µsecond-scale Tail
  Latency"**, NSDI 2019. — Preempción a escala de microsegundos.
- **Emmerich et al., "The Case for Writing Network Drivers in High-Level
  Programming Languages"**, ANCS 2019. — Drivers de polling en Rust y su costo
  real.

### Código para leer

- **ixy / ixy.rs**: drivers ixgbe y virtio por polling, pequeños y comentados.
- **DPDK**: `drivers/net/ixgbe/` y `lib/ring/` (anillo SPSC/MPMC sin locks).
- **HdrHistogram** (implementaciones en C y en Rust, crate `hdrhistogram`). —
  Referencia para el histograma del paso 1.
- **rt-tests** (`cyclictest`, `hwlatdetect`). — Herramientas de Linux para medir
  latencia y tiempo robado; misma idea que el detector de la sección 5.

Bibliografía general del curso: [recursos.md](recursos.md). Conceptos de base:
[00-fundamentos.md](00-fundamentos.md).
