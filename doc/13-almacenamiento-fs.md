# 13 — Almacenamiento y sistema de archivos

## Objetivo

Leer y escribir datos persistentes: un driver de disco y un sistema de archivos
con una interfaz común.

En un sistema de uso general es de donde salen los programas que se ejecutan, y
el VFS es además la interfaz por la que los procesos acceden a casi todo:
archivos, consola, tuberías y, en la etapa 14, sockets.

## Conceptos

- **Dispositivo de bloques**: almacena sectores de tamaño fijo (512 o 4096
  bytes) direccionados por número (LBA).
- **Particiones**: tabla al inicio del disco (MBR o GPT) que lo divide en regiones.
- **Sistema de archivos**: organiza los bloques en archivos y directorios.
- **VFS** (*Virtual File System*): capa de abstracción que permite que el mismo
  `open`/`read`/`write` funcione sobre sistemas de archivos distintos.
- **Caché de bloques**: copia en memoria de los bloques usados recientemente.

## Pasos

1. **Disco en RAM con un archivo embebido** (*initrd*): un archivo `tar` o `cpio`
   incluido con `include_bytes!`, expuesto como sistema de archivos de solo
   lectura. No necesita ningún driver y ya permite diseñar el VFS y cargar
   programas.

2. **VFS**: traits `FileSystem`, `Inode` (o `File` y `Directory`) con `lookup`,
   `read`, `write`, `readdir`. Tabla de montajes y resolución de rutas.
   Comandos `ls` y `cat` en la shell.

   Conectarlo con los descriptores de archivo de la etapa 11: syscalls `open`,
   `read`, `write`, `close`, `lseek`, `stat` y `readdir`. Agregar un sistema de
   archivos de dispositivos (`/dev/console`, `/dev/null`) para que la consola
   sea un archivo más. A partir de acá `exec` carga los programas desde una ruta.

3. **Trait `BlockDevice`**: `read_blocks(lba, buffer)`, `write_blocks(...)`,
   tamaño de bloque y cantidad.

4. **Driver de disco**, sobre la infraestructura de la etapa 12:
   - **virtio-blk**: el más simple, y reutiliza las *virtqueues* del driver de red.
   - **NVMe**: el estándar actual en hardware real. Colas de envío y de
     finalización en memoria, bien especificado.
   - **AHCI** (SATA): más antiguo y más enrevesado. Solo si lo necesitás.

5. **Tabla de particiones**: GPT (con su MBR de protección).

6. **Sistema de archivos real**:
   - **FAT32**: simple, documentado, legible desde cualquier sistema. Buena
     primera opción. Los nombres largos son la parte molesta.
   - **ext2**: más representativo de un sistema de archivos Unix (inodos,
     grupos de bloques), sin la complejidad del *journaling*.

7. **Caché de bloques** y escritura diferida, con una política de descarte.

## Configuración de QEMU

```
qemu-img create -f raw disco.img 64M
mkfs.fat -F 32 disco.img

-drive file=disco.img,if=none,id=d0,format=raw
-device virtio-blk-pci,drive=d0
```

Para NVMe: `-device nvme,drive=d0,serial=1234`.

## Cómo probarlo

- Crear la imagen en el host con archivos conocidos y leerlos desde el kernel.
- Escribir un archivo desde el kernel, apagar, y verificar el contenido en el
  host montando la imagen.
- `fsck` sobre la imagen después de escribir: detecta estructuras corruptas.

## Errores típicos

- Corromper la imagen de pruebas y seguir depurando sobre una base rota.
  Regenerarla en cada ejecución.
- Suponer sectores de 512 bytes.
- Dejar datos en la caché sin escribir al apagar.

## Listo cuando

- [ ] Hay un VFS con al menos un sistema de archivos en RAM.
- [ ] Los procesos de usuario abren, leen y escriben archivos por syscalls.
- [ ] Se leen y escriben archivos en un disco virtual.
- [ ] Un programa se carga y ejecuta desde el disco.
