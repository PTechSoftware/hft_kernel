# 12 — PCI y modelo de drivers

## Objetivo

Descubrir los dispositivos conectados, y tener la infraestructura común que
necesita cualquier driver: acceso a sus registros, interrupciones y memoria para
DMA. Es el paso previo a la placa de red y al disco.

## Conceptos

- **PCI / PCI Express**: bus donde cada dispositivo se identifica por
  bus:dispositivo:función y expone un *espacio de configuración* (256 bytes en
  PCI, 4096 en PCIe) con su fabricante, su modelo, su clase y sus recursos.
- **Acceso al espacio de configuración**:
  - Método antiguo, por puertos: se escribe la dirección en `0xCF8` y se lee o
    escribe el dato en `0xCFC`. Funciona siempre en x86.
  - ECAM (PCIe): todo el espacio mapeado en memoria; la dirección base está en
    la tabla ACPI `MCFG`.
- **BAR** (*Base Address Register*): cada dispositivo declara hasta seis regiones,
  de memoria (MMIO) o de puertos. Ahí viven sus registros.
- **Bus mastering y DMA**: el dispositivo lee y escribe la RAM directamente. El
  driver le pasa **direcciones físicas** de buffers que deben permanecer fijos.
- **Interrupciones**: tres mecanismos, de más viejo a más nuevo: línea compartida
  (INTx, vía I/O APIC), MSI y MSI-X. Con MSI el dispositivo genera la interrupción
  escribiendo en una dirección especial que va directo al LAPIC, con un vector
  propio por cola. Es lo que usan las placas de red.
- **Capabilities**: lista enlazada dentro del espacio de configuración que
  describe funciones opcionales (MSI, MSI-X, PCIe, las estructuras de virtio).

## Pasos

1. **Leer la configuración por puertos**:

   ```
   dirección = 1<<31 | bus<<16 | dispositivo<<11 | función<<8 | (offset & 0xFC)
   ```

   Escribirla en `0xCF8` y leer 32 bits de `0xCFC`. Un identificador de
   fabricante `0xFFFF` significa que no hay nada en esa posición.

2. **Enumerar**: recorrer buses, dispositivos (0–31) y funciones (0–7, solo si
   el bit 7 del tipo de cabecera indica multifunción). Seguir los puentes
   PCI-a-PCI. Guardar una lista de dispositivos con fabricante, modelo, clase y
   subclase. Comando `lspci` en la shell.

3. **Decodificar los BAR**: para conocer el tamaño, escribir todos unos, leer,
   y restaurar. Distinguir memoria de puertos y 32 de 64 bits (un BAR de 64 bits
   ocupa dos posiciones).

4. **Mapear MMIO**: función `map_mmio(dirección_física, tamaño)` que mapea en la
   región de dispositivos definida en la etapa 03, sin caché y sin ejecución.

5. **Acceso a registros**: usar siempre lecturas y escrituras volátiles
   (`read_volatile` / `write_volatile`, o el crate `volatile` que ya está en las
   dependencias). Una estructura por dispositivo con métodos por registro evita
   offsets sueltos por el código.

6. **Memoria para DMA**: un asignador que entregue frames contiguos, fijos, y
   devuelva tanto la dirección virtual como la física. Si el dispositivo solo
   maneja direcciones de 32 bits, los frames deben estar por debajo de 4 GiB.

7. **Habilitar el dispositivo**: en el registro de comando, activar el acceso a
   memoria (bit 1) y *bus master* (bit 2).

8. **MSI y MSI-X**: recorrer las capabilities, pedir vectores al asignador de la
   etapa 05, programar la dirección y el dato del mensaje. En MSI-X la tabla
   está en uno de los BAR.

9. **Modelo de drivers**: un trait `Driver` con `probe(dispositivo)` y un
   registro donde cada driver declara qué identificadores maneja. La enumeración
   llama al `probe` del que coincida.

10. **ECAM** (opcional al principio): acceso por memoria usando `MCFG`. Necesario
    para registros más allá del byte 256.

## Dispositivos útiles en QEMU

| Dispositivo | Fabricante:modelo | Opción de QEMU |
|---|---|---|
| virtio-net | `1AF4:1000` (transicional), `1AF4:1041` (moderno) | `-device virtio-net-pci` |
| virtio-blk | `1AF4:1001` (transicional), `1AF4:1042` (moderno) | `-device virtio-blk-pci` |
| Intel e1000 | `8086:100E` | `-device e1000` |
| Intel e1000e | `8086:10D3` | `-device e1000e` |
| NVMe | clase `01`, subclase `08` | `-device nvme` |
| AHCI (SATA) | clase `01`, subclase `06` | `-device ahci` |

## Cómo probarlo

- `lspci` en el kernel coincide con `info pci` del monitor de QEMU.
- Agregar `-device e1000` y verlo aparecer.
- Leer un registro conocido por MMIO: por ejemplo, la dirección MAC del e1000.

## Errores típicos

- Pasarle al dispositivo una dirección virtual en lugar de física.
- Olvidar activar *bus master*: el dispositivo acepta la configuración, pero
  nunca transfiere datos.
- Leer registros MMIO con accesos normales: el compilador puede eliminarlos o
  reordenarlos.
- Tratar un BAR de 64 bits como dos de 32.
- En máquinas reales con IOMMU activa, el DMA requiere configurar la IOMMU o
  deshabilitarla en el firmware.

## Listo cuando

- [ ] El kernel enumera los dispositivos PCI.
- [ ] Hay funciones comunes para MMIO, DMA e interrupciones MSI.
- [ ] Un driver se registra y recibe su dispositivo por `probe`.
