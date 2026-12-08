# Bibliografía y recursos del curso

Cada lección tiene al final su propia bibliografía, con capítulos concretos. Esta
página es la vista general: qué leer de base, en qué orden y dónde está cada
especificación.

Convenciones: **★** = esencial para el curso · *(gratis)* = disponible en línea
sin costo, de forma legal.

## Ruta de lectura sugerida

Si solo vas a leer una cosa por módulo, que sea esta:

| Momento | Lectura | Para qué |
|---|---|---|
| Antes de empezar | ★ Oppermann, *Writing an OS in Rust*, posts 1 a 7 | Entender el código que ya existe (lección 00) |
| Antes de empezar | ★ Bryant y O'Hallaron, *CSAPP*, caps. 3, 8 y 9 | Ensamblador x86-64, control de flujo excepcional, memoria virtual |
| Módulo II (memoria) | ★ OSTEP, caps. 13 a 23 (*Virtualization*, memoria) | Espacios de direcciones, paginación, TLB, asignación |
| Módulo III (interrupciones) | ★ Intel SDM Vol. 3A, capítulo del APIC + OSDev Wiki | Registros del LAPIC e I/O APIC |
| Módulo IV (concurrencia) | ★ OSTEP, parte *Concurrency* + ★ Bos, *Rust Atomics and Locks* | Locks, condiciones, atómicos y orden de memoria |
| Módulo VI (procesos) | ★ xv6 book, caps. 1 a 4 | Cómo encajan procesos, page tables y syscalls en un Unix real |
| Módulo VII (E/S) | ★ VIRTIO spec + ★ OSTEP, parte *Persistence* + Fall y Stevens, *TCP/IP Illustrated Vol. 1* | Drivers, sistemas de archivos, protocolos |
| Módulo VIII (rendimiento) | Drepper, *What Every Programmer Should Know About Memory* + Gregg, *Systems Performance* | Cachés, TLB, NUMA, metodología de medición |

## Libros de texto de sistemas operativos

- ★ **Remzi H. Arpaci-Dusseau y Andrea C. Arpaci-Dusseau, *Operating Systems:
  Three Easy Pieces*** (`ostep.org`, *gratis*). La mejor explicación conceptual
  de memoria virtual, scheduling, concurrencia y sistemas de archivos. Capítulos
  cortos con ejercicios y simuladores.
- ★ **Russ Cox, Frans Kaashoek y Robert Morris, *xv6: a simple, Unix-like
  teaching operating system*** (MIT, *gratis*, junto con el código). Un Unix
  completo en unas pocas miles de líneas. La versión actual es para RISC-V; los
  conceptos se trasladan directamente. Existe una edición anterior para x86.
- **Andrew S. Tanenbaum y Herbert Bos, *Modern Operating Systems***, 4.ª ed.
  (Pearson, 2014). Panorama amplio; buenos capítulos de E/S, multiprocesadores
  y seguridad.
- **Abraham Silberschatz, Peter B. Galvin y Greg Gagne, *Operating System
  Concepts***, 10.ª ed. (Wiley, 2018). El libro de texto clásico de grado.
- **Thomas Anderson y Michael Dahlin, *Operating Systems: Principles and
  Practice***, 2.ª ed. (Recursive Books, 2014). Muy bueno en concurrencia y en
  diseño de sistemas de archivos.
- **Maurice J. Bach, *The Design of the UNIX Operating System*** (Prentice
  Hall, 1986). Estructuras internas del Unix clásico: buffer cache, inodos,
  procesos. Sigue siendo la referencia para la lección 13.
- **John Lions, *Lions' Commentary on UNIX 6th Edition, with Source Code***
  (1977; reedición Peer-to-Peer, 1996). El código del Unix v6 comentado línea por línea.
- **Marshall Kirk McKusick, George V. Neville-Neil y Robert N. M. Watson, *The
  Design and Implementation of the FreeBSD Operating System***, 2.ª ed.
  (Addison-Wesley, 2014). Un kernel de producción explicado por sus autores.

## Kernels de producción (Linux)

- **Robert Love, *Linux Kernel Development***, 3.ª ed. (Addison-Wesley, 2010).
  Corto y claro: scheduler, syscalls, interrupciones, sincronización, timers,
  memoria, VFS.
- **Daniel P. Bovet y Marco Cesati, *Understanding the Linux Kernel***, 3.ª ed.
  (O'Reilly, 2005). Mucho más detallado; centrado en x86.
- **Mel Gorman, *Understanding the Linux Virtual Memory Manager*** (Prentice
  Hall, 2004, *gratis*). Asignador buddy, slab, tablas de páginas, reemplazo.
- **Jonathan Corbet, Alessandro Rubini y Greg Kroah-Hartman, *Linux Device
  Drivers***, 3.ª ed. (O'Reilly, 2005, *gratis*). PCI, interrupciones, DMA y
  mapeo de memoria desde el lado del driver.
- **Documentación del kernel Linux** (`docs.kernel.org`). En particular:
  `memory-barriers.txt`, *Unreliable Guide To Locking*, *CFS Scheduler*,
  *EEVDF Scheduler*, *NO_HZ: Reducing Scheduling-Clock Ticks*, la sección
  *x86-specific documentation* y *PCI Bus Subsystem*.

## Arquitectura x86_64 y programación a bajo nivel

- ★ **Intel, *Intel 64 and IA-32 Architectures Software Developer's Manual***,
  Vol. 3A–3D (*System Programming Guide*) y Vol. 2 (referencia de
  instrucciones), *gratis*. La fuente definitiva sobre paginación,
  interrupciones, APIC, MSR, `syscall`, arranque multiprocesador. Se consulta,
  no se lee de corrido. Citar siempre por título de capítulo: la numeración
  cambia entre ediciones.
- **AMD, *AMD64 Architecture Programmer's Manual***, Vol. 2 (*System
  Programming*) y Vol. 3 (instrucciones), *gratis*. Cubre lo mismo; en varios
  temas es más claro que el de Intel.
- ★ **Randal E. Bryant y David R. O'Hallaron, *Computer Systems: A Programmer's
  Perspective***, 3.ª ed. (Pearson, 2015). Caps. 3 (código máquina x86-64),
  7 (enlazado), 8 (control de flujo excepcional) y 9 (memoria virtual).
- **System V Application Binary Interface, AMD64 Architecture Processor
  Supplement** (*gratis*). Convención de llamadas, registros preservados,
  alineación de pila, red zone, formato ELF específico de x86-64.
- **John L. Hennessy y David A. Patterson, *Computer Architecture: A Quantitative
  Approach***, 6.ª ed. (Morgan Kaufmann, 2017). Jerarquía de memoria, coherencia,
  ejecución fuera de orden.
- **Daniel J. Sorin, Mark D. Hill y David A. Wood, *A Primer on Memory
  Consistency and Cache Coherence***, 2.ª ed. (Morgan & Claypool, 2020). Qué
  garantiza el hardware al compartir memoria entre núcleos.
- **John R. Levine, *Linkers and Loaders*** (Morgan Kaufmann, 1999). ELF,
  reubicaciones, cargadores: base de la lección 11.
- **Agner Fog, *Optimization manuals*** (`agner.org/optimize`, *gratis*):
  microarquitectura y latencias de instrucciones por modelo de CPU.

## Rust para sistemas

- ★ **Philipp Oppermann, *Writing an OS in Rust*** (`os.phil-opp.com`, *gratis*).
  Principal para las lecciones 00 a 04 y para la alternativa `async` de la 07.
- ★ **Mara Bos, *Rust Atomics and Locks*** (O'Reilly, 2023, *gratis* en
  `marabos.nl/atomics`). Atómicos, orden de memoria, construcción de spinlocks,
  canales y `Arc`. Principal para la lección 08.
- ***The Rustonomicon*** (*gratis*): `unsafe`, aliasing, `PhantomData`,
  representación en memoria.
- ***The Embedonomicon*** (*gratis*): binarios sin `std`, linker scripts, puntos
  de entrada.
- ***The Rust Reference***, sección *Inline assembly*, y ***The Rust Unstable
  Book*** (`custom_test_frameworks`, `abi_x86_interrupt`).
- **Jon Gjengset, *Rust for Rustaceans*** (No Starch, 2021). Rust intermedio y
  avanzado: `unsafe`, `no_std`, diseño de APIs.

## Especificaciones

| Tema | Documento | Lecciones |
|---|---|---|
| ACPI | *Advanced Configuration and Power Interface Specification* (UEFI Forum) | 05, 06, 12, 15 |
| UEFI | *Unified Extensible Firmware Interface Specification* (UEFI Forum) | 09, 13 (GPT) |
| Limine | *Limine Boot Protocol*, en el repositorio de Limine | 09, 10 |
| Multiboot2 | *Multiboot2 Specification* (GNU) | 09 (alternativa) |
| Multiprocesador | *Intel MultiProcessor Specification* v1.4 (histórica) | 10 |
| I/O APIC | *Intel 82093AA I/O Advanced Programmable Interrupt Controller* (hoja de datos) | 05 |
| HPET | *IA-PC HPET (High Precision Event Timers) Specification* 1.0a (Intel) | 06 |
| PCI | *PCI Local Bus Specification* 3.0 y *PCI Express Base Specification* (PCI-SIG) | 12 |
| IOMMU | *Intel Virtualization Technology for Directed I/O Architecture Specification* | 12 |
| virtio | *Virtual I/O Device (VIRTIO) Specification* v1.2 o posterior (OASIS) | 12, 13, 14 |
| NVMe | *NVM Express Base Specification* | 13 |
| FAT32 | *Microsoft FAT Specification* (`fatgen103`) | 13 |
| ELF | *Tool Interface Standard ELF Specification* + suplemento x86-64 de la ABI System V | 11 |
| UART | *PC16550D Universal Asynchronous Receiver/Transmitter with FIFOs* (hoja de datos TI) | 01 |
| e1000 | *PCI/PCI-X Family of Gigabit Ethernet Controllers Software Developer's Manual* (Intel 8254x) | 14 |
| PTP | IEEE 1588 *Precision Time Protocol* | 15 |

## Concurrencia y sincronización

- ★ **Paul E. McKenney, *Is Parallel Programming Hard, And, If So, What Can You
  Do About It?*** (*gratis*). Locks, RCU, estructuras sin locks, barreras.
- **Maurice Herlihy, Nir Shavit, Victor Luchangco y Michael Spear, *The Art of
  Multiprocessor Programming***, 2.ª ed. (Morgan Kaufmann, 2020).
- **Paul E. McKenney, *Memory Barriers: a Hardware View for Software Hackers***
  (2010, *gratis*). Por qué existen las barreras, desde el protocolo de coherencia.
- Papers clásicos:
  - E. W. Dijkstra, *Cooperating Sequential Processes* (1965).
  - C. A. R. Hoare, *Monitors: An Operating System Structuring Concept*, CACM 1974.
  - B. Lampson y D. Redell, *Experience with Processes and Monitors in Mesa*,
    CACM 1980 (por qué una variable de condición se espera en un `while`).
  - J. Mellor-Crummey y M. Scott, *Algorithms for Scalable Synchronization on
    Shared-Memory Multiprocessors*, ACM TOCS 1991 (locks MCS).
  - L. Sha, R. Rajkumar y J. Lehoczky, *Priority Inheritance Protocols*, IEEE
    Transactions on Computers 1990.
  - P. Sewell et al., *x86-TSO: A Rigorous and Usable Programmer's Model for x86
    Multiprocessors*, CACM 2010.

## Memoria

- D. E. Knuth, *The Art of Computer Programming*, Vol. 1, §2.5 *Dynamic Storage
  Allocation* (sistema buddy, listas libres).
- P. Denning, *Virtual Memory*, ACM Computing Surveys 1970.
- P. Wilson, M. Johnstone, M. Neely y D. Boles, *Dynamic Storage Allocation: A
  Survey and Critical Review*, IWMM 1995.
- J. Bonwick, *The Slab Allocator: An Object-Caching Kernel Memory Allocator*,
  USENIX Summer 1994; y J. Bonwick y J. Adams, *Magazines and Vmem*, USENIX 2001.
- J. Evans, *A Scalable Concurrent malloc(3) Implementation for FreeBSD* (jemalloc), BSDCan 2006.
- D. Leijen, B. Zorn y L. de Moura, *Mimalloc: Free List Sharding in Action*, APLAS 2019.
- A. Bhattacharjee y D. Lustig, *Architectural and Operating System Support for
  Virtual Memory*, Synthesis Lectures on Computer Architecture (2017).

## Scheduling y tiempo

- F. J. Corbató, M. Merwin-Daggett y R. C. Daley, *An Experimental Time-Sharing
  System*, AFIPS 1962 (origen de la cola multinivel).
- C. L. Liu y J. Layland, *Scheduling Algorithms for Multiprogramming in a Hard
  Real-Time Environment*, JACM 1973 (rate-monotonic y EDF).
- C. Waldspurger y W. Weihl, *Lottery Scheduling: Flexible Proportional-Share
  Resource Management*, OSDI 1994.
- I. Stoica y H. Abdel-Wahab, *Earliest Eligible Virtual Deadline First: A
  Flexible and Accurate Mechanism for Proportional Share Resource Allocation* (1995).
- G. Varghese y T. Lauck, *Hashed and Hierarchical Timing Wheels*, SOSP 1987.
- T. Gleixner y D. Niehaus, *Hrtimers and Beyond: Transforming the Linux Time
  Subsystems*, Ottawa Linux Symposium 2006.

## Almacenamiento y sistemas de archivos

- ★ OSTEP, parte *Persistence* (caps. 36 a 44).
- S. Kleiman, *Vnodes: An Architecture for Multiple File System Types in Sun
  UNIX*, USENIX Summer 1986 (el origen del VFS).
- M. K. McKusick, W. Joy, S. Leffler y R. Fabry, *A Fast File System for UNIX*,
  ACM TOCS 1984.
- M. Rosenblum y J. Ousterhout, *The Design and Implementation of a
  Log-Structured File System*, ACM TOCS 1992.
- R. Card, T. Ts'o y S. Tweedie, *Design and Implementation of the Second
  Extended Filesystem* (1994); y D. Poirier, *The Second Extended File System:
  Internal Layout* (*gratis*).
- D. Giampaolo, *Practical File System Design with the Be File System* (Morgan
  Kaufmann, 1999; PDF *gratis* del autor).

## Redes

- **RFC** esenciales: 826 (ARP), 791 (IPv4), 792 (ICMP), 768 (UDP), 9293 (TCP,
  reemplaza al 793), 1071 y 1624 (checksum), 1122 (requisitos para hosts),
  2131 (DHCP), 1035 (DNS), 5681 (control de congestión), 6298 (temporizador de
  retransmisión), 7323 (escala de ventana y timestamps), 2018 (SACK).
- ★ **Kevin R. Fall y W. Richard Stevens, *TCP/IP Illustrated, Volume 1: The
  Protocols***, 2.ª ed. (Addison-Wesley, 2011).
- **Gary R. Wright y W. Richard Stevens, *TCP/IP Illustrated, Volume 2: The
  Implementation*** (Addison-Wesley, 1995). El stack de BSD comentado línea por
  línea: la mejor guía para escribir uno propio.
- **W. Richard Stevens, Bill Fenner y Andrew M. Rudoff, *UNIX Network
  Programming, Volume 1***, 3.ª ed. (2003). La API de sockets desde el lado del usuario.
- V. Jacobson, *Congestion Avoidance and Control*, SIGCOMM 1988.
- J. Mogul y K. K. Ramakrishnan, *Eliminating Receive Livelock in an
  Interrupt-Driven Kernel*, ACM TOCS 1997 (la idea detrás de NAPI).
- **smoltcp**: stack TCP/IP en Rust para `no_std`; dependencia y código para leer.

## Rendimiento y baja latencia

- U. Drepper, *What Every Programmer Should Know About Memory* (2007, *gratis*).
- B. Gregg, *Systems Performance: Enterprise and the Cloud*, 2.ª ed.
  (Addison-Wesley, 2020). Metodología de medición.
- G. Tene, *How NOT to Measure Latency* (charla). *Coordinated omission* y por
  qué los promedios engañan; y la biblioteca HdrHistogram.
- *Intel 64 and IA-32 Architectures Optimization Reference Manual*.
- L. Rizzo, *netmap: A Novel Framework for Fast Packet I/O*, USENIX ATC 2012.
- A. Belay et al., *IX: A Protected Dataplane Operating System for High
  Throughput and Low Latency*, OSDI 2014.
- S. Peter et al., *Arrakis: The Operating System is the Control Plane*, OSDI 2014.
- A. Ousterhout et al., *Shenango: Achieving High CPU Efficiency for
  Latency-sensitive Datacenter Workloads*, NSDI 2019.
- K. Kaffes et al., *Shinjuku: Preemptive Scheduling for µsecond-scale Tail
  Latency*, NSDI 2019.
- P. Emmerich et al., *The Case for Writing Network Drivers in High-Level
  Programming Languages*, ANCS 2019 (el proyecto **ixy**, con versión en Rust).
- **DPDK**: referencia de la industria para redes por polling en espacio de usuario.

## Diseño de kernels: papers para leer con calma

- D. Ritchie y K. Thompson, *The UNIX Time-Sharing System*, CACM 1974.
- B. Lampson, *Hints for Computer System Design*, SOSP 1983.
- J. Saltzer, D. Reed y D. Clark, *End-to-End Arguments in System Design*, ACM TOCS 1984.
- J. Liedtke, *On µ-Kernel Construction*, SOSP 1995.
- D. Engler, F. Kaashoek y J. O'Toole, *Exokernel: An Operating System
  Architecture for Application-Level Resource Management*, SOSP 1995.
- G. Klein et al., *seL4: Formal Verification of an OS Kernel*, SOSP 2009.
- A. Baumann et al., *The Multikernel: A New OS Architecture for Scalable
  Multicore Systems*, SOSP 2009.
- S. Boyd-Wickizer et al., *An Analysis of Linux Scalability to Many Cores*, OSDI 2010.
- A. Madhavapeddy et al., *Unikernels: Library Operating Systems for the Cloud*, ASPLOS 2013.
- A. Levy et al., *Multiprogramming a 64 kB Computer Safely and Efficiently*
  (Tock), SOSP 2017.
- A. Baumann, J. Appavoo, O. Krieger y T. Roscoe, *A fork() in the road*, HotOS 2019.
- K. Boos, N. Liyanage, R. Ijaz y L. Zhong, *Theseus: an Experiment in Operating
  System Structure and State Management*, OSDI 2020.
- V. Narayanan et al., *RedLeaf: Isolation and Communication in a Safe Operating
  System*, OSDI 2020.

## Kernels en Rust para leer

- **Redox OS**: microkernel completo, de uso general.
- **Asterinas** y **Maestro**: kernels monolíticos de uso general con interfaz
  compatible con Linux; los más cercanos al camino propuesto acá.
- **Theseus**: diseño experimental de espacio de direcciones único.
- **Hermit**: unikernel.
- **rCore** y su tutorial: pensado para enseñanza.
- **Tock**: sistema operativo para microcontroladores, con buen uso del sistema de tipos.

## Cursos universitarios con material abierto

- **MIT 6.1810 *Operating System Engineering*** (antes 6.S081 y 6.828): labs
  sobre xv6 (page tables, traps, copy-on-write, locks, sistema de archivos, red).
  Sus labs son un excelente complemento de las lecciones 03, 08, 11, 13 y 14.
- **UW–Madison CS 537**: el curso de los autores de OSTEP, con proyectos sobre xv6.
- **Stanford CS 140 / CS 212**: proyectos sobre Pintos (threads, user programs,
  memoria virtual, sistema de archivos).
- **CMU 15-410 *Operating System Design and Implementation***: se escribe un
  kernel x86 desde cero; su material sobre depuración y concurrencia es muy bueno.
- **UC Berkeley CS 162**: también sobre Pintos, con buenas notas de clase.

## Herramientas

- **QEMU**: `-d int,cpu_reset` (traza de interrupciones y reinicios), `-no-reboot`,
  `-s -S` (GDB), `-monitor stdio` con `info registers`, `info tlb`, `info mem`,
  `info pci`, `info lapic`, `info pic`. Documentación en `qemu.org/docs`.
- **GDB** con los símbolos del kernel (*Debugging with GDB*, manual oficial), o
  **LLDB** desde VS Code como está configurado en el proyecto.
- **Wireshark** sobre las capturas de `filter-dump`.
- **Bochs**: emulador más lento, con un depurador integrado muy estricto, que
  detecta errores que QEMU tolera.
- `objdump -d`, `readelf` y `nm` para inspeccionar el binario.
- **OSDev Wiki** (`wiki.osdev.org`) y su foro: la referencia más completa sobre
  hardware de PC desde el punto de vista del que escribe un kernel. Desparejo en
  calidad: contrastar con la especificación cuando algo no cierra.
