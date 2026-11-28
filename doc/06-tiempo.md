# 06 — Tiempo y timers

## Objetivo

Que el kernel sepa qué hora es y pueda esperar: un reloj monotónico con
resolución de nanosegundos, timers que disparan en el futuro, y `sleep`. El
scheduler lo usa para la preempción, TCP para las retransmisiones, y los
programas de usuario para `sleep` y para consultar la hora.

## Conceptos

Hay dos necesidades distintas, y conviene no mezclarlas:

- **Fuente de reloj** (*clocksource*): responde "¿cuánto tiempo pasó?".
- **Fuente de eventos** (*clockevent*): genera una interrupción en un momento dado.

Hardware disponible en x86:

| Dispositivo | Sirve como | Resolución | Comentario |
|---|---|---|---|
| PIT (8254) | Evento, calibración | ~838 ns por tick, 1 193 182 Hz | Siempre presente, lento de leer |
| RTC (CMOS) | Fecha y hora | 1 s | Para saber la fecha al arrancar |
| HPET | Reloj y evento | ≤ 100 ns | Frecuencia conocida, lectura por MMIO |
| Timer del LAPIC | Evento | Depende del bus | Uno por núcleo; hay que calibrarlo |
| TSC (`rdtsc`) | Reloj | Sub-nanosegundo | La lectura más barata; hay que calibrarlo |

- **TSC invariante**: en CPUs modernos el contador avanza a frecuencia constante
  sin importar los estados de energía. Se verifica con `CPUID` hoja
  `0x8000_0007`, bit 8 de `EDX`. Sin eso, el TSC no es confiable como reloj.
- **Modo TSC-deadline**: el timer del LAPIC dispara cuando el TSC alcanza un valor
  que escribís en un MSR. Evita recalibrar el timer y da precisión de un ciclo.
  Se detecta con `CPUID` hoja 1, bit 24 de `ECX`.
- **Tick periódico vs. tickless**: un kernel clásico interrumpe N veces por
  segundo. Uno *tickless* programa el timer solo para el próximo evento real. Empezar
  con tick periódico, que es más simple; tickless ahorra energía y es una mejora
  posterior.

## Pasos

1. **Leer el TSC** con `rdtsc` (o `rdtscp`, que además serializa e informa el
   núcleo). Verificar que es invariante.

2. **Calibrar el TSC**: medir cuántos ciclos pasan en un intervalo conocido.
   - Con el PIT: programar el canal 2 en modo de un disparo por, digamos, 10 ms,
     leer el TSC antes y después.
   - Con el HPET, si existe: más preciso.
   - Algunos CPUs informan la frecuencia directamente (`CPUID` hoja `0x15`), pero
     no hay que contar con eso; QEMU suele no reportarla.
   Repetir varias veces y quedarse con la mediana.

3. **Reloj monotónico**: `now_ns()` que convierte ciclos de TSC a nanosegundos.
   Para evitar una división en cada lectura, precalcular un multiplicador y un
   desplazamiento: `ns = (ciclos * mult) >> shift`, con producto de 128 bits.

4. **Calibrar el timer del LAPIC** contra el reloj recién construido, o usar el
   modo TSC-deadline si está disponible.

5. **Cola de timers**: una estructura ordenada por vencimiento (un `BinaryHeap` o
   `BTreeMap` alcanza al principio; una *timer wheel* si hay miles). El handler
   del timer ejecuta los vencidos y reprograma el hardware para el siguiente.

6. **`sleep(duración)`**: al principio, espera activa comparando `now_ns()`.
   Cuando exista el scheduler (etapa 07), bloquea la tarea y un timer la despierta.

7. **Fecha y hora** (opcional): leer el RTC por los puertos `0x70`/`0x71` al
   arrancar y sumar el reloj monotónico. Cuidado con el formato BCD y con leer
   durante una actualización.

8. **Timestamps en el log**: agregar `[segundos.microsegundos]` a cada línea.

## Cómo probarlo

- Imprimir la frecuencia calibrada del TSC y compararla con la del CPU del host
  (con `-enable-kvm -cpu host` debería coincidir).
- `sleep(1 s)` diez veces y comparar con un cronómetro, o con los timestamps que
  agrega el host: `cargo run | ts '%.s'`.
- Test: `now_ns()` nunca retrocede en un millón de lecturas.
- Programar mil timers con vencimientos aleatorios y verificar que disparan en orden.

## Errores típicos

- Medir tiempos en QEMU sin KVM: la emulación por software hace que el TSC y los
  timers tengan un comportamiento poco realista. Para cualquier medición, usar
  `-enable-kvm -cpu host`.
- Desbordamiento en la conversión de ciclos a nanosegundos por multiplicar en
  64 bits.
- Suponer que el TSC está sincronizado entre núcleos. En hardware moderno suele
  estarlo, pero hay que verificarlo al levantar cada núcleo (etapa 10).
- Usar el PIT como reloj leyendo su contador: es lento (E/S por puertos) y tiene
  solo 16 bits.

## Listo cuando

- [ ] `now_ns()` es monotónico y está calibrado.
- [ ] Se pueden programar timers de un disparo con precisión de microsegundos.
- [ ] Los logs llevan timestamp.
