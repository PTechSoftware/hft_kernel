# 06 — Tiempo y timers

> **Prerrequisitos:** lecciones [04](04-heap.md) (cola de timers dinámica) y
> [05](05-acpi-apic.md) (timer del LAPIC, tabla HPET) ·
> **Archivos que vas a tocar:** `src/time/{tsc,pit,hpet,rtc,clock,timer}.rs`,
> `src/processor/apic.rs`, el logger de la lección 01 · **Dificultad:** ★★☆

## Objetivos de aprendizaje

Al terminar vas a poder:

- Distinguir fuente de reloj (*clocksource*) de fuente de eventos (*clockevent*)
  y elegir el dispositivo adecuado para cada una.
- Programar el PIT, leer el HPET y el RTC a nivel de registros.
- Verificar si el TSC es invariante y calibrarlo contra un reloj de frecuencia conocida.
- Convertir ciclos a nanosegundos sin divisiones ni desbordamientos (multiplicador y desplazamiento).
- Calibrar el timer del LAPIC o usar el modo TSC-deadline.
- Implementar una cola de timers y `sleep`, y conocer las alternativas (heap, *timing wheel*).

## Lectura previa

1. **OSDev Wiki, páginas "Programmable Interval Timer", "HPET", "TSC" y
   "CMOS"**. Te dan el mapa de puertos y registros que vas a usar.
2. **Intel SDM Vol. 3B, sección "Time-Stamp Counter"** (dentro del capítulo de
   monitoreo de rendimiento / *Debug, Branch Profile, TSC, and Intel Resource
   Director Technology Features*) y la subsección de **TSC invariante**. Define
   qué garantiza el TSC y qué no.
3. **Thomas Gleixner, Douglas Niehaus, "Hrtimers and Beyond: Transforming the
   Linux Time Subsystems"** (Ottawa Linux Symposium 2006). De ahí vienen los
   conceptos de *clocksource* y *clockevent* que organizan esta lección. Leé las
   secciones de diseño; los detalles de Linux son opcionales.
4. **Robert Love, *Linux Kernel Development*, 3ª ed., capítulo "Timers and Time
   Management"**. Visión general de ticks, `jiffies`, tiempo real y timers.

## Teoría

### Dos preguntas distintas

| Concepto | Pregunta | Interfaz | Ejemplos |
|---|---|---|---|
| Fuente de reloj | ¿Cuánto tiempo pasó? | `read() -> u64` contador creciente | TSC, HPET, (PIT, mal) |
| Fuente de eventos | Avisame en el instante *t* | `program(t)` + interrupción | Timer del LAPIC, HPET, PIT |
| Reloj de pared | ¿Qué fecha y hora es? | Una lectura al arrancar | RTC (CMOS) |

Y dos relojes lógicos que el kernel expone:

- **Monotónico**: nanosegundos desde el arranque. Nunca retrocede. Lo usan los
  timers, el scheduler y TCP.
- **Tiempo real** (*wall clock*): fecha y hora. Puede saltar (si lo ajustás). Se
  calcula como `hora_al_arrancar + monotónico`.

Nunca uses el reloj de pared para medir intervalos.

### El hardware disponible

| Dispositivo | Sirve como | Resolución | Costo de lectura | Comentario |
|---|---|---|---|---|
| PIT (8254) | Evento, calibración | ~838 ns por tick, 1 193 182 Hz | Alto (E/S por puertos) | Siempre presente, contador de 16 bits |
| RTC (CMOS) | Fecha y hora | 1 s | Alto | Para saber la fecha al arrancar |
| HPET | Reloj y evento | ≤ 100 ns | Medio (MMIO sin caché) | Frecuencia informada por el propio dispositivo |
| Timer del LAPIC | Evento | Depende del bus | — | Uno por núcleo; hay que calibrarlo |
| TSC (`rdtsc`) | Reloj | Sub-nanosegundo | Muy bajo (~decenas de ciclos) | Hay que calibrarlo y verificar que sea invariante |

### PIT (Intel 8254)

Oscilador de 1 193 182 Hz (un tercio de la frecuencia de color NTSC; período
≈ 838,1 ns) que alimenta tres contadores descendentes de 16 bits:

| Puerto | Uso |
|---|---|
| `0x40` | Datos canal 0 (conectado a la IRQ 0) |
| `0x41` | Datos canal 1 (refresco de DRAM; no usar) |
| `0x42` | Datos canal 2 (parlante; su compuerta se controla por software) |
| `0x43` | Registro de modo/comando (solo escritura) |
| `0x61` | Bit 0: compuerta del canal 2; bit 1: parlante; bit 5 (lectura): salida del canal 2 |

Byte de comando (`0x43`):

| Bits | Campo | Valores usados |
|---|---|---|
| 7:6 | Canal | `00` canal 0, `10` canal 2 |
| 5:4 | Acceso | `11` byte bajo y después alto |
| 3:1 | Modo | `000` modo 0 (interrupción al llegar a cero), `010` modo 2 (generador de pulsos), `011` modo 3 (onda cuadrada) |
| 0 | BCD | `0` binario |

El canal 2 es ideal para calibrar: no genera interrupciones, y su salida se lee
en el bit 5 del puerto `0x61`. El máximo intervalo es 65 536 ticks ≈ 54,9 ms.

### HPET

Su dirección física está en la tabla ACPI `HPET` (lección 05), en una
*Generic Address Structure*. Registros (MMIO, 64 bits):

| Offset | Registro | Campos importantes |
|---|---|---|
| `0x000` | General Capabilities and ID | Bits 63:32 `COUNTER_CLK_PERIOD` (en **femtosegundos**); bit 13 contador de 64 bits; bits 12:8 índice del último comparador |
| `0x010` | General Configuration | Bit 0 `ENABLE_CNF`; bit 1 `LEG_RT_CNF` (modo de reemplazo de PIT/RTC) |
| `0x020` | General Interrupt Status | Un bit por comparador (para disparo por nivel) |
| `0x0F0` | Main Counter Value | El contador libre |
| `0x100 + 0x20·N` | Timer N Configuration and Capability | Habilitación, periódico, ruteo de interrupción |
| `0x108 + 0x20·N` | Timer N Comparator Value | Disparo cuando el contador lo alcanza |

Frecuencia = 10¹⁵ / `COUNTER_CLK_PERIOD`. La especificación exige un período de
a lo sumo 100 ns (10 MHz o más). En QEMU suele estar presente (`-machine
q35` o el `pc` por defecto); en hardware moderno a veces está deshabilitado por
el firmware. Tratalo como opcional.

### TSC (*Time Stamp Counter*)

Contador de 64 bits que `rdtsc` devuelve en `EDX:EAX`. En Rust:
`core::arch::x86_64::_rdtsc()`.

- **TSC invariante**: avanza a frecuencia constante sin importar estados P, C o
  T. Se verifica con `CPUID` hoja `0x8000_0007`, bit 8 de `EDX`. Sin eso, el TSC
  no es confiable como reloj.
- **Orden de ejecución**: `rdtsc` no está serializado; el CPU puede ejecutarlo
  antes o después de instrucciones vecinas. Para medir con precisión:
  - `lfence; rdtsc` asegura que las instrucciones anteriores terminaron.
  - `rdtscp` espera a que las anteriores se ejecuten y además devuelve
    `IA32_TSC_AUX` en `ECX` (que el kernel puede cargar con el número de CPU),
    pero no impide que las posteriores empiecen antes: se suele seguir de `lfence`.
- **Frecuencia informada**: `CPUID` hoja `0x15` da la relación TSC/cristal
  (`EBX/EAX`) y la frecuencia del cristal en `ECX`, así que
  `f_TSC = ECX · EBX / EAX`, pero muchos CPUs y QEMU dejan `ECX` en cero. La hoja
  `0x16` informa la frecuencia base en MHz, solo como orientación. No contés con
  ninguna: calibrá.
- **Modo TSC-deadline**: el timer del LAPIC dispara cuando el TSC alcanza el
  valor escrito en el MSR `IA32_TSC_DEADLINE` (`0x6E0`). Se detecta con `CPUID`
  hoja 1, bit 24 de `ECX`; se activa con el modo `10` en el LVT Timer
  (bits 18:17). Escribir 0 en el MSR desarma el timer. Evita calibrar el timer
  del LAPIC y da precisión de un ciclo.

### De ciclos a nanosegundos sin dividir

`ns = ciclos · 10⁹ / f` necesita una división (decenas de ciclos) en cada
lectura. Precalculando:

```
  mult  = (10⁹ << shift) / f          (una vez, al calibrar)
  ns    = (ciclos · mult) >> shift    (en cada lectura)
```

Con `f = 3 GHz` y `shift = 32`: `mult ≈ 1 431 655 765`. El producto
`ciclos · mult` en 64 bits desborda cuando `ciclos > 2⁶⁴ / mult ≈ 1,29·10¹⁰`, es
decir **a los 4,3 segundos de uptime**. Soluciones: producto de 128 bits (en
x86_64 `mul` ya da 128 bits, es barato), o restar una base que se actualiza
periódicamente.

```rust
#[inline]
fn cycles_to_ns(c: u64, mult: u64, shift: u32) -> u64 {
    ((c as u128 * mult as u128) >> shift) as u64
}
```

La precisión es `1/mult` relativa: con `shift = 32` el error es despreciable
frente al error de calibración.

### Calibración

Medir cuántos ciclos de TSC caben en un intervalo conocido:

```
  ┌─ leer TSC (t0)
  │  esperar 10 ms medidos por el PIT canal 2 (o el HPET)
  └─ leer TSC (t1)        f ≈ (t1 − t0) / 0,010
```

Fuentes de error: el tiempo de leer los puertos del PIT (microsegundos), una
interrupción en medio (deshabilitarlas durante la medición), el hipervisor
(robo de tiempo). Repetir varias veces y quedarse con la **mediana**, que
descarta las muestras contaminadas mejor que el promedio.

### Tick periódico vs. tickless

```
  periódico (HZ = 1000):   │ │ │ │ │ │ │ │ │ │ │ │    un tick por ms, haya o no trabajo
  tickless (one-shot):     │       │           │      solo cuando vence algo
                          t1      t2          t3
```

Un kernel clásico interrumpe HZ veces por segundo y en cada tick revisa los
timers vencidos: simple, pero la resolución es 1/HZ y el CPU nunca duerme
profundo. Uno *tickless* programa el evento en modo de un disparo para el
próximo vencimiento real. Empezá con tick periódico y pasá a tickless cuando la
cola de timers funcione: el cambio queda encapsulado en "reprogramar el hardware
para el siguiente vencimiento".

### Estructuras para la cola de timers

| Estructura | Insertar | Cancelar | Siguiente vencimiento | Uso |
|---|---|---|---|---|
| Lista ordenada | O(n) | O(n) | O(1) | Pocas decenas de timers |
| Heap binario (`BinaryHeap`) | O(log n) | O(n) o perezosa | O(1) | Bueno para empezar |
| `BTreeMap<(vence, id), Timer>` | O(log n) | O(log n) | O(log n) | Cancelación fácil |
| Árbol rojo-negro | O(log n) | O(log n) | O(1) con caché del mínimo | `hrtimers` de Linux |
| Timing wheel jerárquica | O(1) | O(1) | Amortizado | Miles de timeouts (TCP), Linux `timer_list` |

La *timing wheel* de Varghese y Lauck es un arreglo circular de listas donde cada
casilla representa un intervalo; los timers lejanos van a ruedas de menor
resolución y "caen" a la rueda fina cuando se acercan. Es ideal para timeouts
que casi nunca vencen (retransmisiones TCP), porque insertar y cancelar es O(1).

### RTC (CMOS)

Se accede por índice: escribir el número de registro en `0x70` y leer `0x71`.
(El bit 7 del puerto `0x70` deshabilita las NMI; mantenerlo en 0.)

| Registro | Contenido |
|---|---|
| `0x00` | Segundos |
| `0x02` | Minutos |
| `0x04` | Horas (bit 7 = PM en modo 12 h) |
| `0x07` | Día del mes |
| `0x08` | Mes |
| `0x09` | Año (dos dígitos) |
| `0x0A` | Estado A: bit 7 *update in progress* |
| `0x0B` | Estado B: bit 2 binario (1) o BCD (0); bit 1 modo 24 h (1) |

El siglo puede estar en otro registro (la FADT indica cuál); si no, asumí 20xx.
Leer cuando el bit 7 del estado A esté en 0, y leer dos veces seguidas hasta
obtener el mismo valor, porque una actualización puede ocurrir en medio. BCD a
binario: `(v & 0x0F) + (v >> 4) * 10`.

## Práctica guiada

### 1. Leer el TSC y verificar que sea invariante

```rust
use core::arch::x86_64::{__cpuid, _rdtsc};

pub fn tsc_invariant() -> bool {
    let max_ext = unsafe { __cpuid(0x8000_0000) }.eax;
    max_ext >= 0x8000_0007 && (unsafe { __cpuid(0x8000_0007) }.edx & (1 << 8)) != 0
}

#[inline(always)]
pub fn rdtsc() -> u64 { unsafe { _rdtsc() } }
```

Verificá primero que la hoja extendida existe (la `0x8000_0000` devuelve la
máxima). Bajo QEMU sin KVM el bit puede no estar: con `-cpu host` y KVM, sí.

### 2. Calibrar el TSC con el PIT canal 2

```rust
const PIT_HZ: u64 = 1_193_182;

/// Espera `ms` (≤ 50) usando el canal 2 en modo 0. Interrupciones deshabilitadas.
unsafe fn pit_wait_ms(ms: u64) {
    let count = (PIT_HZ * ms / 1000) as u16;
    let mut p61 = Port::<u8>::new(0x61);
    let v = p61.read();
    p61.write((v & !0x02) | 0x01);              // parlante apagado, compuerta encendida
    Port::<u8>::new(0x43).write(0b10_11_000_0); // canal 2, lo/hi, modo 0, binario (0xB0)
    let mut ch2 = Port::<u8>::new(0x42);
    ch2.write(count as u8);
    ch2.write((count >> 8) as u8);              // al escribir el byte alto empieza a contar
    while p61.read() & 0x20 == 0 {}             // esperar salida del canal 2 en alto
}

pub fn calibrate_tsc_hz() -> u64 {
    let mut samples = [0u64; 7];
    for s in samples.iter_mut() {
        without_interrupts(|| unsafe {
            let t0 = rdtsc();
            pit_wait_ms(10);
            *s = (rdtsc() - t0) * 100;          // ciclos en 10 ms → Hz
        });
    }
    samples.sort_unstable();
    samples[samples.len() / 2]                  // mediana
}
```

Con HPET disponible, repetí la calibración contra su contador principal
(esperar `10 ms · f_HPET` ticks) y compará: deberían coincidir en menos de 0,1 %.

### 3. Reloj monotónico

```rust
pub struct Clock { tsc0: u64, mult: u64, shift: u32 }

static CLOCK: Once<Clock> = Once::new();       // spin::Once: se escribe una vez

pub fn init(tsc_hz: u64) {
    let shift = 32;
    let mult = ((1_000_000_000u128 << shift) / tsc_hz as u128) as u64;
    CLOCK.call_once(|| Clock { tsc0: rdtsc(), mult, shift });
}

pub fn now_ns() -> u64 {
    let c = CLOCK.get().expect("reloj sin inicializar");
    cycles_to_ns(rdtsc() - c.tsc0, c.mult, c.shift)
}
```

Tipos `Instant(u64)` y `Duration` propios (o `core::time::Duration`, que existe
en `core`) evitan mezclar ns con ciclos.

### 4. Calibrar el timer del LAPIC (o usar TSC-deadline)

Si `CPUID.01h:ECX[24]` está en 1, saltá a TSC-deadline:

```rust
lapic.write(0x320, (0b10 << 17) | TIMER_VEC);      // modo TSC-deadline
wrmsr(0x6E0, rdtsc() + ns_to_cycles(delta_ns));    // armar
```

Si no, calibrá:

```rust
lapic.write(0x3E0, 0b0011);                        // dividir por 16
lapic.write(0x320, 1 << 16);                       // enmascarado, un disparo
lapic.write(0x380, u32::MAX);
pit_wait_ms(10);
let ticks_10ms = u32::MAX - lapic.read(0x390);
let lapic_hz = ticks_10ms as u64 * 100;
```

Igual que con el TSC: varias muestras y mediana. Después, el modo periódico de la
lección 05 se programa con `Initial Count = lapic_hz / HZ`.

### 5. Cola de timers

```rust
pub struct Timer { deadline: u64, id: u64, callback: fn(u64) }

static TIMERS: IrqSpinLock<BTreeMap<(u64, u64), fn(u64)>> = /* ... */;

pub fn add_timer(deadline_ns: u64, cb: fn(u64)) -> u64;   // devuelve id para cancelar
pub fn cancel(id: u64) -> bool;

fn on_timer_interrupt() {
    let now = now_ns();
    // sacar y ejecutar todos los vencidos (soltando el lock antes de llamar al callback)
    // reprogramar el hardware para el nuevo mínimo (modo tickless) o no hacer nada (periódico)
    lapic().eoi();
}
```

Soltá el lock antes de ejecutar cada callback: un callback que agrega otro timer
(muy común: timers periódicos) se colgaría si el lock sigue tomado. La clave
`(deadline, id)` permite dos timers con el mismo vencimiento.

Política de asignación (lección 04): agregar un timer asigna en el `BTreeMap`.
Si los handlers no pueden asignar, los timers se agregan solo desde tareas, y
el handler solo los saca.

### 6. `sleep`

Versión 1, ahora: espera activa.

```rust
pub fn spin_sleep(d: Duration) {
    let end = now_ns() + d.as_nanos() as u64;
    while now_ns() < end { core::hint::spin_loop(); }
}
```

Versión 2, en la lección 07: la tarea se bloquea y un timer la despierta. La
firma no cambia, así que el código que llama a `sleep` no se entera.

### 7. Fecha y hora

Leer el RTC una vez al arrancar, convertir a segundos desde 1970 (*Unix time*)
y guardar `boot_unix_ns`. `realtime_ns() = boot_unix_ns + now_ns()`. Con
`-rtc base=localtime` o `-rtc base=utc` en QEMU controlás qué ve el kernel.

### 8. Timestamps en el log

Prefijo `[segundos.microsegundos]` con `now_ns()` en cada línea del logger de la
lección 01. Si el reloj todavía no está inicializado, imprimir `[   ?   ]`.

## Cómo probarlo

- Imprimir la frecuencia calibrada del TSC y compararla con la del CPU del host
  (con `-enable-kvm -cpu host` debería coincidir con la frecuencia base,
  `grep MHz /proc/cpuinfo` o `lscpu` en el host).
- Comparar las calibraciones por PIT y por HPET.
- `sleep(1 s)` diez veces y comparar con los timestamps que agrega el host:
  `cargo run | ts '%.s'` (paquete `moreutils`).
- Test: `now_ns()` nunca retrocede en un millón de lecturas.
- Programar mil timers con vencimientos aleatorios y verificar que disparan en
  orden y no antes de su vencimiento.
- Test del desbordamiento: simular `ciclos` de una semana de uptime y comparar
  `cycles_to_ns` contra una división exacta en `u128`.

## Errores típicos

- Medir tiempos en QEMU sin KVM: la emulación por software hace que el TSC y los
  timers tengan un comportamiento poco realista. Para cualquier medición, usar
  `-enable-kvm -cpu host`.
- Desbordamiento en la conversión de ciclos a nanosegundos por multiplicar en
  64 bits (a los pocos segundos de uptime).
- Suponer que el TSC está sincronizado entre núcleos. En hardware moderno suele
  estarlo, pero hay que verificarlo al levantar cada núcleo (lección 10).
- Usar el PIT como reloj leyendo su contador: es lento (E/S por puertos) y tiene
  solo 16 bits.
- Calibrar con interrupciones habilitadas: una sola interrupción larga en medio
  arruina la muestra.
- Leer el RTC durante una actualización, o sin convertir de BCD.
- Ejecutar callbacks de timers con el lock de la cola tomado.
- Comparar instantes con `a < b` cuando pueden dar la vuelta: con 64 bits de
  nanosegundos no pasa en 584 años, pero sí con contadores de 32 bits (el del
  HPET puede ser de 32).

## Ejercicios

### Básicos

1. Comando `uptime` en la shell, con formato `hh:mm:ss.mmm`.
2. Comando `date` que muestre fecha y hora a partir del RTC más el monotónico.
3. Imprimí al arrancar todo lo que informa `CPUID` sobre tiempo: TSC invariante,
   TSC-deadline, hojas `0x15` y `0x16`. Compará QEMU sin KVM, con KVM y `-cpu host`.

### Intermedios

4. Medí el costo de leer cada fuente: un millón de lecturas de `rdtsc`, del
   contador del HPET y del canal 0 del PIT (comando *latch* + dos lecturas).
   Expresalo en ns por lectura.
5. Pasá del tick periódico a tickless: el handler programa el próximo
   vencimiento en modo de un disparo (o TSC-deadline) y, si la cola está vacía,
   no programa nada.
6. Medí el *jitter* de los timers: programá un timer cada 1 ms durante 10 s y
   armá un histograma del retraso real (`now_ns() − deadline`).

### Avanzados

7. Implementá una *timing wheel* jerárquica (por ejemplo 4 niveles de 64
   casillas) y comparala con el `BTreeMap` insertando y cancelando 100 000 timers.
8. Calibración continua: re-estimá la frecuencia del TSC contra el HPET cada
   segundo y ajustá `mult` sin que `now_ns()` retroceda (pista: cambiar también la
   base, y publicar `(tsc0, base_ns, mult)` con un *seqlock*, lección 08).
9. Implementá el modo de reemplazo de PIT del HPET (`LEG_RT_CNF`) o, mejor, un
   comparador del HPET ruteado por el I/O APIC como fuente de eventos alternativa.

## Autoevaluación

1. ¿Por qué el TSC es mejor fuente de reloj que el HPET, y por qué el HPET es útil igual?
   <details><summary>Respuesta</summary>Leer el TSC cuesta unas decenas de
   ciclos y no sale del núcleo; el HPET es MMIO sin caché, mucho más lento. Pero el
   HPET informa su frecuencia exacta, así que sirve para calibrar el TSC y como
   respaldo si el TSC no es invariante.</details>

2. ¿Qué bit de CPUID dice que el TSC es invariante y qué pasa si no lo es?
   <details><summary>Respuesta</summary>Hoja <code>0x8000_0007</code>, bit 8 de
   <code>EDX</code>. Si no lo es, la frecuencia del TSC puede cambiar con los
   estados de energía y de frecuencia, y deja de servir como reloj.</details>

3. ¿Por qué se usa la mediana y no el promedio de las calibraciones?
   <details><summary>Respuesta</summary>Las muestras contaminadas (por el
   hipervisor, una SMI) son valores extremos en una sola dirección. La mediana las
   descarta; el promedio las arrastra.</details>

4. Con `mult` calculado para 3 GHz y `shift = 32`, ¿cuándo desborda el producto en 64 bits?
   <details><summary>Respuesta</summary>Cuando ciclos × mult supera 2⁶⁴: unos
   1,29·10¹⁰ ciclos, alrededor de 4,3 segundos. Por eso se usa el producto de 128
   bits.</details>

5. ¿Qué diferencia hay entre `rdtsc` y `rdtscp`?
   <details><summary>Respuesta</summary><code>rdtscp</code> espera a que las
   instrucciones anteriores se ejecuten antes de leer y devuelve además
   <code>IA32_TSC_AUX</code> (útil para saber en qué CPU se leyó). Ninguna de las dos
   impide que instrucciones posteriores se adelanten; para eso se agrega
   <code>lfence</code>.</details>

6. ¿Por qué se calibra con el canal 2 del PIT y no con el 0?
   <details><summary>Respuesta</summary>El canal 2 tiene compuerta controlable
   por software y su salida se puede leer en el bit 5 del puerto <code>0x61</code>,
   sin interrupciones. El canal 0 está conectado a la IRQ 0 y su salida no es
   legible directamente.</details>

7. ¿Qué ventaja tiene el modo TSC-deadline sobre el modo un disparo del timer del LAPIC?
   <details><summary>Respuesta</summary>Se programa en la misma unidad que el
   reloj (ciclos de TSC), así que no hace falta calibrar el timer del LAPIC ni
   convertir unidades, y la precisión es de un ciclo.</details>

8. ¿Por qué se suelta el lock de la cola de timers antes de ejecutar cada callback?
   <details><summary>Respuesta</summary>Porque el callback puede querer agregar
   o cancelar timers (por ejemplo, rearmar uno periódico), lo que toma el mismo
   lock: con un spinlock no reentrante, deadlock.</details>

9. ¿Cuándo conviene una timing wheel en lugar de un árbol?
   <details><summary>Respuesta</summary>Cuando hay muchos timers que casi
   siempre se cancelan antes de vencer, como los timeouts de TCP: inserción y
   cancelación O(1), a costa de resolución menor en los timers lejanos.</details>

## Listo cuando

- [ ] `now_ns()` es monotónico y está calibrado.
- [ ] Se pueden programar timers de un disparo con precisión de microsegundos.
- [ ] Los logs llevan timestamp.

## Bibliografía

### Esencial

- **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual*,
  Vol. 3B, sección "Time-Stamp Counter"** (incluida la subsección *Invariant TSC*)
  y, en el capítulo del APIC (Vol. 3A), la sección del **timer del APIC y el modo
  TSC-deadline**.
- **Intel, *IA-PC HPET (High Precision Event Timers) Specification*, revisión
  1.0a** (2004). Registros, período en femtosegundos, comparadores y ruteo.
- **Intel, *8254 Programmable Interval Timer* (datasheet)**. Modos de operación
  y formato de la palabra de control.
- **OSDev Wiki: "Programmable Interval Timer", "HPET", "TSC", "APIC Timer",
  "CMOS" y "RTC"**.

### Complementaria

- **Robert Love, *Linux Kernel Development*, 3ª ed., capítulo "Timers and Time
  Management"**. Ticks, `HZ`, `jiffies`, tiempo real, timers del kernel y retardos.
- **Daniel P. Bovet, Marco Cesati, *Understanding the Linux Kernel*, 3ª ed.,
  capítulo "Timing Measurements"**. Recorrido por los dispositivos de tiempo de
  x86 (PIT, TSC, HPET, APIC) y cómo los usa Linux.
- **Documentación del kernel Linux: `Documentation/timers/` (en particular
  "hrtimers", "NO_HZ: Reducing Scheduling-Clock Ticks" y "Clock sources, Clock
  events, sched_clock() and delay timers")**. Diseño actual del subsistema de
  tiempo.
- **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual*,
  Vol. 2, entradas de `RDTSC`, `RDTSCP`, `LFENCE` y `CPUID`** (hojas `0x01`,
  `0x15`, `0x16`, `0x8000_0007`).

### Papers y artículos

- **Thomas Gleixner, Douglas Niehaus, "Hrtimers and Beyond: Transforming the
  Linux Time Subsystems"** (Ottawa Linux Symposium 2006). Origen de las
  abstracciones *clocksource* / *clockevent* y de los timers de alta resolución.
- **George Varghese, Anthony Lauck, "Hashed and Hierarchical Timing Wheels:
  Data Structures for the Efficient Implementation of a Timer Facility"**
  (SOSP 1987). La estructura de timers O(1) que usan Linux y muchos stacks TCP.
- **Gabriele Paoloni, "How to Benchmark Code Execution Times on Intel IA-32
  and IA-64 Instruction Set Architectures"** (Intel white paper, 2010). Cómo usar
  `rdtsc`/`rdtscp`/`cpuid`/`lfence` para medir sin errores de orden.

### Código para leer

- **Linux, `arch/x86/kernel/tsc.c`** (calibración del TSC contra PIT y HPET:
  `pit_calibrate_tsc` y sus vecinas), **`kernel/time/timer.c`** (timer wheel) y
  **`kernel/time/hrtimer.c`**.
- **xv6 (versión x86), `lapic.c`**: timer del LAPIC en modo periódico con
  cuenta fija, la versión más simple posible.
- **Crate `x86`**: envoltorios de `rdtsc`, `rdtscp` y MSR en Rust.

Bibliografía general del curso: [recursos.md](recursos.md).
