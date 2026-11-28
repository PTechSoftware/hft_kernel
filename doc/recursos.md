# Recursos

Material de referencia, agrupado por tema. Los que están marcados como
"principal" son los que conviene tener abiertos durante la etapa correspondiente.

## General

- **Writing an OS in Rust** (Philipp Oppermann), `os.phil-opp.com` — principal
  para las etapas 01 a 04. El proyecto actual sigue su estructura; los capítulos
  que faltan aplicar son *Testing*, *Introduction to Paging*, *Paging
  Implementation*, *Heap Allocation*, *Allocator Designs* y *Async/Await*.
- **OSDev Wiki**, `wiki.osdev.org` — principal para todo lo que es hardware:
  APIC, ACPI, PCI, SMP, cada dispositivo. Desparejo en calidad, pero es la
  referencia más completa.
- **Operating Systems: Three Easy Pieces** (Arpaci-Dusseau), gratuito en línea —
  la mejor explicación conceptual de scheduling, memoria virtual y concurrencia.
- **xv6** (MIT), código y libro — un Unix completo en pocas miles de líneas.
  Ideal para ver cómo encajan procesos, syscalls y sistema de archivos.

## Arquitectura x86_64

- **Intel 64 and IA-32 Architectures Software Developer's Manual**, volumen 3
  (*System Programming Guide*) — la fuente definitiva sobre paginación,
  interrupciones, APIC, MSR y `syscall`. Se consulta, no se lee de corrido.
- **AMD64 Architecture Programmer's Manual**, volumen 2 — cubre lo mismo y en
  varios temas es más claro que el de Intel.
- **System V AMD64 ABI** — convención de llamadas: qué registros se preservan,
  alineación de pila. Necesaria para el cambio de contexto y las syscalls.

## Especificaciones

| Tema | Documento |
|---|---|
| ACPI | *ACPI Specification* (UEFI Forum) |
| UEFI | *UEFI Specification* |
| PCI | *PCI Local Bus* y *PCI Express Base Specification*; la wiki de OSDev alcanza para empezar |
| virtio | *Virtual I/O Device (VIRTIO) Specification* (OASIS) — principal para las etapas 13 y 14 |
| NVMe | *NVM Express Base Specification* |
| Limine | Documento del protocolo en el repositorio de Limine |
| ELF | *ELF-64 Object File Format* |

## Red

- **RFC** esenciales: 826 (ARP), 791 (IPv4), 792 (ICMP), 768 (UDP), 9293 (TCP,
  reemplaza al 793), 1071 (cálculo del checksum), 2131 (DHCP), 5681 (control de
  congestión).
- **TCP/IP Illustrated, Volume 1** (Stevens) — explica los protocolos con
  capturas reales.
- **smoltcp** — stack TCP/IP en Rust para `no_std`; útil como dependencia y como
  código para leer.
- **Manuales de las placas Intel** (*datasheets* de 8254x para e1000, 82599 para
  ixgbe) — describen cada registro.
- **ixy** (Universidad Técnica de Múnich) — driver de red en modo polling
  escrito para ser leído, con versión en Rust y artículo que lo explica.
- **DPDK** — referencia de la industria para redes por polling en espacio de usuario.

## Kernels en Rust para leer

- **Redox OS** — microkernel completo, de uso general.
- **Asterinas** y **Maestro** — kernels monolíticos de uso general con interfaz
  compatible con Linux; los más cercanos al camino propuesto acá.
- **Theseus** — diseño experimental de espacio de direcciones único.
- **Hermit** — unikernel.
- **rCore** y su tutorial — pensado para enseñanza.

## Concurrencia y rendimiento

- **What Every Programmer Should Know About Memory** (Drepper) — cachés, TLB y NUMA.
- **Is Parallel Programming Hard, And, If So, What Can You Do About It?**
  (McKenney), gratuito — sincronización y estructuras sin locks en profundidad.
- **Rust Atomics and Locks** (Mara Bos), gratuito en línea — atómicos y orden de
  memoria en Rust; principal para la etapa 08.
- Documentación del kernel Linux sobre `isolcpus`, `nohz_full` y el parche de
  tiempo real: describe los mismos problemas de la etapa 15 y cómo los resuelve
  un kernel de propósito general.

## Herramientas

- **QEMU**: `-d int` (traza de interrupciones), `-no-reboot`, `-s -S` (GDB),
  `-monitor stdio` con `info registers`, `info tlb`, `info mem`, `info pci`,
  `info lapic`.
- **GDB** con los símbolos del kernel.
- **Wireshark** sobre las capturas de `filter-dump`.
- **Bochs**: emulador más lento, con un depurador integrado muy estricto, que
  detecta errores que QEMU tolera.
- `objdump -d` y `readelf` para inspeccionar el binario.
