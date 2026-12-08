# 09 — Arranque moderno: UEFI y framebuffer

> **Prerrequisitos:** lecciones [03](03-paginacion.md) y [04](04-heap.md); conviene haber hecho la [05](05-acpi-apic.md) para valorar recibir el RSDP · **Archivos que vas a tocar:** [main.rs](../src/main.rs), [Cargo.toml](../Cargo.toml), [x86_64-hft.json](../x86_64-hft.json), [.cargo/config.toml](../.cargo/config.toml), [rust-toolchain.toml](../rust-toolchain.toml), nuevo script de linker, [vga.rs](../src/drivers/vga_drivers/vga.rs), [README.md](../README.md), tareas de [.vscode/](../.vscode/tasks.json) · **Dificultad:** ★★☆

## Objetivos de aprendizaje

Al terminar vas a poder:

- Describir qué hace el firmware antes de llegar a tu kernel, tanto en BIOS
  como en UEFI, y en qué estado (modo, paginación, pila) te entrega el CPU.
- Explicar el modelo de UEFI: aplicaciones PE32+, *boot services* frente a
  *runtime services*, `ExitBootServices` y el mapa de memoria.
- Arrancar el kernel con Limine: enlazarlo en la mitad alta, declarar
  *requests* y leer las respuestas.
- Aislar todo lo que depende del bootloader detrás de una estructura propia.
- Escribir una consola de texto sobre un framebuffer de píxeles.

## Lectura previa

1. **OSDev Wiki**, páginas *UEFI* y *Higher Half Kernel*. — Panorama corto del
   firmware moderno y de por qué el kernel vive en `0xFFFF_FFFF_8000_0000`.
2. **Protocolo de arranque de Limine** (`PROTOCOL.md` en el repositorio de
   Limine), secciones generales, *Base Revision*, y los requests de memoria,
   HHDM, framebuffer, RSDP y MP. — Es el contrato con el que vas a programar.
3. **UEFI Specification**, capítulo *Services — Boot Services*, entradas de
   `GetMemoryMap` y `ExitBootServices`. — Aunque uses Limine, conviene saber qué
   hace por vos.

## Teoría

### Por qué hace falta

El proyecto usa `bootloader` 0.9 con `bootimage`. Es la combinación ideal para
aprender, pero tiene límites:

- Solo arranca por BIOS. Las máquinas actuales son UEFI, muchas sin modo de
  compatibilidad (CSM).
- El modo texto VGA en `0xb8000` no existe bajo UEFI: hay un framebuffer de
  píxeles y el texto lo dibuja el kernel.
- No entrega el RSDP de ACPI (hay que buscarlo en memoria, lo que solo funciona
  en BIOS) ni arranca los demás núcleos.
- Está atado a una versión vieja del toolchain; por eso el proyecto fija
  `nightly-2026-01-14` y `bootimage 0.10.3` en
  [rust-toolchain.toml](../rust-toolchain.toml).

No es urgente: las etapas 01 a 08 se hacen sin problema con lo actual. Conviene
migrar antes de SMP (etapa 10) y obligatoriamente antes de probar en una máquina
real.

### El camino por BIOS (lo que hace hoy `bootloader` 0.9)

```
encendido → firmware BIOS (POST) → lee el sector 0 del disco (MBR, 512 bytes,
firma 0x55AA) → lo carga en 0x7C00 y salta, en modo real de 16 bits
  → el bootloader carga el resto de sí mismo y el kernel
  → modo protegido (CR0.PE) → arma tablas de páginas → CR4.PAE, EFER.LME,
    CR3, CR0.PG → modo largo de 64 bits → salta a `_start`
```

Toda esa transición la escribió el autor del crate `bootloader`. Tu kernel
recibe un CPU en modo largo, con paginación y una pila.

### El camino por UEFI

UEFI es un firmware con su propio entorno de ejecución:

- El firmware ya está en modo largo (en x86_64) con un mapeo identidad de la
  memoria. No hay modo real que atravesar.
- Ejecuta **aplicaciones UEFI**: binarios PE32+ (formato de Windows) que lee de
  la *EFI System Partition*, una partición FAT. El cargador por defecto en medios
  removibles es `\EFI\BOOT\BOOTX64.EFI`.
- La aplicación recibe un puntero a la *System Table*, desde donde accede a:
  - **Boot services**: asignar memoria, leer archivos, protocolos como GOP
    (*Graphics Output Protocol*, el framebuffer). Solo existen hasta que se
    llama a `ExitBootServices`.
  - **Runtime services**: hora, variables NVRAM, reinicio. Siguen disponibles
    después, con restricciones.
  - **Configuration tables**: entre ellas, el RSDP de ACPI identificado por un
    GUID. Por eso bajo UEFI no hace falta buscarlo en memoria.
- Para tomar el control, el cargador pide el mapa de memoria (`GetMemoryMap`,
  que devuelve una `MapKey`) y llama a `ExitBootServices` con esa clave. Si el
  mapa cambió en el medio (por ejemplo, porque asignaste memoria para imprimir),
  la llamada falla y hay que repetir. A partir de ahí el firmware ya no maneja
  ni la memoria ni los dispositivos.

### Las opciones

| Opción | Ventajas | Contras |
|---|---|---|
| `bootloader` 0.11 | Mismo ecosistema, BIOS y UEFI, `BootInfo` con framebuffer y RSDP | No arranca los otros núcleos; cambia la forma de compilar (crate aparte con `build.rs`) |
| Limine | BIOS y UEFI, entrega mapa de memoria, framebuffer, RSDP, mapeo de memoria física, **y arranca los demás núcleos** | Bootloader externo, hay que armar la imagen ISO o de disco |
| UEFI directo (crate `uefi`) | Control total, sin intermediarios | Tenés que hacer todo: salir de los servicios de arranque, armar las tablas de páginas, saltar al kernel |
| Multiboot2 (GRUB) | Estándar maduro | Entrega el CPU en modo protegido de 32 bits: el paso a modo largo es tuyo |

**Recomendación: Limine.** La razón principal es SMP: arrancar los núcleos
secundarios a mano exige un trampolín en modo real de 16 bits, y Limine te los
entrega ya en modo largo, con su propia pila, esperando una dirección a la cual
saltar. Podés escribir el trampolín después, como ejercicio, sin que bloquee el
resto del proyecto.

### El protocolo de Limine

El kernel es un ELF de 64 bits. En lugar de recibir una estructura como
argumento, **declara pedidos** (*requests*): estructuras estáticas con un
identificador mágico que el bootloader busca en la imagen, y en las que escribe un
puntero a la respuesta antes de saltar al kernel.

```rust
use limine::request::{FramebufferRequest, HhdmRequest, MemoryMapRequest, RsdpRequest, MpRequest};
use limine::BaseRevision;

#[used] #[unsafe(link_section = ".requests")]
static BASE_REVISION: BaseRevision = BaseRevision::new();

#[used] #[unsafe(link_section = ".requests")]
static MEMMAP: MemoryMapRequest = MemoryMapRequest::new();

#[used] #[unsafe(link_section = ".requests")]
static HHDM: HhdmRequest = HhdmRequest::new();
// ... FramebufferRequest, RsdpRequest, MpRequest

#[unsafe(no_mangle)]
extern "C" fn kmain() -> ! {
    assert!(BASE_REVISION.is_supported());
    let offset = HHDM.get_response().unwrap().offset();
    // ...
}
```

Los nombres exactos de tipos y métodos dependen de la versión del crate
`limine`; tomalos de su documentación. `#[used]` impide que el enlazador los
descarte por no estar referenciados.

Lo que conviene pedir:

| Request | Te da | Reemplaza a |
|---|---|---|
| Memory map | Regiones con tipo (usable, reservada, ACPI reclamable, ACPI NVS, defectuosa, reclamable del bootloader, kernel y módulos, framebuffer) | `boot_info.memory_map` |
| HHDM (*higher half direct map*) | Offset donde está mapeada toda la memoria física | `physical_memory_offset` de la lección 03 |
| Framebuffer | Dirección, ancho, alto, *pitch*, bits por píxel, máscaras de color | El buffer VGA |
| RSDP | Dirección del RSDP | La búsqueda en `0xE0000`–`0xFFFFF` |
| MP | Lista de núcleos y un campo donde escribir a dónde saltar | El trampolín INIT–SIPI–SIPI |
| Module | Archivos adicionales cargados en memoria | `include_bytes!` del initrd (lección 13) |

Estado al entrar al kernel: modo largo, interrupciones deshabilitadas, una pila
válida, la HHDM y el kernel mapeados según el protocolo. La GDT y la IDT son las
del bootloader: hay que cargar las tuyas cuanto antes (ya lo hacés en
[gdt.rs](../src/processor/gdt.rs) e [idt.rs](../src/processor/idt.rs)). La
memoria marcada como *bootloader reclamable* contiene las respuestas y las
tablas de páginas actuales: no se puede reutilizar hasta haberlas copiado o
reemplazado.

### Kernel en la mitad alta

Se enlaza el kernel en los 2 GiB superiores del espacio (`0xFFFF_FFFF_8000_0000`).
Así queda toda la mitad baja libre para procesos de usuario (lección 11) y la
mitad alta es idéntica en todos los espacios de direcciones. Requisitos:

- **Script de linker** que fije la dirección base y separe secciones con
  permisos distintos (`.text` ejecutable, `.rodata` solo lectura, `.data`/`.bss`
  lectura y escritura), cada una alineada a página, más la sección `.requests`.
  Limine mapea cada segmento `PT_LOAD` con los permisos del ELF.
- **Modelo de código `kernel`** en el target (`"code-model": "kernel"`): le dice
  al compilador que todo el código y los datos estáticos están en los 2 GiB
  superiores, donde las direcciones caben en un inmediato de 32 bits con signo.
  Con el modelo por defecto el enlazador falla con errores de *relocation
  truncated*. Se suele acompañar con `"relocation-model": "static"`.

### Framebuffer

Un framebuffer lineal es una matriz de píxeles en memoria. Para el píxel
`(x, y)` con 32 bits por píxel:

```
offset = y * pitch + x * 4        // pitch: bytes por fila, puede ser > ancho*4
```

El formato del color sale de las máscaras (posición y tamaño de R, G y B); no
asumas BGR. Para texto, una fuente bitmap de 8×16 (por ejemplo en formato PSF,
*PC Screen Font*) embebida con `include_bytes!`: cada carácter son 16 bytes y
cada bit es un píxel encendido o apagado.

Rendimiento: el framebuffer suele mapearse como memoria no cacheable (o
*write-combining* si se configura el PAT), y **leer** de él es muy lento. Por eso
el scroll no se hace copiando el framebuffer sobre sí mismo: se mantiene una
grilla de caracteres en RAM (o un *back buffer*) y se redibuja, o se escribe
siempre desde RAM hacia el framebuffer.

### Firmware para QEMU

QEMU usa SeaBIOS por defecto. Para UEFI se usa **OVMF**, la compilación de EDK2
para máquinas virtuales (paquete `ovmf` en Ubuntu). Según la versión del paquete
viene como un archivo único (`/usr/share/ovmf/OVMF.fd`, se pasa con `-bios`) o
dividido en código y variables (`OVMF_CODE*.fd` y `OVMF_VARS*.fd` bajo
`/usr/share/OVMF/`, que se pasan como dos `-drive if=pflash`, el de variables
copiado a un archivo escribible).

## Práctica guiada

1. **Abstraer lo que hoy viene de `BootInfo`**. Definí una estructura propia en
   `src/boot.rs`:

   ```rust
   pub struct BootData {
       pub memory_map: &'static [MemoryRegion],   // tipo propio, no del bootloader
       pub phys_offset: u64,
       pub rsdp: Option<PhysAddr>,
       pub framebuffer: Option<FramebufferInfo>,
       pub cpus: &'static [CpuInfo],
   }
   ```

   Hacelo **antes de cambiar de bootloader**, con una implementación que
   traduzca desde `bootloader` 0.9. Así el cambio de bootloader toca un único
   archivo y podés comparar ambos arranques.

2. **Consola abstracta**: un trait `Console` con `write_str`, implementado por
   el driver VGA actual y por el puerto serie. `print!` escribe en la consola
   activa (o en todas). Cuando llegue el framebuffer será una implementación más.

3. **Migrar el arranque**:
   - Agregar el crate `limine` y quitar `bootloader` y `bootimage`.
   - Script de linker propio (por ejemplo `linker-x86_64.ld`) con base en
     `0xFFFF_FFFF_8000_0000`, pasado en [.cargo/config.toml](../.cargo/config.toml)
     con `-C link-arg=-T...`.
   - En [x86_64-hft.json](../x86_64-hft.json): `"code-model": "kernel"` y
     `"relocation-model": "static"`.
   - Punto de entrada nuevo, `kmain`, con los requests.
   - Configuración de Limine (`limine.conf`; en versiones anteriores,
     `limine.cfg`) con la ruta del kernel y el protocolo `limine`.
   - Script que arme la imagen: ISO con `xorriso` y los binarios de Limine para
     BIOS y UEFI, siguiendo el ejemplo del repositorio de Limine. Reemplazá el
     runner de `bootimage` por ese script.
   - Actualizar [README.md](../README.md), los scripts de setup y las tareas de
     VS Code.

4. **Probar bajo UEFI en QEMU** con OVMF, y también con SeaBIOS: la misma ISO
   debe arrancar en ambos.

5. **Consola sobre framebuffer**: fuente PSF 8×16 embebida, `draw_char(x, y,
   c, fg, bg)` píxel a píxel respetando `pitch` y máscaras, grilla de caracteres
   en RAM y scroll redibujando desde la grilla. Postergá cualquier otra
   optimización.

6. **Actualizar el toolchain**: sin `bootloader` 0.9 ya no hace falta fijar un
   nightly viejo. Actualizá [rust-toolchain.toml](../rust-toolchain.toml) y
   revisá los cambios que arrastre en `x86_64` y en el target JSON.

## Cómo probarlo

- El mismo kernel arranca en QEMU con SeaBIOS y con OVMF.
- El mapa de memoria impreso por Limine suma una cantidad coherente con `-m`, y
  el asignador de frames de la lección 02 solo usa regiones *usable*.
- El RSDP recibido coincide con el que encontrabas buscando en memoria (en BIOS).
- `-smp 4`: la respuesta MP lista cuatro núcleos.
- La shell funciona sobre el framebuffer.
- Arranca desde un pendrive en una máquina real. El puerto serie no suele estar
  disponible ahí, así que la consola de framebuffer es la única salida de
  depuración: probarla bien antes.

## Errores típicos

- Código que asume direcciones del arranque anterior: el buffer VGA, la búsqueda
  del RSDP en la zona del BIOS, el offset de memoria física.
- Regiones del mapa de memoria con tipos nuevos (memoria reclamable del
  bootloader, del framebuffer, de ACPI) tratadas como libres o ignoradas.
  Reclamar la memoria del bootloader mientras sus tablas de páginas siguen en
  `CR3` es un triple fault garantizado.
- Requests sin `#[used]`, o fuera de la sección que el bootloader escanea: la
  respuesta queda en nulo y el `unwrap` hace panic sin salida visible.
- Olvidar `code-model = kernel`: errores de *relocation* al enlazar.
- Asumir que `pitch == ancho * 4`, o un orden de colores fijo.
- Leer del framebuffer para hacer scroll: la consola se vuelve inutilizable.
- En hardware real no hay teclado PS/2 garantizado: los teclados USB necesitan un
  driver xHCI, que es un proyecto grande. Para depurar en una máquina real, lo
  práctico es una placa con puerto serie.
- Secure Boot activado en la máquina real: el firmware rechaza el cargador sin
  firmar. Desactivalo para las pruebas.

## Ejercicios

### Básicos

1. Imprimí el mapa de memoria de Limine con los tipos y compará con el de
   `bootloader` 0.9 en la misma configuración de QEMU.
2. Escribí `FramebufferInfo` y una función que pinte un degradé usando las
   máscaras de color, para verificar que el formato se interpreta bien.
3. Usá `readelf -l` sobre el kernel y verificá que cada segmento tiene los
   permisos que esperás.

### Intermedios

1. Agregá un módulo de Limine (un archivo de texto) y mostralo con un comando
   `cat-mod` de la shell: es el embrión del initrd de la lección 13.
2. Implementá la consola de framebuffer con cursor, colores ANSI básicos y
   scroll desde la grilla.
3. Hacé que el kernel funcione arrancando con `bootloader` 0.9 **o** con Limine
   seleccionando una *feature* de Cargo, solo cambiando la implementación de
   `BootData`.

### Avanzados

1. Escribí un cargador UEFI mínimo con el crate `uefi`: leer el kernel ELF de la
   ESP, mapearlo, obtener GOP y RSDP, `ExitBootServices` (con reintento si
   cambió la `MapKey`) y saltar al kernel.
2. Configurá el PAT para mapear el framebuffer como *write-combining* y medí la
   diferencia al redibujar la pantalla completa.
3. Arrancá el kernel en una máquina real desde un pendrive y documentá qué tuviste
   que cambiar.

## Autoevaluación

1. ¿En qué modo está el CPU cuando el firmware UEFI ejecuta una aplicación en x86_64?
   <details><summary>Respuesta</summary>En modo largo de 64 bits, con paginación activa y un mapeo identidad de la memoria. No hay que pasar por modo real.</details>
2. ¿Qué pasa si asignás memoria entre `GetMemoryMap` y `ExitBootServices`?
   <details><summary>Respuesta</summary>El mapa cambia y la <code>MapKey</code> deja de ser válida, así que <code>ExitBootServices</code> falla. Hay que pedir el mapa de nuevo y reintentar sin hacer asignaciones en el medio.</details>
3. ¿Por qué bajo UEFI no se busca el RSDP en `0xE0000`–`0xFFFFF`?
   <details><summary>Respuesta</summary>Porque el firmware lo publica en la tabla de configuración de la System Table, identificado por un GUID; la zona de la BIOS no está garantizada. Limine lo entrega en su request RSDP.</details>
4. ¿Cómo se entera el kernel de lo que le dejó Limine si no recibe argumentos?
   <details><summary>Respuesta</summary>Declara requests estáticos con identificadores mágicos; Limine los encuentra en la imagen y, antes de saltar, escribe en cada uno un puntero a su respuesta.</details>
5. ¿Para qué sirve `code-model = kernel`?
   <details><summary>Respuesta</summary>Le indica al compilador que el código y los datos estáticos están en los 2 GiB superiores del espacio, donde sus direcciones se pueden codificar como inmediatos de 32 bits con signo. Sin eso, las relocaciones no caben y el enlace falla.</details>
6. ¿Por qué no se puede reutilizar enseguida la memoria "bootloader reclamable"?
   <details><summary>Respuesta</summary>Contiene las respuestas de los requests y las tablas de páginas activas, entre otras cosas. Hay que copiar lo que se necesite y cargar tablas propias antes de devolverla al asignador.</details>
7. ¿Por qué el scroll de la consola no copia el framebuffer sobre sí mismo?
   <details><summary>Respuesta</summary>Porque el framebuffer no es cacheable (o es write-combining) y leer de él es extremadamente lento. Se redibuja desde una copia en RAM.</details>
8. ¿Qué ventaja concreta da Limine para la lección 10?
   <details><summary>Respuesta</summary>Arranca los núcleos secundarios y los deja en modo largo, cada uno con su pila, esperando una dirección de entrada; evita escribir el trampolín de 16 bits y la secuencia INIT–SIPI–SIPI.</details>

## Listo cuando

- [ ] El kernel no depende de ningún tipo del crate `bootloader` fuera de un módulo.
- [ ] Arranca por UEFI con consola de framebuffer.
- [ ] El bootloader entrega el RSDP y la lista de núcleos.

## Bibliografía

### Esencial

- Repositorio de Limine, documento `PROTOCOL.md` (*The Limine Boot Protocol*).
  — Requests, respuestas, estado de la máquina al entrar y tipos del mapa de
  memoria. Leelo entero: es corto.
- OSDev Wiki, páginas *UEFI*, *Limine*, *Limine Bare Bones*, *Higher Half
  Kernel* y *PC Screen Font*. — Guías prácticas para cada paso de esta lección.
- UEFI Forum. *Unified Extensible Firmware Interface (UEFI) Specification*
  (versión 2.10 o posterior), capítulos *Boot Manager*, *Services — Boot
  Services* (`GetMemoryMap`, `ExitBootServices`) y la sección del *Graphics
  Output Protocol*. — La fuente definitiva; se consulta, no se lee de corrido.

### Complementaria

- Zimmer, V., Rothman, M., Marisetty, S. *Beyond BIOS: Developing with the
  Unified Extensible Firmware Interface*, 3.ª ed., De Gruyter, 2017. — Cómo
  está organizado UEFI por dentro (fases SEC, PEI, DXE, BDS).
- Intel. *Intel 64 and IA-32 Architectures Software Developer's Manual*, vol.
  3A, capítulo *Processor Management and Initialization*, sección sobre la
  inicialización del modo IA-32e. — Lo que hace un bootloader BIOS para llegar
  a modo largo.
- *Multiboot2 Specification* (GNU). — La alternativa estándar de GRUB y la
  forma de su estructura de información, útil para comparar.
- Documentación del crate `uefi` (uefi-rs) y su libro. — Si encarás el cargador
  UEFI propio.
- Documentación de `bootloader` 0.11 (rust-osdev). — Si preferís quedarte en el
  mismo ecosistema.
- Manual de GNU `ld`, capítulo *Linker Scripts*; y Levine, J. *Linkers and
  Loaders*, Morgan Kaufmann, 1999. — Para entender el script de linker y las
  relocaciones.

### Papers y artículos

- Serie de white papers *A Tour Beyond BIOS* (Intel / proyecto TianoCore). —
  Documentos técnicos sobre la implementación de EDK2, la base de OVMF.
- Oppermann, P. *Writing an OS in Rust*, post *A Minimal Rust Kernel*. — Cómo
  arranca hoy el proyecto (BIOS + `bootimage`); útil para contrastar qué cambia
  con Limine.

### Código para leer

- Plantillas oficiales de Limine (*C template*) y las plantillas en Rust del
  ecosistema Limine. — Script de linker, `limine.conf` y armado de la ISO listos
  para copiar.
- Crate `limine` (limine-rs). — Las definiciones de requests en Rust.
- `rust-osdev/bootloader` 0.11. — Un cargador BIOS + UEFI completo escrito en Rust.
- EDK2 (`OvmfPkg`). — El firmware que vas a ejecutar en QEMU.

Bibliografía general del curso: [recursos.md](recursos.md).
