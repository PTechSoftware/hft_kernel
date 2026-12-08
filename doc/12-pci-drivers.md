# 12 — PCI y modelo de drivers

> **Prerrequisitos:** lecciones 03 (paginación), 04 (heap), 05 (ACPI/APIC) · **Archivos que vas a tocar:** módulos nuevos `src/drivers/pci/`, `src/drivers/mod.rs`, `src/memory/` (MMIO y DMA), el asignador de vectores de la lección 05 · **Dificultad:** ★★☆

## Objetivos de aprendizaje

Al terminar vas a poder:

- Leer y escribir el espacio de configuración PCI por puertos y por ECAM, e interpretar la cabecera de tipo 0 y de tipo 1.
- Enumerar el bus recorriendo puentes y funciones múltiples.
- Decodificar los BAR (memoria/puertos, 32/64 bits, tamaño) y mapear MMIO con los atributos de caché correctos.
- Asignar memoria para DMA conociendo sus direcciones virtual y física.
- Programar interrupciones MSI y MSI-X con el formato de mensaje de x86.
- Escribir un modelo de drivers con `probe` que desacople la enumeración de los drivers concretos.

## Lectura previa

1. **OSDev Wiki, "PCI"** — layout del espacio de configuración y enumeración; es la referencia de bolsillo para toda la lección.
2. **Corbet, Rubini, Kroah-Hartman, *Linux Device Drivers* (3ª ed.), capítulo 12 "PCI Drivers"** — el modelo de `probe` y la tabla de identificadores, explicados desde el lado del driver.
3. **OSTEP, capítulo 36 "I/O Devices"** — polling vs. interrupciones vs. DMA, en diez páginas.
4. **OSDev Wiki, "PCI" sección "Message Signaled Interrupts"** (y el artículo "MSI") — antes del paso de MSI.

## Teoría

### Topología

PCI (y PCI Express, que mantiene el mismo modelo de software) es un árbol: el *host bridge* conecta el CPU con el bus 0, y los *puentes PCI-a-PCI* abren buses secundarios. Cada función se identifica por **bus:dispositivo.función** (BDF): 256 buses, 32 dispositivos por bus, 8 funciones por dispositivo. `lspci` en Linux muestra exactamente esta notación (`00:03.0`).

### Acceso al espacio de configuración

**Por puertos** (mecanismo #1, funciona siempre en x86, solo los primeros 256 bytes):

```
dirección = 1<<31 | bus<<16 | dispositivo<<11 | función<<8 | (offset & 0xFC)
out 0xCF8, dirección   ;  in 0xCFC → 32 bits
```

**ECAM** (PCIe): todo el espacio (4096 bytes por función) mapeado en memoria. La tabla ACPI `MCFG` da la base y el rango de buses de cada segmento:

```
dirección física = base + (bus << 20 | dispositivo << 15 | función << 12 | offset)
```

Un acceso a una función inexistente devuelve todos unos: Vendor ID `0xFFFF` significa "no hay nada".

### Cabecera común (tipo 0, dispositivos)

| Offset | Tamaño | Campo |
|---|---|---|
| `0x00` | 2 | Vendor ID |
| `0x02` | 2 | Device ID |
| `0x04` | 2 | Command |
| `0x06` | 2 | Status |
| `0x08` | 1 | Revision ID |
| `0x09` | 1 | Prog IF |
| `0x0A` | 1 | Subclass |
| `0x0B` | 1 | Class code |
| `0x0E` | 1 | Header type (bit 7 = multifunción; bits 0–6: 0 dispositivo, 1 puente PCI-PCI) |
| `0x10`–`0x24` | 6 × 4 | BAR0–BAR5 |
| `0x2C` | 2 | Subsystem Vendor ID |
| `0x2E` | 2 | Subsystem ID |
| `0x34` | 1 | Capabilities pointer (válido si Status bit 4 = 1) |
| `0x3C` | 1 | Interrupt line (IRQ legado, informativo) |
| `0x3D` | 1 | Interrupt pin (1 = INTA# … 4 = INTD#, 0 = ninguno) |

En los **puentes** (tipo 1) importan `0x18` (bus primario), `0x19` (bus secundario) y `0x1A` (bus subordinado): el bus secundario es el que hay que enumerar a continuación.

Bits del registro **Command** que vas a usar:

| Bit | Significado |
|---|---|
| 0 | Responder a accesos de E/S (puertos) |
| 1 | Responder a accesos de memoria (MMIO) |
| 2 | *Bus master*: el dispositivo puede iniciar DMA (y enviar MSI, que es una escritura a memoria) |
| 10 | Deshabilitar INTx |

Clases útiles: `0x01` almacenamiento (subclase `0x06` SATA/AHCI, `0x08` NVM/NVMe), `0x02` red (`0x00` Ethernet), `0x03` video, `0x06` puente (`0x04` PCI-PCI).

### BAR

| Bits | BAR de memoria | BAR de E/S |
|---|---|---|
| 0 | 0 | 1 |
| 1–2 | Tipo: `00` 32 bits, `10` 64 bits (usa también el BAR siguiente como parte alta) | — |
| 3 | Prefetchable | — |
| 4–31 | Dirección base (alineada a su tamaño) | Bits 2–31: puerto base |

Tamaño: con la decodificación de memoria desactivada en Command, escribir `0xFFFF_FFFF`, leer, restaurar el valor original; `tamaño = !(leído & !0xF) + 1` (para memoria). En un BAR de 64 bits, hacerlo en ambas mitades.

### Capabilities

Lista enlazada dentro del espacio de configuración: cada nodo empieza con `[ID: u8][siguiente: u8]`, y el primero lo indica el byte `0x34`.

| ID | Capability |
|---|---|
| `0x01` | Power Management |
| `0x05` | MSI |
| `0x09` | Específica del fabricante (virtio la usa para describir sus estructuras) |
| `0x10` | PCI Express |
| `0x11` | MSI-X |

### MSI y MSI-X en x86

Una interrupción MSI es **una escritura de 32 bits a memoria** que el chipset intercepta y entrega al LAPIC indicado. No hay líneas compartidas, ni I/O APIC, ni EOI al dispositivo: solo el EOI normal del LAPIC.

Dirección y dato del mensaje en x86:

```
dirección: 0xFEE0_0000 | (APIC ID destino << 12) | (RH << 3) | (DM << 2)
dato:      vector (bits 0–7) | modo de entrega (bits 8–10, 000 = fixed)
           | nivel (bit 14) | disparo (bit 15, 0 = flanco)
```

Con `RH = DM = 0` y modo fixed, el mensaje más simple es `addr = 0xFEE0_0000 | apic_id << 12`, `data = vector`.

**Capability MSI** (`0x05`):

| Offset | Campo |
|---|---|
| `+0x02` | Message Control: bit 0 habilitar; bits 1–3 vectores pedidos (log₂); bits 4–6 vectores otorgados; bit 7 soporta 64 bits; bit 8 enmascarado por vector |
| `+0x04` | Message Address (bajo) |
| `+0x08` | Message Address alto (si 64 bits) **o** Message Data (si 32 bits) |
| `+0x0C` | Message Data (si 64 bits) |

**Capability MSI-X** (`0x11`): hasta 2048 vectores, cada uno con su propio destino, y una tabla en memoria.

| Offset | Campo |
|---|---|
| `+0x02` | Message Control: bits 0–10 tamaño de tabla − 1; bit 14 enmascarar todo; bit 15 habilitar |
| `+0x04` | Table Offset (bits 3–31) / BIR (bits 0–2: qué BAR) |
| `+0x08` | PBA Offset / BIR (bits de pendientes) |

Cada entrada de la tabla MSI-X ocupa 16 bytes: dirección baja, dirección alta, dato y control (bit 0 = enmascarada). Las placas de red usan un vector por cola, y cada uno puede apuntar a un núcleo distinto: así se reparte la carga (y en la lección 15, se aíslan núcleos).

### MMIO y caché

Los registros de un dispositivo no son memoria: una lectura puede tener efectos (limpiar un bit de estado) y dos escrituras no pueden fusionarse. Por eso:

- Mapear con caché deshabilitada: flags `NO_CACHE` (PCD) y `WRITE_THROUGH` (PWT) en la entrada de página, más `NO_EXECUTE`. Con la PAT por defecto eso da memoria *uncacheable*.
- Acceder siempre con `read_volatile`/`write_volatile`, para que el compilador no elimine, combine ni reordene los accesos.
- En x86, los accesos a memoria UC no se reordenan entre sí, pero sí pueden reordenarse respecto de escrituras normales a RAM que el dispositivo va a leer por DMA: antes de "tocar el timbre" (escribir el registro que avisa al dispositivo), hace falta que los descriptores ya estén escritos. Una barrera (`fence(Release)` del lado del compilador, `sfence`/`mfence` si hay escrituras no temporales) lo garantiza.

### DMA

```
 CPU ──escribe descriptor──► RAM ◄──lee descriptor / buffer── dispositivo
  │                           ▲                                   │
  └──── escribe "timbre" (MMIO) ──────────────────────────────────┘
```

El dispositivo solo entiende **direcciones físicas**. Un buffer de DMA tiene que estar fijo (no se desmapea ni se mueve mientras el dispositivo lo usa), y si el dispositivo es de 32 bits, por debajo de 4 GiB. En x86 el DMA es coherente con la caché (el hardware hace *snooping*), así que no hace falta invalidar cachés a mano, a diferencia de muchas plataformas ARM.

Con una **IOMMU** (Intel VT-d, AMD-Vi) activa, el dispositivo ve direcciones de E/S que la IOMMU traduce: aísla los dispositivos entre sí y del kernel. QEMU no la emula salvo que la pidas (`-device intel-iommu`), así que podés ignorarla al principio.

## Práctica guiada

1. **Acceso a configuración por puertos.**

   ```rust
   pub struct PciAddr { pub bus: u8, pub dev: u8, pub func: u8 }

   pub fn read32(a: PciAddr, off: u8) -> u32 {
       let addr = 1u32 << 31 | (a.bus as u32) << 16 | (a.dev as u32) << 11
                | (a.func as u32) << 8 | (off as u32 & 0xFC);
       let _g = PCI_LOCK.lock();               // 0xCF8/0xCFC es un par: necesita lock
       unsafe {
           Port::<u32>::new(0xCF8).write(addr);
           Port::<u32>::new(0xCFC).read()
       }
   }
   ```

   Escribí también `read16`/`read8` (desplazando según `off & 3`) y `write32`. Detrás de un trait `ConfigAccess`, para poder cambiar a ECAM sin tocar el resto.

2. **Enumerar.** Recorrido recursivo desde el bus 0:

   ```
   scan_bus(b):
     para d en 0..32:
       si vendor(b,d,0) == 0xFFFF: seguir
       funciones = si header_type(b,d,0) & 0x80 { 0..8 } sino { 0..1 }
       para f en funciones:
         si vendor(b,d,f) == 0xFFFF: seguir
         registrar(b,d,f)
         si clase == 0x06 y subclase == 0x04: scan_bus(secundario(b,d,f))
   ```

   Guardá un `Vec<PciDevice>` con BDF, IDs, clase, subclase, prog IF y BAR decodificados. Agregá el comando `lspci`.

3. **Decodificar los BAR** como se explica en la teoría. Representalos con un enum:

   ```rust
   pub enum Bar {
       Memory { phys: u64, size: u64, prefetchable: bool, is64: bool },
       Io { port: u16, size: u32 },
       None,
   }
   ```

   Al encontrar un BAR de 64 bits, saltá el índice siguiente.

4. **Mapear MMIO.** `map_mmio(phys, size) -> VirtAddr` en la región de dispositivos de la lección 03, con `PRESENT | WRITABLE | NO_CACHE | WRITE_THROUGH | NO_EXECUTE`. Un asignador bump de direcciones virtuales alcanza: los mapeos de dispositivos casi nunca se liberan.

5. **Acceso a registros.** Una estructura por dispositivo con métodos por registro, en vez de offsets sueltos:

   ```rust
   pub struct Mmio { base: *mut u8 }
   impl Mmio {
       pub unsafe fn read32(&self, off: usize) -> u32 { self.base.add(off).cast::<u32>().read_volatile() }
       pub unsafe fn write32(&self, off: usize, v: u32) { self.base.add(off).cast::<u32>().write_volatile(v) }
   }
   ```

6. **Memoria para DMA.** Un asignador que entregue frames contiguos y fijos y devuelva ambas direcciones:

   ```rust
   pub struct DmaRegion { pub virt: VirtAddr, pub phys: PhysAddr, pub len: usize }
   pub fn dma_alloc(len: usize, below_4g: bool) -> Result<DmaRegion, OutOfMemory>;
   ```

   Si tenés el mapeo de toda la memoria física de la lección 03, `virt = offset + phys` y no hace falta mapear nada. Para contiguos grandes, el buddy de la lección 02 es la herramienta.

7. **Habilitar el dispositivo**: en Command, bit 1 (memoria) y bit 2 (*bus master*). Si vas a usar MSI, también el bit 10 (deshabilitar INTx).

8. **MSI y MSI-X.** Recorré las capabilities; preferí MSI-X si existe. Pedí vectores al asignador de la lección 05, registrá el handler, programá dirección y dato, y recién al final poné el bit de habilitar. En MSI-X, la tabla está en el BAR indicado por el BIR: mapeala con `map_mmio`.

9. **Modelo de drivers.**

   ```rust
   pub struct DeviceId { pub vendor: u16, pub device: u16 }

   pub trait PciDriver: Sync {
       fn name(&self) -> &'static str;
       fn ids(&self) -> &'static [DeviceId];
       fn probe(&self, dev: &PciDevice) -> Result<(), ProbeError>;
   }

   static DRIVERS: &[&dyn PciDriver] = &[&virtio_net::DRIVER, &e1000::DRIVER];
   ```

   Después de enumerar, para cada dispositivo se busca el primer driver cuyo `ids()` coincida y se llama a `probe`. El driver se queda con su dispositivo (MMIO, DMA, vectores) y se registra en la capa que corresponda (`NetDevice` en la lección 14, `BlockDevice` en la 13).

10. **ECAM** (opcional al principio): implementá `ConfigAccess` sobre la región de `MCFG` mapeada con `map_mmio`. Necesario para registros más allá del byte 256 (capabilities extendidas de PCIe).

## Dispositivos útiles en QEMU

| Dispositivo | Fabricante:modelo | Opción de QEMU |
|---|---|---|
| virtio-net | `1AF4:1000` (transicional), `1AF4:1041` (moderno) | `-device virtio-net-pci` |
| virtio-blk | `1AF4:1001` (transicional), `1AF4:1042` (moderno) | `-device virtio-blk-pci` |
| Intel e1000 | `8086:100E` | `-device e1000` |
| Intel e1000e | `8086:10D3` | `-device e1000e` |
| NVMe | clase `01`, subclase `08` | `-device nvme` |
| AHCI (SATA) | clase `01`, subclase `06` | `-device ahci` |

Con `-machine q35` tenés un chipset PCIe (con `MCFG` y ECAM); el `pc` por defecto emula el i440FX, solo PCI.

## Cómo probarlo

- `lspci` en el kernel coincide con `info pci` del monitor de QEMU.
- Agregar `-device e1000` y verlo aparecer; agregar dos y ver ambos.
- Con `-machine q35`, el resultado por ECAM coincide con el de puertos.
- Leer un registro conocido por MMIO: la dirección MAC del e1000 está en los registros `RAL0` (`0x5400`) y `RAH0` (`0x5404`); comparala con la que muestra `info network`.
- Una interrupción MSI llega al vector asignado: en el e1000, provocá una con el registro *Interrupt Cause Set*.

## Errores típicos

- Pasarle al dispositivo una dirección virtual en lugar de física.
- Olvidar activar *bus master*: el dispositivo acepta la configuración, pero nunca transfiere datos ni envía MSI.
- Leer registros MMIO con accesos normales: el compilador puede eliminarlos o reordenarlos.
- Mapear MMIO con caché habilitada: escrituras que no llegan, lecturas viejas.
- Tratar un BAR de 64 bits como dos de 32.
- Medir el tamaño de un BAR sin restaurar después el valor original.
- Usar el par `0xCF8`/`0xCFC` sin lock desde dos contextos: uno escribe la dirección y el otro lee el dato equivocado.
- Habilitar MSI antes de programar dirección y dato: la primera interrupción va a cualquier lado.
- En máquinas reales con IOMMU activa, el DMA requiere configurar la IOMMU o deshabilitarla en el firmware.

## Ejercicios

### Básicos

1. Hacé que `lspci` muestre nombres legibles de clase ("Ethernet controller", "SATA controller") con una tabla chica.
2. Imprimí todos los BAR de cada dispositivo con tipo y tamaño.
3. Listá las capabilities de cada dispositivo (ID y offset).

### Intermedios

1. Implementá ECAM y un test que compare los primeros 64 bytes de cada función leídos por ambos métodos.
2. Programá MSI-X en el virtio-net con un vector por cola, cada uno apuntando a un núcleo distinto (si ya tenés lección 10).
3. Escribí un driver mínimo del e1000 que solo lea la MAC y el estado del enlace (registro `STATUS`, `0x0008`, bit 1).

### Avanzados

1. Soportá *hot-plug* simulado: volvé a enumerar a pedido y detectá dispositivos nuevos agregados con `device_add` desde el monitor de QEMU.
2. Activá la IOMMU emulada (`-machine q35 -device intel-iommu`) y configurá una tabla de traducción que solo permita al dispositivo de red acceder a sus buffers.
3. Diseñá un "registro tipado" con el crate `volatile` o macros propias que impida escribir registros de solo lectura en tiempo de compilación.

## Autoevaluación

1. ¿Qué significa leer `0xFFFF` como Vendor ID?
   <details><summary>Respuesta</summary>Que no hay ninguna función en esa posición: el bus devuelve todos unos cuando nadie responde.</details>

2. ¿Por qué el acceso por puertos `0xCF8`/`0xCFC` necesita un lock?
   <details><summary>Respuesta</summary>Porque es una operación de dos pasos sobre un estado global (el registro de dirección); si otro contexto escribe otra dirección en el medio, la lectura devuelve el dato de otro dispositivo.</details>

3. ¿Cómo se calcula el tamaño de un BAR de memoria de 32 bits?
   <details><summary>Respuesta</summary>Escribiendo <code>0xFFFF_FFFF</code>, leyendo, enmascarando los 4 bits bajos de tipo, invirtiendo y sumando 1; después se restaura el valor original.</details>

4. ¿Por qué un dispositivo necesita *bus master* para enviar MSI?
   <details><summary>Respuesta</summary>Porque una MSI es una escritura a memoria iniciada por el dispositivo, igual que el DMA; sin <i>bus master</i> no puede iniciar transacciones.</details>

5. ¿Qué dirección y dato hay que programar para que una MSI llegue al vector 0x40 del núcleo con APIC ID 2?
   <details><summary>Respuesta</summary>Dirección <code>0xFEE0_2000</code> (<code>0xFEE0_0000 | 2 &lt;&lt; 12</code>), dato <code>0x0040</code> (modo fixed, flanco).</details>

6. ¿Qué ventajas tiene MSI-X sobre MSI?
   <details><summary>Respuesta</summary>Muchos más vectores (hasta 2048), cada uno con su propia dirección (y por lo tanto su propio núcleo destino) y enmascarable de forma individual, con la tabla en un BAR en lugar del espacio de configuración.</details>

7. ¿Por qué los registros MMIO se mapean sin caché y se acceden con `volatile`?
   <details><summary>Respuesta</summary>Sin caché, para que cada lectura y escritura llegue realmente al dispositivo; con <code>volatile</code>, para que el compilador no elimine, combine ni reordene accesos que tienen efectos.</details>

8. ¿Por qué en x86 no hace falta invalidar la caché antes de que un dispositivo lea un buffer por DMA?
   <details><summary>Respuesta</summary>Porque el DMA en x86 es coherente: el hardware hace <i>snooping</i> de las cachés del CPU. Lo que sí hace falta es el orden: que los datos estén escritos antes de avisar al dispositivo.</details>

## Listo cuando

- [ ] El kernel enumera los dispositivos PCI, incluyendo los que están detrás de puentes.
- [ ] Hay funciones comunes para MMIO, DMA e interrupciones MSI/MSI-X.
- [ ] Un driver se registra y recibe su dispositivo por `probe`.

## Bibliografía

### Esencial

- **OSDev Wiki**, artículos "PCI", "PCI Express" y "MSI" — layout, enumeración y formato de mensajes, con la precisión justa para implementar.
- **J. Corbet, A. Rubini, G. Kroah-Hartman**, *Linux Device Drivers*, 3ª ed. (O'Reilly, 2005, libre en línea), capítulos 9 "Communicating with Hardware", 10 "Interrupt Handling", 12 "PCI Drivers" y 15 "Memory Mapping and DMA" — el modelo de drivers de Linux, MMIO, barreras y DMA. Algunas APIs cambiaron; los conceptos no.
- **R. Arpaci-Dusseau, A. Arpaci-Dusseau**, *Operating Systems: Three Easy Pieces*, capítulo 36 "I/O Devices" — polling, interrupciones y DMA desde la teoría.

### Complementaria

- **PCI-SIG**, *PCI Local Bus Specification*, revisión 3.0 — capítulo de espacio de configuración y sección de MSI/MSI-X; la fuente primaria (de pago, pero suele encontrarse en bibliotecas universitarias).
- **PCI-SIG**, *PCI Express Base Specification* — ECAM, capabilities extendidas.
- **R. Budruk, D. Anderson, T. Shanley**, *PCI Express System Architecture* (MindShare / Addison-Wesley, 2003) — la explicación más legible de PCIe, incluido el espacio de configuración y las interrupciones.
- **Intel**, SDM Vol. 3A, capítulo "Advanced Programmable Interrupt Controller (APIC)", sección "Message Signalled Interrupts" — formato de dirección y dato de MSI en x86.
- **Intel**, *Virtualization Technology for Directed I/O (VT-d) Architecture Specification* — cuando quieras usar la IOMMU.
- **PCI ID Repository** (`pci-ids.ucw.cz`) — base de datos de fabricantes y modelos, la misma que usa `lspci`.
- **Intel**, *PCI/PCI-X Family of Gigabit Ethernet Controllers Software Developer's Manual* (8254x) — registros del e1000 para los ejercicios.

### Papers y artículos

- **P. Emmerich et al.**, "The Case for Writing Network Drivers in High-Level Programming Languages", ANCS 2019 — drivers de red (incluido uno en Rust) escritos para ser leídos; muestra MMIO y DMA sin capas.
- **J. Mogul, K. K. Ramakrishnan**, "Eliminating Receive Livelock in an Interrupt-Driven Kernel", ACM TOCS 15(3), 1997 — por qué un driver no puede depender solo de interrupciones; prepara la lección 14.
- **M. Ben-Yehuda et al.**, "The Price of Safety: Evaluating IOMMU Performance", Ottawa Linux Symposium 2007 — cuánto cuesta aislar dispositivos con la IOMMU.

### Código para leer

- **Linux**: `drivers/pci/probe.c` (enumeración) y `drivers/pci/msi/` (MSI/MSI-X).
- **ixy** (`github.com/emmericp/ixy`) y su versión en Rust **ixy.rs** — inicialización PCI, mapeo de BAR y DMA en pocos cientos de líneas.
- **Redox OS**: `pcid`, el servicio de enumeración PCI, escrito en Rust.
- **virtio-drivers** (crate de Rust) — capa de transporte PCI de virtio, útil para la lección 14.

Ver también [recursos.md](recursos.md) y el glosario en [glosario.md](glosario.md).
