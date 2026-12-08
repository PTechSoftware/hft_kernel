# 13 — Almacenamiento y sistema de archivos

> **Prerrequisitos:** lecciones 04 (heap), 07–08 (scheduler y sincronización),
> 11 (procesos y descriptores), 12 (PCI, MMIO, DMA) · **Archivos que vas a tocar:**
> `src/fs/` (nuevo: `vfs.rs`, `initrd.rs`, `devfs.rs`, `fat32.rs` o `ext2.rs`),
> `src/drivers/block/` (nuevo: `virtio_blk.rs`), `src/drivers/virtio/` (compartido
> con la lección 14), la tabla de syscalls de la lección 11 · **Dificultad:** ★★★

## Objetivos de aprendizaje

Al terminar vas a poder:

- Explicar la pila completa que hay entre un `read(fd, buf, n)` de usuario y un
  sector físico: descriptor → archivo abierto → inodo → sistema de archivos →
  caché de bloques → driver → DMA.
- Diseñar un VFS con traits de Rust que permita montar varios sistemas de
  archivos y tratar consola, archivos y (más adelante) sockets con la misma interfaz.
- Escribir un driver virtio-blk sobre *virtqueues* split, entendiendo el
  protocolo de propiedad de los buffers entre driver y dispositivo.
- Leer a mano las estructuras en disco de GPT, FAT32 y ext2, y localizar un
  archivo a partir de su ruta.
- Razonar sobre consistencia ante cortes de energía: qué se rompe si se escribe
  en el orden equivocado, y qué resuelven `fsck` y el *journaling*.

## Lectura previa

1. **OSTEP**, capítulos *Files and Directories* y *File System Implementation*.
   Construyen un sistema de archivos tipo Unix (VSFS) desde cero: inodos,
   bitmaps, directorios, la secuencia de accesos para abrir y leer un archivo.
   Es exactamente el modelo mental que necesitás para el VFS y para ext2.
2. **xv6 book** (MIT, versión RISC-V), capítulo *File system*. Muestra las siete
   capas de un sistema de archivos real en unas 2000 líneas: disco, caché de
   bloques, log, inodos, directorios, rutas, descriptores. Leé el código junto
   con el texto.
3. **VIRTIO spec v1.2**, secciones *Basic Facilities of a Virtio Device*
   (status, features, virtqueues), *Split Virtqueues* y *Block Device*. Es corta
   y precisa; leerla antes evita adivinar.
4. (Opcional) **Kleiman, "Vnodes"** (1986): diez páginas que explican de dónde
   sale la idea de VFS y por qué la interfaz tiene la forma que tiene.

## Teoría

### 1. Las capas, de arriba hacia abajo

```
 proceso:   read(fd=3, buf, 4096)
              │  syscall (lección 11)
 ┌────────────▼─────────────┐
 │ tabla de descriptores    │  fd → Arc<OpenFile>  (por proceso)
 ├──────────────────────────┤
 │ OpenFile                 │  offset actual, flags (O_RDONLY…), Arc<dyn Inode>
 ├──────────────────────────┤
 │ VFS                      │  resolución de rutas, montajes, caché de dentries
 ├──────────────────────────┤
 │ FS concreto (FAT32/ext2) │  traduce (inodo, offset) → número de bloque
 ├──────────────────────────┤
 │ caché de bloques         │  bloque → buffer en RAM, sucio/limpio, LRU
 ├──────────────────────────┤
 │ BlockDevice              │  read_blocks(lba, buf) / write_blocks
 ├──────────────────────────┤
 │ driver virtio-blk / NVMe │  descriptores, DMA, interrupción de completado
 └──────────────────────────┘
```

Dos ideas para no perder de vista:

- **El offset vive en el archivo abierto, no en el inodo ni en el descriptor.**
  Dos `open` del mismo archivo tienen offsets independientes; un `dup` o un
  `fork` comparten el mismo `OpenFile` y por lo tanto el offset. Por eso el
  descriptor guarda un `Arc<OpenFile>`.
- **Cada capa habla en sus unidades**: el proceso en bytes, el FS en bloques
  lógicos (1–4 KiB), el dispositivo en sectores (512 o 4096 bytes). Las
  conversiones son una fuente constante de errores por uno.

### 2. Dispositivos de bloques

Un dispositivo de bloques expone un arreglo de sectores direccionados por LBA
(*Logical Block Address*), empezando en 0. No hay "archivos" a este nivel.

- **Tamaño de sector**: 512 bytes es lo clásico; los discos modernos tienen
  sectores físicos de 4096 (y a veces lógicos de 4096, "4Kn"). virtio-blk
  **siempre** expresa la posición en unidades de 512 bytes, aunque el dispositivo
  informe un `blk_size` mayor en su configuración.
- **Atomicidad**: lo único que el hardware garantiza (y no siempre) es que la
  escritura de un sector sea atómica. Una escritura de varios sectores puede
  quedar a medias si se corta la luz. Todo el diseño de consistencia parte de ahí.
- **Escrituras reordenadas**: el disco (y su caché interna) puede completar
  escrituras en otro orden. Para imponer orden existe el comando *flush*
  (`VIRTIO_BLK_T_FLUSH`, o `FLUSH` en NVMe).

```rust
pub trait BlockDevice: Send + Sync {
    /// Tamaño de bloque lógico que expone este dispositivo (512 o 4096).
    fn block_size(&self) -> usize;
    fn block_count(&self) -> u64;
    /// `buf.len()` debe ser múltiplo de `block_size()`.
    fn read_blocks(&self, lba: u64, buf: &mut [u8]) -> Result<(), IoError>;
    fn write_blocks(&self, lba: u64, buf: &[u8]) -> Result<(), IoError>;
    fn flush(&self) -> Result<(), IoError>;
}
```

### 3. Virtqueues split (virtio 1.x)

virtio es el modelo de dispositivo que vas a usar tanto acá como en la lección
14, así que vale la pena entenderlo bien una vez. Una *virtqueue* split son tres
áreas en memoria compartida, cada una con un dueño:

| Área | La escribe | Contenido |
|---|---|---|
| *Descriptor table* | Driver | `queue_size` descriptores de 16 bytes |
| *Available ring* | Driver | Qué cadenas de descriptores le entrega al dispositivo |
| *Used ring* | Dispositivo | Qué cadenas ya procesó, y cuántos bytes escribió |

```rust
#[repr(C, align(16))]
struct VirtqDesc {
    addr: u64,   // dirección FÍSICA del buffer
    len: u32,
    flags: u16,  // NEXT = 1, WRITE = 2 (el dispositivo escribe), INDIRECT = 4
    next: u16,   // índice del siguiente descriptor si NEXT
}

#[repr(C, align(2))]
struct VirtqAvail<const N: usize> {
    flags: u16,          // bit 0: NO_INTERRUPT (sugerencia al dispositivo)
    idx: u16,            // próximo hueco que el driver va a llenar (libre, con wrap)
    ring: [u16; N],      // índices de cabezas de cadena
    used_event: u16,     // solo con VIRTIO_F_EVENT_IDX
}

#[repr(C)]
struct VirtqUsedElem { id: u32, len: u32 }  // id = cabeza de la cadena

#[repr(C, align(4))]
struct VirtqUsed<const N: usize> {
    flags: u16,          // bit 0: NO_NOTIFY (sugerencia al driver)
    idx: u16,
    ring: [VirtqUsedElem; N],
    avail_event: u16,
}
```

El protocolo para enviar un pedido:

1. Tomar descriptores libres (el driver lleva su propia lista libre), llenarlos
   y encadenarlos con `NEXT`.
2. Escribir el índice de la cabeza en `avail.ring[avail.idx % N]`.
3. **Barrera de escritura**: el dispositivo no debe ver el nuevo `idx` antes que
   el contenido del anillo.
4. `avail.idx = avail.idx.wrapping_add(1)`.
5. **Barrera** y, salvo que `used.flags` diga `NO_NOTIFY`, *notificar* al
   dispositivo escribiendo el número de cola en su registro de notificación.

Para recoger completados: comparar `used.idx` con el último que procesaste
(`last_used`, que guardás vos). Cada elemento entre ambos es una cadena
terminada; devolvé sus descriptores a la lista libre. `idx` es un contador de 16
bits que da la vuelta: comparar siempre con `wrapping_sub`, nunca con `<`.

`queue_size` es potencia de dos y lo propone el dispositivo (el driver puede
pedir menos). Las alineaciones del estándar moderno son 16 / 2 / 4 bytes como
en las estructuras de arriba; la interfaz *legacy* exige además que el anillo
*used* empiece en un límite de 4096 bytes, lo que obliga a calcular el layout a
mano. Es otro motivo para preferir la interfaz moderna (`disable-legacy=on`).

### 4. El dispositivo virtio-blk

Secuencia de inicialización común a todo virtio (spec, *Device Initialization*):

```
status = 0                         // reset
status |= ACKNOWLEDGE (1)          // "te vi"
status |= DRIVER (2)               // "sé manejarte"
leer device_features; escribir driver_features (subconjunto)
status |= FEATURES_OK (8); releer: si no quedó en 1, el dispositivo rechazó → FAILED (128)
configurar las virtqueues (tamaño, direcciones físicas, habilitar)
status |= DRIVER_OK (4)            // a partir de acá el dispositivo trabaja
```

Cada pedido de bloque es una cadena de tres descriptores:

| # | Contenido | Escribe | Flags |
|---|---|---|---|
| 1 | Cabecera: `type: u32`, `reserved: u32`, `sector: u64` (16 bytes) | Driver | `NEXT` |
| 2 | Datos (múltiplo de 512) | Dispositivo si es lectura | `NEXT` (+ `WRITE` si lectura) |
| 3 | `status: u8` | Dispositivo | `WRITE` |

`type`: `IN = 0` (leer), `OUT = 1` (escribir), `FLUSH = 4`. `status`: `OK = 0`,
`IOERR = 1`, `UNSUPP = 2`. La configuración del dispositivo empieza con
`capacity: u64`, en sectores de 512 bytes.

Todos los campos de virtio 1.x son *little-endian*, igual que x86: en este
dispositivo no hay conversión de orden de bytes (a diferencia de la red).

### 5. NVMe y AHCI, en una tabla

| | virtio-blk | NVMe | AHCI (SATA) |
|---|---|---|---|
| Dónde existe | Solo VMs | VMs y hardware real moderno | Hardware real viejo |
| Colas | 1+ virtqueues | Pares *submission/completion*, hasta 64 Ki colas | 1 cola de 32 comandos por puerto |
| Notificación | Registro *notify* | *Doorbell* por cola | Registro `PxCI` |
| Comando | Cabecera de 16 bytes | Entrada SQ de 64 bytes, completado de 16 | FIS + tabla de comandos + PRDT |
| Complejidad | Baja | Media | Alta |

NVMe tiene la misma forma que virtio: anillos en memoria, un índice que avanza
y un registro para avisar. Si hiciste virtio-blk, NVMe es "otro formato de
descriptor". En NVMe el completado lleva un *phase bit* que se invierte en cada
vuelta del anillo: así el driver sabe qué entradas son nuevas sin un índice del
dispositivo.

### 6. Tablas de particiones: MBR y GPT

**MBR** (sector 0): código de arranque, tabla de 4 entradas de 16 bytes en el
offset `0x1BE` (446) y la firma `0x55 0xAA` en los bytes 510–511.

**GPT** (lo que usa UEFI):

```
LBA 0      MBR protector: una sola partición de tipo 0xEE que cubre el disco
LBA 1      Cabecera GPT primaria
LBA 2..33  Arreglo de entradas (típicamente 128 × 128 bytes = 32 sectores de 512)
  ...      particiones
LBA -33..-2  copia del arreglo de entradas
LBA -1     Cabecera GPT de respaldo
```

Cabecera GPT (campos que vas a usar):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 8 | Firma `"EFI PART"` |
| 8 | 4 | Revisión |
| 12 | 4 | Tamaño de la cabecera (92) |
| 16 | 4 | CRC32 de la cabecera (calculado con este campo en 0) |
| 24 | 8 | LBA de esta cabecera |
| 32 | 8 | LBA de la cabecera alternativa |
| 40 | 8 | Primer LBA utilizable |
| 48 | 8 | Último LBA utilizable |
| 56 | 16 | GUID del disco |
| 72 | 8 | LBA inicial del arreglo de entradas |
| 80 | 4 | Cantidad de entradas |
| 84 | 4 | Tamaño de cada entrada (128) |
| 88 | 4 | CRC32 del arreglo de entradas |

Entrada de partición: GUID de tipo (0, 16 bytes; todo ceros = vacía), GUID
único (16), LBA inicial (32, 8 bytes), LBA final **inclusivo** (40), atributos
(48), nombre en UTF-16LE (56, 72 bytes). Los GUID se guardan con los tres
primeros campos en *little-endian*, lo que hace que no coincidan "a ojo" con la
forma textual.

### 7. FAT32

FAT es una lista enlazada de *clusters* guardada en una tabla. Layout del volumen:

```
[sectores reservados (incluye el boot sector / BPB y FSInfo)] [FAT 1] [FAT 2] [región de datos: clusters 2, 3, 4, …]
```

Campos del BPB (sector 0 del volumen) que necesitás:

| Offset | Tamaño | Campo | Comentario |
|---|---|---|---|
| 11 | 2 | `BytsPerSec` | 512, 1024, 2048 o 4096 |
| 13 | 1 | `SecPerClus` | potencia de dos |
| 14 | 2 | `RsvdSecCnt` | sectores antes de la primera FAT |
| 16 | 1 | `NumFATs` | normalmente 2 |
| 17 | 2 | `RootEntCnt` | 0 en FAT32 |
| 32 | 4 | `TotSec32` | sectores totales |
| 36 | 4 | `FATSz32` | sectores por FAT |
| 44 | 4 | `RootClus` | cluster del directorio raíz (suele ser 2) |
| 48 | 2 | `FSInfo` | sector de FSInfo |
| 510 | 2 | Firma | `0x55 0xAA` |

Fórmulas:

```
primer_sector_datos  = RsvdSecCnt + NumFATs * FATSz32
sector_de_cluster(n) = primer_sector_datos + (n - 2) * SecPerClus
entrada_fat(n)       = u32 en el byte  RsvdSecCnt*BytsPerSec + 4*n   (solo 28 bits válidos)
```

Valores de una entrada de FAT (enmascarada con `0x0FFF_FFFF`): `0` libre,
`0x0FFF_FFF7` cluster dañado, `>= 0x0FFF_FFF8` fin de cadena, cualquier otro =
siguiente cluster. El tipo FAT12/16/32 **no** se decide por el texto
`"FAT32   "` del BPB sino por la cantidad de clusters (< 4085 FAT12, < 65525
FAT16, si no FAT32), según la especificación de Microsoft.

Una entrada de directorio ocupa 32 bytes:

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 11 | Nombre 8.3, con espacios de relleno (`"KERNEL  ELF"`) |
| 11 | 1 | Atributos: `0x01` RO, `0x02` oculto, `0x04` sistema, `0x08` volumen, `0x10` directorio, `0x20` archivo; `0x0F` = entrada de nombre largo |
| 20 | 2 | Cluster inicial, 16 bits altos |
| 22 | 2 | Hora de modificación |
| 24 | 2 | Fecha de modificación |
| 26 | 2 | Cluster inicial, 16 bits bajos |
| 28 | 4 | Tamaño en bytes |

Byte 0 = `0x00`: no hay más entradas. Byte 0 = `0xE5`: entrada borrada. Los
nombres largos (LFN) se guardan en entradas con atributo `0x0F` *antes* de la
entrada 8.3, en orden inverso, con 13 caracteres UTF-16 cada una y un checksum
del nombre corto. Para empezar podés ignorarlas y leer solo los nombres 8.3.

### 8. ext2

ext2 es el sistema de archivos "Unix de libro": inodos, bitmaps y grupos de
bloques. El superbloque está **siempre en el byte 1024** del volumen, sin
importar el tamaño de bloque.

Superbloque (campos principales):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 4 | `s_inodes_count` |
| 4 | 4 | `s_blocks_count` |
| 20 | 4 | `s_first_data_block` (1 si el bloque es de 1 KiB, 0 si no) |
| 24 | 4 | `s_log_block_size`: tamaño de bloque = `1024 << valor` |
| 32 | 4 | `s_blocks_per_group` |
| 40 | 4 | `s_inodes_per_group` |
| 56 | 2 | `s_magic` = `0xEF53` |
| 76 | 4 | `s_rev_level` (0 = original, 1 = dinámico) |
| 84 | 4 | `s_first_ino` (rev 1; normalmente 11) |
| 88 | 2 | `s_inode_size` (rev 1; 128 o 256) |
| 96 | 4 | `s_feature_incompat` — si hay bits que no soportás, **no montes** |

La tabla de descriptores de grupo empieza en el bloque siguiente al superbloque.
Cada descriptor (32 bytes) da: bloque del bitmap de bloques (offset 0), bloque
del bitmap de inodos (4), primer bloque de la tabla de inodos (8), y contadores
de libres.

Inodo (primeros 128 bytes):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 2 | `i_mode`: tipo (`0x4000` dir, `0x8000` regular, `0xA000` symlink) + permisos |
| 4 | 4 | `i_size` (bytes, 32 bits bajos) |
| 26 | 2 | `i_links_count` |
| 28 | 4 | `i_blocks` (en unidades de **512 bytes**, no de bloques del FS) |
| 40 | 60 | `i_block[15]`: 12 directos, 1 indirecto, 1 doble indirecto, 1 triple |

Localizar un inodo (los números empiezan en **1**; la raíz es el **2**):

```
grupo  = (ino - 1) / s_inodes_per_group
indice = (ino - 1) % s_inodes_per_group
byte   = bg[grupo].inode_table * block_size + indice * s_inode_size
```

Con bloques de 1 KiB, un bloque indirecto guarda 256 punteros de 4 bytes: el
archivo máximo por directos + indirecto simple es `(12 + 256) KiB`, y con el
doble indirecto suma `256² KiB = 64 MiB`. Hacé la cuenta para 4 KiB: es un buen
ejercicio para entender por qué ext4 pasó a *extents*.

Entrada de directorio ext2 (registro de longitud variable):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | 4 | `inode` (0 = entrada sin usar) |
| 4 | 2 | `rec_len`: distancia hasta la próxima entrada |
| 6 | 1 | `name_len` |
| 7 | 1 | `file_type` (si la *feature* `filetype` está activa) |
| 8 | n | nombre, sin terminador |

Avanzá siempre con `rec_len`, nunca con `8 + name_len`: al borrar una entrada,
ext2 agranda el `rec_len` de la anterior para "tragársela".

### 9. VFS: el diseño en Rust

El VFS separa *qué* se pide (abrir una ruta, leer bytes) de *cómo* lo resuelve
cada sistema de archivos. Diseño mínimo:

```rust
pub type Ino = u64;

pub enum NodeKind { File, Dir, CharDev, Symlink }

pub struct Stat { pub ino: Ino, pub kind: NodeKind, pub size: u64, pub nlink: u32 }

pub trait Inode: Send + Sync {
    fn stat(&self) -> Stat;
    fn read_at(&self, off: u64, buf: &mut [u8]) -> Result<usize, FsError>;
    fn write_at(&self, off: u64, buf: &[u8]) -> Result<usize, FsError>;
    fn lookup(&self, name: &str) -> Result<Arc<dyn Inode>, FsError>;
    fn readdir(&self, idx: usize) -> Result<Option<DirEntry>, FsError>;
    // create, unlink, mkdir… cuando el FS sea escribible
}

pub trait FileSystem: Send + Sync {
    fn root(&self) -> Arc<dyn Inode>;
    fn sync(&self) -> Result<(), FsError>;
}

pub struct OpenFile {
    inode: Arc<dyn Inode>,
    offset: Mutex<u64>,   // mutex que duerme (lección 08)
    flags: OpenFlags,
}
```

`read_at`/`write_at` con offset explícito (en lugar de un "cursor" dentro del
inodo) hacen que el inodo no tenga estado por apertura, y te dan `pread`/`pwrite`
gratis.

**Resolución de rutas**: partir la ruta por `/`, empezar en la raíz (o en el
directorio actual del proceso si es relativa), y llamar a `lookup` componente por
componente. En cada paso, consultar la tabla de montajes: si el inodo actual es
un punto de montaje, saltar a la raíz del FS montado. `..` en la raíz de un FS
montado sube al directorio padre del punto de montaje. Los symlinks se resuelven
con un límite de profundidad (Linux usa 40) para cortar ciclos.

### 10. Caché de bloques

Leer el disco por cada `read` de 10 bytes es inaceptable. La caché guarda
bloques recientes en RAM:

- Clave: `(dispositivo, número de bloque)`. Valor: buffer + bandera *sucio* +
  contador de referencias.
- Política de reemplazo: LRU es suficiente. Nunca descartar un bloque con
  referencias activas.
- **Escritura diferida** (*write-back*): marcar sucio y escribir más tarde (en
  `sync`, al desalojar, o periódicamente desde una tarea del kernel). Mucho más
  rápido que *write-through*, pero abre la puerta a perder datos y a corromper
  metadatos si se corta la luz.
- Un único buffer por bloque en toda la caché: si dos tareas leen el mismo bloque
  deben ver el mismo buffer (con su lock), o una pisa los cambios de la otra.

### 11. Consistencia ante fallos

Crear un archivo en ext2 toca al menos: bitmap de inodos, el inodo, el bloque
del directorio, y (si escribe datos) bitmap de bloques y bloques de datos. Si se
corta la luz a la mitad, quedan combinaciones inconsistentes:

| Se escribió | No se escribió | Resultado |
|---|---|---|
| Entrada de directorio | Inodo | El directorio apunta a basura |
| Bitmap de bloques | Inodo | Bloque perdido (ocupado y sin dueño) |
| Inodo | Bitmap | Dos archivos pueden terminar compartiendo un bloque |

Soluciones históricas: **`fsck`** (recorrer todo al arrancar y reparar; lento y
proporcional al tamaño del disco), **orden de escritura cuidadoso** (*soft
updates*), y **journaling** (escribir primero la transacción completa en un log,
un *commit* con flush, y recién después en su lugar; ext3/ext4, NTFS). OSTEP lo
explica con mucho detalle en *Crash Consistency*. Para este curso alcanza con
`sync` al apagar y correr `fsck` en el host como verificación.

## Práctica guiada

### Paso 1 — initrd en RAM

Empezá sin hardware. Empaquetá un directorio en un archivo `tar` (formato
*ustar*: cabeceras de 512 bytes, tamaño en octal ASCII en el offset 124, nombre
en el offset 0, contenido rellenado a múltiplo de 512) e incluilo en el kernel:

```rust
static INITRD: &[u8] = include_bytes!("../../initrd.tar");
```

Un `TarFs` de solo lectura parsea las cabeceras una vez al montarse y arma un
árbol de nodos en el heap. Sin driver, sin DMA, sin caché: te deja diseñar y
probar el VFS en aislamiento. ¿Por qué primero? Porque los errores de diseño del
VFS son caros de cambiar después y no tienen nada que ver con el disco.

### Paso 2 — VFS, montajes y la shell

- Implementá los traits de la sección 9 y una tabla de montajes
  (`Vec<(ruta, Arc<dyn FileSystem>)>` alcanza).
- `resolve(path) -> Result<Arc<dyn Inode>, FsError>`.
- Comandos `ls`, `cat`, `stat` en la shell.
- Un `DevFs` con `/dev/null` (lee 0 bytes, descarta escrituras) y
  `/dev/console` (la consola de las lecciones 01/09). La consola pasa a ser un
  inodo más.

### Paso 3 — syscalls de archivos

Conectá con la tabla de descriptores de la lección 11:

```rust
fn sys_open(path: UserPtr<u8>, len: usize, flags: u32) -> SysResult {
    let path = copy_str_from_user(path, len)?;          // validación, lección 11
    let inode = vfs::resolve(&path)?;
    let file = Arc::new(OpenFile::new(inode, OpenFlags::from_bits(flags)?));
    current_process().fds.lock().insert(file)            // menor fd libre
}

fn sys_read(fd: usize, buf: UserPtr<u8>, len: usize) -> SysResult {
    let file = current_process().fds.lock().get(fd)?;   // clonás el Arc y soltás el lock
    let mut kbuf = vec![0u8; len.min(MAX_IO)];
    let mut off = file.offset.lock();
    let n = file.inode.read_at(*off, &mut kbuf)?;
    *off += n as u64;
    copy_to_user(buf, &kbuf[..n])?;
    Ok(n)
}
```

Notá el detalle: se suelta el lock de la tabla de descriptores antes de hacer
E/S, porque `read_at` puede bloquear. `close`, `lseek`, `stat`, `getdents`
siguen el mismo patrón. A partir de acá `exec(path)` carga el ELF desde el VFS
en vez de `include_bytes!`.

### Paso 4 — Infraestructura virtio común

Escribí `src/drivers/virtio/` pensando en reutilizarlo en la lección 14:

- Descubrimiento por PCI (fabricante `0x1AF4`) y lectura de las *capabilities*
  virtio (tipo 1 configuración común, 2 notificación, 3 ISR, 4 configuración
  del dispositivo).
- `VirtQueue::new(size)`: memoria DMA contigua (lección 12) para las tres áreas,
  lista libre de descriptores, `last_used`.
- `push_chain(&[(phys, len, device_writes)]) -> head`, `notify()`,
  `pop_used() -> Option<(head, len)>`.

```rust
pub fn push_chain(&mut self, bufs: &[Buf]) -> Result<u16, QueueFull> {
    let head = self.alloc_descs(bufs.len())?;
    let mut i = head;
    for (k, b) in bufs.iter().enumerate() {
        let d = &mut self.desc[i as usize];
        d.addr = b.phys; d.len = b.len;
        d.flags = if b.device_writes { VIRTQ_DESC_F_WRITE } else { 0 };
        if k + 1 < bufs.len() { d.flags |= VIRTQ_DESC_F_NEXT; i = d.next; }
    }
    let slot = self.avail_idx() as usize % self.size;
    self.avail_ring_write(slot, head);
    fence(Ordering::Release);                  // anillo visible antes que idx
    self.avail_idx_write(self.avail_idx().wrapping_add(1));
    fence(Ordering::SeqCst);                   // idx visible antes de leer used.flags
    Ok(head)
}
```

Accedé a los anillos con `read_volatile`/`write_volatile`: el dispositivo los
modifica "por detrás" del compilador.

### Paso 5 — Driver virtio-blk

1. Inicialización (sección 4). No negocies *features* que no implementes: para
   empezar, ninguna salvo `VIRTIO_F_VERSION_1` (bit 32).
2. Leer `capacity` de la configuración del dispositivo.
3. `read_blocks`: armar la cadena de tres descriptores, encolar, notificar.
4. Esperar el completado. Primera versión: *polling* sobre `used.idx`. Segunda:
   la tarea se bloquea en una `WaitQueue` (lección 08) y el handler de la
   interrupción (MSI-X, lección 12) la despierta.
5. Verificar `status == OK`.

Cuidado con dónde viven la cabecera y el byte de estado: tienen que estar en
memoria con dirección física conocida y que no se mueva hasta el completado.
Una variable local en la pila sirve solo si la pila está mapeada de forma
contigua y la tarea no retorna antes de terminar.

### Paso 6 — Particiones

Leer el LBA 1, verificar la firma `"EFI PART"` y el CRC32, recorrer el arreglo de
entradas y exponer cada partición como un `BlockDevice` que suma un offset:

```rust
struct Partition { dev: Arc<dyn BlockDevice>, first_lba: u64, blocks: u64 }
impl BlockDevice for Partition {
    fn read_blocks(&self, lba: u64, buf: &mut [u8]) -> Result<(), IoError> {
        let n = (buf.len() / self.block_size()) as u64;
        if lba + n > self.blocks { return Err(IoError::OutOfRange); }
        self.dev.read_blocks(self.first_lba + lba, buf)
    }
    // …
}
```

Si la imagen de pruebas no tiene tabla de particiones (como la del
`mkfs.fat` directo de abajo), montá el disco entero.

### Paso 7 — Caché de bloques

Interponela entre el FS y el `BlockDevice`. API sugerida:
`get(blk) -> BlockRef` (lee si no está), `BlockRef::data()`,
`BlockRef::data_mut()` (marca sucio), `sync()`. Una tarea del kernel que haga
`sync` cada pocos segundos acota cuántos datos se pierden ante un corte.

### Paso 8 — Sistema de archivos real

**FAT32 (recomendado primero)**:

1. Parsear el BPB, validar firma y calcular `primer_sector_datos`.
2. `next_cluster(n)` leyendo la FAT (con la caché de bloques).
3. Leer un archivo = seguir la cadena de clusters desde el cluster inicial hasta
   `>= 0x0FFF_FFF8`, cortando en `FileSize`.
4. Directorios = archivos cuyo contenido son entradas de 32 bytes.
5. Escritura: buscar clusters libres, encadenarlos, actualizar **las dos** FAT,
   la entrada de directorio y el tamaño. Escribir primero datos, después FAT,
   después la entrada: un corte deja como mucho clusters perdidos, no un
   archivo que apunta a basura.

**ext2 (si querés el modelo Unix)**: superbloque → descriptores de grupo →
inodo 2 → bloques de directorio → `lookup`. Empezá solo lectura y solo
bloques directos e indirectos simples.

## Configuración de QEMU

```
qemu-img create -f raw disco.img 64M
mkfs.fat -F 32 disco.img
mcopy -i disco.img hola.txt ::/      # paquete mtools: copiar sin montar

-drive file=disco.img,if=none,id=d0,format=raw
-device virtio-blk-pci,drive=d0,disable-legacy=on
```

Para NVMe: `-device nvme,drive=d0,serial=1234`. Para ext2: `mkfs.ext2 disco.img`
y `debugfs disco.img` para inspeccionarlo desde el host (`stat <2>`, `ls -l /`).

## Cómo probarlo

- Crear la imagen en el host con archivos conocidos y leerlos desde el kernel.
  Comparar un hash (CRC32 o FNV) calculado en ambos lados.
- Escribir un archivo desde el kernel, apagar, y verificar el contenido en el
  host (`mtype -i disco.img ::/archivo` o montando la imagen).
- `fsck.fat -n disco.img` (o `e2fsck -fn`) después de escribir: detecta
  estructuras corruptas.
- Test del VFS sobre el initrd: `resolve("/a/b/../c")`, rutas inexistentes,
  archivos de tamaño 0 y de tamaño exacto múltiplo de bloque.
- `hexdump -C -s 1024 -n 128 disco.img` en el host para comparar con lo que
  parsea tu código.

## Errores típicos

- Corromper la imagen de pruebas y seguir depurando sobre una base rota.
  Regenerarla en cada ejecución (un script en las tareas de VS Code).
- Suponer sectores de 512 bytes; o, al revés, olvidar que virtio-blk cuenta en
  512 aunque el bloque sea mayor.
- Dejar datos en la caché sin escribir al apagar.
- Confundir "cluster 2" con "primer cluster de datos en el sector 0 de la región":
  la numeración de clusters empieza en 2.
- Recorrer directorios ext2 con `name_len` en vez de `rec_len`.
- Olvidar que los inodos de ext2 empiezan en 1 (error por uno en todo el FS).
- Mantener el lock de la tabla de descriptores o de la caché mientras se espera
  al disco: deadlock en cuanto haya dos procesos.
- Pasarle al dispositivo la dirección virtual de la cabecera o del buffer.

## Ejercicios

### Básicos

1. Implementá un comando `hexdump <dispositivo> <lba>` que muestre un sector
   crudo. Usalo para encontrar el BPB y la firma `0x55AA`.
2. Escribí un `RamDisk` que implemente `BlockDevice` sobre un `Vec<u8>` y
   montá FAT32 encima (copiá la imagen con `include_bytes!`). Te permite probar
   el FS sin el driver.
3. Agregá `/dev/zero` y `/dev/random` (con un generador simple) al `DevFs`.

### Intermedios

1. Soporte de nombres largos (LFN) en lectura de FAT32, verificando el checksum
   del nombre corto.
2. Medí cuántas lecturas de disco hace `cat` de un archivo de 1 MiB con y sin
   caché, y con *readahead* (pedir los N bloques siguientes de antemano).
3. Completado por interrupción en virtio-blk con varios pedidos en vuelo a la
   vez (hasta `queue_size / 3`).

### Avanzados

1. ext2 con escritura: crear archivos, asignar bloques e inodos con los bitmaps,
   y pasar `e2fsck -fn` sin errores.
2. Un journal mínimo de metadatos (al estilo del log de xv6): todas las
   escrituras de una operación van primero a una zona de log, `commit` con
   flush, y recién después a su lugar. Probalo cortando QEMU a mitad de una
   escritura (`kill -9`) y verificando con `fsck`.
3. Driver NVMe: una cola de administración para `IDENTIFY`, una cola de E/S y
   el *phase bit*.

## Autoevaluación

1. ¿Por qué el offset de lectura vive en `OpenFile` y no en el inodo?
   <details><summary>Respuesta</summary>Porque dos aperturas independientes del
   mismo archivo deben tener posiciones independientes, mientras que un `dup` o
   un `fork` deben compartirla. El inodo es único por archivo; el `OpenFile`
   es uno por `open` y se comparte por referencia.</details>
2. En virtio, ¿qué pasa si escribís `avail.idx` antes que `avail.ring[...]` y
   sin barrera?
   <details><summary>Respuesta</summary>El dispositivo puede ver el índice nuevo,
   leer la entrada del anillo todavía vieja y procesar una cadena equivocada (o
   una ya procesada). El orden y la barrera garantizan que el contenido sea
   visible antes de publicarlo.</details>
3. ¿Cómo distingue el driver los descriptores que el dispositivo puede escribir?
   <details><summary>Respuesta</summary>Con el flag `WRITE` (2) en el descriptor.
   En una lectura de bloque, el buffer de datos y el byte de estado lo llevan; la
   cabecera no.</details>
4. Un disco FAT32 tiene `RsvdSecCnt = 32`, `NumFATs = 2`, `FATSz32 = 1000`,
   `SecPerClus = 8`. ¿En qué sector empieza el cluster 5?
   <details><summary>Respuesta</summary>Primer sector de datos = 32 + 2·1000 =
   2032. Cluster 5 = 2032 + (5 − 2)·8 = 2056.</details>
5. ¿Por qué no alcanza con leer el texto `"FAT32"` del BPB para saber el tipo?
   <details><summary>Respuesta</summary>Porque la especificación define el tipo
   por la cantidad de clusters de datos; ese campo es informativo y algunos
   formateadores lo dejan mal o vacío.</details>
6. En ext2, ¿dónde está el inodo 12 si `s_inodes_per_group = 2048`,
   `s_inode_size = 256` y la tabla del grupo 0 empieza en el bloque 5 (bloques de
   4 KiB)?
   <details><summary>Respuesta</summary>Grupo (12−1)/2048 = 0, índice 11. Byte
   5·4096 + 11·256 = 20480 + 2816 = 23296.</details>
7. ¿Qué inconsistencia puede quedar si escribís el inodo de un archivo nuevo pero
   el corte de luz impide escribir el bitmap de bloques?
   <details><summary>Respuesta</summary>El inodo usa bloques que el bitmap marca
   como libres: una asignación futura puede dárselos a otro archivo y ambos
   terminan compartiéndolos, corrompiendo datos.</details>
8. ¿Por qué conviene un initrd antes que un driver de disco?
   <details><summary>Respuesta</summary>Separa los problemas: permite diseñar y
   probar VFS, rutas, descriptores y `exec` sin DMA ni interrupciones. Cuando
   llega el disco, cualquier error es del driver o del FS concreto.</details>

## Listo cuando

- [ ] Hay un VFS con al menos un sistema de archivos en RAM.
- [ ] Los procesos de usuario abren, leen y escriben archivos por syscalls.
- [ ] Se leen y escriben archivos en un disco virtual.
- [ ] Un programa se carga y ejecuta desde el disco.

## Bibliografía

### Esencial

- **Arpaci-Dusseau & Arpaci-Dusseau, *Operating Systems: Three Easy Pieces*** (gratis
  en línea), capítulos *I/O Devices*, *Hard Disk Drives*, *Files and
  Directories*, *File System Implementation* y *Crash Consistency: FSCK and
  Journaling*. — La teoría completa de esta lección, con el sistema VSFS como
  ejemplo guiado.
- **Cox, Kaashoek & Morris, *xv6: a simple, Unix-like teaching operating
  system*** (MIT), capítulo *File system*. — Implementación pequeña y legible de
  caché de bloques, log, inodos y rutas; la mejor guía de diseño en código.
- **OASIS, *Virtual I/O Device (VIRTIO) Version 1.2***, secciones *Basic
  Facilities of a Virtio Device*, *Virtio Over PCI Bus* y *Block Device*. — La
  referencia exacta para el driver.
- **Microsoft, *FAT32 File System Specification*** (`fatgen103`, 2000). — BPB,
  FAT, directorios, nombres largos y la regla para determinar el tipo de FAT.

### Complementaria

- **Poirier, *The Second Extended File System: Internal Layout*** (nongnu.org).
  — Todos los campos de ext2 con offsets; la tabla para tener abierta.
- **UEFI Forum, *UEFI Specification***, capítulo *GUID Partition Table (GPT)
  Disk Layout*. — Cabecera, entradas, CRC y MBR protector.
- **NVM Express, *NVM Express Base Specification*** (2.x). — Colas, doorbells,
  phase bit y comandos de administración, para el ejercicio avanzado.
- **Giampaolo, *Practical File System Design with the Be File System*** (Morgan
  Kaufmann, 1999; PDF gratuito del autor). — Un libro entero sobre las decisiones
  de diseño de un FS real, incluido el journaling.
- **Love, *Linux Kernel Development*** (3ª ed., 2010), capítulos *The Virtual
  Filesystem* y *The Block I/O Layer*. — Cómo resuelve Linux VFS, dentries y la
  capa de bloques.
- **McKusick, Neville-Neil & Watson, *The Design and Implementation of the
  FreeBSD Operating System*** (2ª ed., 2014), capítulos sobre el VFS y el
  sistema de archivos local. — Otro diseño maduro con el que comparar.

### Papers y artículos

- **Kleiman, "Vnodes: An Architecture for Multiple File System Types in Sun
  UNIX"**, USENIX Summer 1986. — El origen del VFS.
- **McKusick, Joy, Leffler & Fabry, "A Fast File System for UNIX"**, ACM TOCS,
  1984. — Grupos de cilindros, localidad: de ahí salen los grupos de bloques de ext2.
- **Card, Ts'o & Tweedie, "Design and Implementation of the Second Extended
  Filesystem"**, 1994. — Los autores explicando ext2.
- **Rosenblum & Ousterhout, "The Design and Implementation of a Log-Structured
  File System"**, ACM TOCS, 1992. — La alternativa radical: escribir todo como
  log. Útil para entender SSDs y journaling.
- **Ritchie & Thompson, "The UNIX Time-Sharing System"**, CACM, 1974. — La idea
  original de inodos, directorios y "todo es un archivo" en pocas páginas.

### Código para leer

- **xv6-riscv**: `kernel/bio.c` (caché), `kernel/log.c` (journal),
  `kernel/fs.c` (inodos y rutas), `kernel/virtio_disk.c` (driver virtio-blk en
  ~300 líneas: casi exactamente el paso 5).
- **Crate `virtio-drivers`** (rcore-os): drivers virtio `no_std` en Rust, para
  comparar tu manejo de virtqueues.
- **Crate `fatfs`** (rust-fatfs): implementación FAT12/16/32 en Rust, con
  soporte `no_std`; útil para comparar tu lectura de cadenas y nombres largos.
- El VFS de **Redox** o de **Asterinas**, para ver diseños de traits en Rust.
- **Linux**: `fs/ext2/` es un FS completo pero todavía legible.

Bibliografía general del curso: [recursos.md](recursos.md). Conceptos de base:
[00-fundamentos.md](00-fundamentos.md).
