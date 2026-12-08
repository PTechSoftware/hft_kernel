# Glosario

| Término | Significado |
|---|---|
| ABI | Convención binaria: cómo se pasan argumentos, qué registros se preservan |
| ACPI | Tablas del firmware que describen el hardware |
| AP | *Application Processor*: cualquier núcleo que no es el que arrancó el sistema |
| APIC | Controlador de interrupciones moderno; ver LAPIC e I/O APIC |
| BAR | Registro PCI que indica dónde están los registros de un dispositivo |
| BSP | *Bootstrap Processor*: el núcleo que arranca el sistema |
| Callee-saved | Registros que una función debe devolver intactos (`rbx`, `rbp`, `r12`–`r15`) |
| CR2 | Registro con la dirección que provocó el último page fault |
| CR3 | Registro con la dirección física de la tabla de páginas de nivel 4 |
| DMA | Acceso directo del dispositivo a la RAM, sin pasar por el CPU |
| ECAM | Acceso al espacio de configuración PCIe mapeado en memoria |
| EFER | MSR que habilita modo largo (`LME`), `syscall` (`SCE`) y el bit NX (`NXE`) |
| EOI | Aviso de fin de interrupción al controlador |
| False sharing | Dos núcleos escribiendo variables distintas que comparten línea de caché |
| Fault / trap / abort | Clases de excepción: se reintenta la instrucción, se continúa con la siguiente, o no se puede retomar |
| Frame | Bloque de memoria física, normalmente de 4 KiB |
| GDT | Tabla de segmentos; en 64 bits define sobre todo niveles de privilegio y el TSS |
| GSI | Número global de una entrada de interrupción en los I/O APIC |
| HPET | Timer de alta precisión, accedido por memoria |
| I/O APIC | Recibe interrupciones de dispositivos y las reparte entre núcleos |
| ICW | Palabras de inicialización del PIC 8259 (ICW1 a ICW4) |
| IDT | Tabla que asocia cada vector de interrupción con su handler |
| IF | Bit 9 de `RFLAGS`; en 0 el CPU no acepta interrupciones enmascarables |
| Interrupt gate / trap gate | Tipos de entrada de la IDT; la primera deshabilita interrupciones al entrar |
| IPI | Interrupción enviada de un núcleo a otro |
| IRQ | Línea de pedido de interrupción de un dispositivo |
| IST | Pilas alternativas definidas en el TSS para ciertas interrupciones |
| Jitter | Variabilidad de la latencia |
| LAPIC | Controlador de interrupciones local de cada núcleo, con su timer |
| LBA | Número de bloque lógico en un disco |
| MADT | Tabla ACPI con la lista de CPUs y controladores de interrupciones |
| MMIO | Registros de dispositivo accedidos como si fueran memoria |
| MSI / MSI-X | Interrupciones que el dispositivo envía directamente al LAPIC |
| MSR | Registros de configuración del CPU, leídos con `rdmsr` y escritos con `wrmsr` |
| NUMA | Arquitectura donde cada zócalo tiene memoria más cercana que el resto |
| PIC | Controlador de interrupciones antiguo (8259); el que usa hoy el proyecto |
| PIT | Timer antiguo (8254) de 1 193 182 Hz |
| Polling | Consultar el dispositivo en bucle en lugar de esperar una interrupción |
| Preempción | Quitarle el CPU a una tarea sin que lo ceda |
| Página | Bloque de memoria virtual |
| Quantum | Tiempo máximo que corre una tarea antes de ser desalojada |
| Red zone | 128 bytes debajo de `rsp` que la ABI deja usar sin moverlo; deshabilitada en el kernel |
| Ring 0 / ring 3 | Niveles de privilegio del kernel y del usuario |
| RSDP | Puntero raíz a las tablas ACPI |
| RSS | Reparto de paquetes entrantes en varias colas según un hash del flujo |
| Scancode | Código que envía el teclado al apretar (*make*) o soltar (*break*) una tecla |
| Selector | Valor de un registro de segmento: índice en la GDT, tabla y nivel de privilegio pedido (RPL) |
| SIPI | Interrupción que hace arrancar a un AP |
| SMI | Interrupción del firmware, invisible para el kernel |
| SMP | Multiprocesamiento simétrico: varios núcleos equivalentes |
| SPSC | Cola de un productor y un consumidor |
| Tickless | Kernel sin interrupción periódica de timer |
| TLB shootdown | Invalidar una entrada de TLB en los demás núcleos |
| TLB | Caché de traducciones de direcciones virtuales a físicas |
| Trampolín | Código breve que lleva al CPU de un modo o contexto a otro |
| TSC | Contador de ciclos del CPU, leído con `rdtsc` |
| TSS | Estructura con las pilas que usa el CPU al cambiar de privilegio |
| Unikernel | Kernel y aplicación compilados juntos, en un solo espacio de direcciones |
| Vector | Número (0–255) que identifica una interrupción en la IDT |
| VFS | Capa de abstracción común a todos los sistemas de archivos |
| virtio | Familia de dispositivos paravirtualizados para máquinas virtuales |
| Virtqueue | Cola compartida entre driver y dispositivo en virtio |
| Zero-copy | Procesar los datos en el buffer donde llegaron, sin copiarlos |
