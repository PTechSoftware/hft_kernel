# 09 — Arranque moderno: UEFI y framebuffer

## Objetivo

Dejar de depender del arranque por BIOS y del modo texto VGA, para poder correr
en hardware actual y simplificar el arranque de múltiples núcleos.

## Por qué hace falta

El proyecto usa `bootloader` 0.9 con `bootimage`. Es la combinación ideal para
aprender, pero tiene límites:

- Solo arranca por BIOS. Las máquinas actuales son UEFI, muchas sin modo de
  compatibilidad.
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

## Opciones

| Opción | Ventajas | Contras |
|---|---|---|
| `bootloader` 0.11 | Mismo ecosistema, BIOS y UEFI, `BootInfo` con framebuffer y RSDP | No arranca los otros núcleos; cambia la forma de compilar (crate aparte con `build.rs`) |
| Limine | BIOS y UEFI, entrega mapa de memoria, framebuffer, RSDP, mapeo de memoria física, **y arranca los demás núcleos** | Bootloader externo, hay que armar la imagen ISO o de disco |
| UEFI directo (crate `uefi`) | Control total, sin intermediarios | Tenés que hacer todo: salir de los servicios de arranque, armar las tablas de páginas, saltar al kernel |

**Recomendación: Limine.** La razón principal es SMP: arrancar los núcleos
secundarios a mano exige un trampolín en modo real de 16 bits, y Limine te los
entrega ya en modo largo, con su propia pila, esperando una dirección a la cual
saltar. Podés escribir el trampolín después, como ejercicio, sin que bloquee el
resto del proyecto.

## Pasos

1. **Abstraer lo que hoy viene de `BootInfo`**: definir una estructura propia
   (`BootData`: mapa de memoria, offset de memoria física, RSDP, framebuffer) y
   que el resto del kernel dependa solo de ella. Así el cambio de bootloader toca
   un único archivo.

2. **Consola abstracta**: un trait `Console` con `write_str`, implementado por
   el driver VGA actual y por el puerto serie. `print!` escribe en la consola
   activa. Cuando llegue el framebuffer será una implementación más.

3. **Migrar el arranque**: script de linker propio (el kernel en la mitad alta,
   típicamente en `0xFFFF_FFFF_8000_0000`), punto de entrada nuevo, y una tarea
   de build que arme la imagen. Actualizar [README.md](../README.md) y las tareas
   de VS Code.

4. **Probar bajo UEFI en QEMU** con el firmware OVMF (paquete `ovmf` en Ubuntu):
   `-bios /usr/share/ovmf/OVMF.fd`.

5. **Consola sobre framebuffer**: una fuente bitmap fija (8×16) embebida en el
   binario, una función que dibuja un carácter píxel a píxel, y scroll. El
   scroll copiando memoria es lento; mantener una grilla de caracteres y
   redibujar, o postergar la optimización.

6. **Actualizar el toolchain**: sin `bootloader` 0.9 ya no hace falta fijar un
   nightly viejo.

## Cómo probarlo

- El mismo kernel arranca en QEMU con SeaBIOS y con OVMF.
- La shell funciona sobre el framebuffer.
- Arranca desde un pendrive en una máquina real. El puerto serie no suele estar
  disponible ahí, así que la consola de framebuffer es la única salida de
  depuración: probarla bien antes.

## Errores típicos

- Código que asume direcciones del arranque anterior: el buffer VGA, la búsqueda
  del RSDP en la zona del BIOS, el offset de memoria física.
- Regiones del mapa de memoria con tipos nuevos (memoria reclamable del
  bootloader, del framebuffer, de ACPI) tratadas como libres o ignoradas.
- En hardware real no hay teclado PS/2 garantizado: los teclados USB necesitan un
  driver xHCI, que es un proyecto grande. Para depurar en una máquina real, lo
  práctico es una placa con puerto serie.

## Listo cuando

- [ ] El kernel no depende de ningún tipo del crate `bootloader` fuera de un módulo.
- [ ] Arranca por UEFI con consola de framebuffer.
- [ ] El bootloader entrega el RSDP y la lista de núcleos.
