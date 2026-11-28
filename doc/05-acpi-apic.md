# 05 — ACPI y APIC

## Objetivo

Reemplazar el PIC 8259 por el sistema de interrupciones moderno: Local APIC (uno
por núcleo) e I/O APIC, descubiertos a través de las tablas ACPI. Es requisito
para multiprocesador, para un timer por núcleo y para las interrupciones MSI que
usan las placas de red.

## Conceptos

- **ACPI**: conjunto de tablas que deja el firmware para describir el hardware.
  Se parte del puntero raíz (RSDP), que lleva a la RSDT o XSDT, que lista las
  demás. Las que importan al principio:

| Tabla | Contenido | Para qué |
|---|---|---|
| MADT (`APIC`) | Lista de CPUs, I/O APICs y redirecciones de IRQ | Esta etapa y SMP |
| HPET | Dirección del timer de alta precisión | Etapa 06 |
| MCFG | Dirección base del espacio de configuración PCI Express | Etapa 12 |
| FADT | Puertos de energía, reloj PM | Apagado, calibración |

- **Local APIC (LAPIC)**: controlador de interrupciones dentro de cada núcleo.
  Recibe interrupciones, tiene su propio timer y envía interrupciones a otros
  núcleos (IPI). Se accede por memoria (por defecto en `0xFEE0_0000`) o, en modo
  x2APIC, por registros MSR.
- **I/O APIC**: recibe las líneas de interrupción de los dispositivos y las
  reenvía al LAPIC del núcleo que elijas, con el vector que elijas. Reemplaza al PIC.
- **GSI (Global System Interrupt)**: numeración de las entradas de los I/O APIC.
  Los IRQ antiguos no siempre coinciden: típicamente el timer (IRQ 0) está
  conectado al GSI 2. La MADT lo informa en las entradas *Interrupt Source Override*.
- **EOI**: con APIC se avisa el fin de la interrupción escribiendo en un registro
  del LAPIC, no en el PIC.

## Pasos

1. **Encontrar el RSDP**. Arrancando por BIOS (bootloader 0.9) hay que buscar la
   firma `"RSD PTR "` en la memoria entre `0xE0000` y `0xFFFFF` y en el área EBDA.
   El crate `acpi` lo hace y parsea las tablas; necesita que le implementes un
   trait para mapear memoria física, que con el offset de la etapa 03 es trivial.
   Vale la pena parsear la MADT a mano una vez para entender el formato.

2. **Parsear la MADT**: dirección del LAPIC, lista de CPUs (con su APIC ID),
   lista de I/O APICs (dirección y GSI base) y las redirecciones.

3. **Deshabilitar el PIC**: mantener el remapeo a los vectores 32–47 (para que
   una interrupción espuria no caiga sobre una excepción) y enmascarar todo
   escribiendo `0xFF` en los puertos `0x21` y `0xA1`.

4. **Habilitar el LAPIC**:
   - Mapear su página de registros (MMIO, sin caché) o activar x2APIC.
   - Registro de vector espurio (offset `0xF0`): poner el bit 8 (habilitar) y un
     vector, por convención `0xFF`.
   - Escribir un handler para el vector espurio, que no envía EOI.
   - EOI: escribir 0 en el offset `0xB0`.

5. **Configurar el I/O APIC**: se accede con dos registros, un selector
   (`IOREGSEL`, offset `0x00`) y una ventana de datos (`IOWIN`, offset `0x10`).
   Cada entrada de la tabla de redirección ocupa dos registros de 32 bits a
   partir del índice `0x10`. Redirigir el teclado (IRQ 1) a un vector y verificar
   que la shell sigue funcionando.

6. **Timer del LAPIC**: registros de divisor (`0x3E0`), cuenta inicial (`0x380`),
   cuenta actual (`0x390`) y la entrada LVT del timer (`0x320`). Su frecuencia
   depende del hardware, así que hay que calibrarlo contra un reloj conocido: eso
   es la etapa 06. Por ahora alcanza con hacerlo disparar periódicamente.

7. **Asignación de vectores**: reemplazar el enum `InterruptIndex` fijo por un
   pequeño asignador de vectores (del 48 en adelante, por ejemplo), y una tabla
   donde los drivers registren su handler. Lo vas a necesitar en la etapa 12.

8. **Handlers con número de vector**: `extern "x86-interrupt"` no informa qué
   vector se disparó. Para un despacho genérico hay que generar un stub por
   vector (con una macro o en ensamblador) que apile el número y salte a un
   handler común.

## Cómo probarlo

- Imprimir cantidad de CPUs e I/O APICs detectados; comparar con `-smp 4`.
- El teclado funciona con el PIC enmascarado.
- Un contador de ticks del timer del LAPIC avanza.
- `info lapic` e `info pic` en el monitor de QEMU (`-monitor stdio`, o Ctrl+Alt+2).

## Errores típicos

- Olvidar el EOI: llega una sola interrupción y nunca más.
- Enviar el EOI al PIC en lugar de al LAPIC.
- No aplicar las *Interrupt Source Overrides*: el timer PIT no llega porque está
  en el GSI 2, no en el 0.
- Polaridad o modo de disparo equivocados en la entrada del I/O APIC (los IRQ
  ISA son por flanco y activos en alto, salvo que la MADT diga otra cosa).
- Mapear los registros del APIC con caché habilitada.

## Listo cuando

- [ ] Las tablas ACPI se leen y se listan los CPUs.
- [ ] El PIC está enmascarado y teclado y timer llegan por APIC.
- [ ] Los drivers pueden pedir un vector y registrar un handler.
