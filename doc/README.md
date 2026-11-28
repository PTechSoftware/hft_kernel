# Hoja de ruta de kernel_ptechos

Esta carpeta es el plan de desarrollo del kernel: qué componentes faltan, en qué
orden conviene hacerlos y cómo encarar cada uno. Cada archivo es una etapa. Están
numerados en el orden recomendado, porque cada etapa usa lo que dejó la anterior.

## Dónde está parado el proyecto hoy

| Componente | Estado | Dónde |
|---|---|---|
| Arranque con `bootloader` 0.9 (BIOS) | Hecho | [Cargo.toml](../Cargo.toml) |
| Salida por pantalla VGA en modo texto | Hecho | [vga.rs](../src/drivers/vga_drivers/vga.rs) |
| GDT + TSS con pila para double fault | Hecho | [gdt.rs](../src/processor/gdt.rs) |
| IDT con todas las excepciones | Hecho, con detalles a corregir | [idt.rs](../src/processor/idt.rs) |
| PIC 8259, timer y teclado PS/2 | Hecho | [idt.rs](../src/processor/idt.rs) |
| Shell mínima | Hecho, sin parser | [shell.rs](../src/shell.rs) |
| Puerto serie, logging, tests | Falta (`uart_16550` está en dependencias pero no se usa) | — |
| Memoria (frames, paginación, heap) | Falta, módulo vacío | [memory/mod.rs](../src/memory/mod.rs) |
| Tareas y scheduler | Falta, módulo vacío | [execution/mod.rs](../src/execution/mod.rs) |
| ACPI, APIC, timers de precisión | Falta | — |
| Multiprocesador (SMP) | Falta | — |
| Modo usuario y syscalls | Falta (la GDT ya tiene los segmentos de ring 3) | — |
| PCI, drivers de disco y de red | Falta | — |
| Stack de red | Falta | — |

En resumen: tenés lo que cubre la primera mitad de la serie *Writing an OS in Rust*
(hasta interrupciones de hardware). Lo que sigue es memoria, y casi todo lo demás
depende de ella.

## Orden recomendado

| # | Etapa | Por qué va acá |
|---|---|---|
| 01 | [Base: serie, logging, tests y correcciones](01-base-debug-y-tests.md) | Sin salida serie ni tests, depurar todo lo demás es a ciegas |
| 02 | [Memoria física](02-memoria-fisica.md) | Todo lo que sigue necesita pedir frames |
| 03 | [Paginación y memoria virtual](03-paginacion.md) | Necesaria para mapear heap, pilas y dispositivos |
| 04 | [Heap del kernel](04-heap.md) | Habilita `Box`, `Vec`, `Arc`: sin esto no hay listas de tareas ni buffers de red |
| 05 | [ACPI y APIC](05-acpi-apic.md) | El PIC no sirve para multiprocesador ni para MSI |
| 06 | [Tiempo y timers](06-tiempo.md) | El scheduler y TCP necesitan un reloj confiable |
| 07 | [Tareas y scheduler](07-scheduler.md) | Ya hay heap (pilas) y timer (preempción) |
| 08 | [Sincronización](08-sincronizacion.md) | Aparece en cuanto hay más de una tarea |
| 09 | [Arranque moderno: UEFI y framebuffer](09-arranque-moderno.md) | Requisito práctico para SMP y hardware real |
| 10 | [Multiprocesador (SMP)](10-smp.md) | Necesita APIC, scheduler y locks correctos |
| 11 | [Modo usuario y syscalls](11-userspace-syscalls.md) | Procesos aislados: lo que lo convierte en un sistema de uso general |
| 12 | [PCI y modelo de drivers](12-pci-drivers.md) | Puerta de entrada a placas de red y discos |
| 13 | [Almacenamiento y sistema de archivos](13-almacenamiento-fs.md) | Para cargar programas desde disco; el VFS además sirve de base a los sockets |
| 14 | [Red](14-red.md) | Driver de placa + protocolos + sockets |
| 15 | [Rendimiento y baja latencia](15-baja-latencia.md) | Opcional: medir y afinar cuando lo anterior funciona |

Además: [recursos.md](recursos.md) con bibliografía y [glosario.md](glosario.md).

## Mapa de dependencias

```
01 base ──► 02 mem. física ──► 03 paginación ──► 04 heap ─┬─► 07 scheduler ──► 08 sync ─┬─► 10 SMP
                                                          │         ▲                   │
                                                          ├─► 05 ACPI/APIC ──► 06 tiempo│
                                                          │         │                   └─► 11 userspace
                                                          │         ▼
                                                          └─► 12 PCI ──► 13 disco/FS
                                                                    └──► 14 red
09 arranque moderno: en cualquier momento después de 04, pero antes de 10
15 rendimiento: opcional, al final
```

Lo único estrictamente lineal es 01 → 02 → 03 → 04. Después hay libertad. Dos
variantes razonables:

- **Llegar antes a programas de usuario**: saltear 09 y 10 por ahora e ir
  08 → 11 con un solo núcleo. Vas a tener que revisar el punto de entrada de las
  syscalls cuando agregues SMP, pero ves procesos corriendo mucho antes.
- **Llegar antes a red**: 04 → 05 → 06 → 12 → 14, con el stack de red sondeando
  desde el bucle principal, y volver al scheduler después.

## Tipo de kernel

El objetivo es un sistema operativo **de uso general**: un kernel monolítico con
procesos aislados en ring 3, syscalls, sistema de archivos y red, al estilo de un
Unix chico. Todas las etapas de la 01 a la 14 forman parte de ese objetivo. La 15
(afinación de rendimiento y latencia) es un extra para después.

Dos decisiones de diseño que conviene ir pensando, aunque recién pesan en la
etapa 11:

- **Interfaz de syscalls**: propia, o compatible con Linux. La compatible es más
  trabajo, pero permite correr programas ya compilados (con `musl` estático) sin
  portar nada. Se puede empezar con una propia y mínima.
- **"Todo es un archivo"**: si consola, archivos, tuberías y sockets comparten la
  misma interfaz de descriptores, el VFS de la etapa 13 pasa a ser la pieza
  central del kernel. Es el modelo Unix y el más documentado.

## Cómo usar cada documento

Todos tienen la misma estructura:

1. **Objetivo**: qué queda funcionando al terminar.
2. **Conceptos**: lo que hay que entender antes de escribir código.
3. **Pasos**: el orden de implementación, de lo más simple a lo más completo.
4. **Cómo probarlo**: una verificación concreta.
5. **Errores típicos**: lo que suele salir mal.
6. **Listo cuando**: criterio para pasar a la etapa siguiente.

Regla general: en cada etapa hacé primero la versión más tonta que funcione
(asignador que nunca libera, scheduler round-robin, red por polling) y recién
después la mejorás. La versión simple te sirve además como referencia para
comparar si más adelante medís rendimiento.
