# 03 — Paginación y memoria virtual

## Objetivo

Controlar las tablas de páginas: poder mapear una página virtual a un frame
físico con los permisos que quieras, desmapearla y traducir direcciones. Con eso
se construyen el heap, las pilas de las tareas, el acceso a dispositivos y, más
adelante, los espacios de direcciones de los procesos.

## Conceptos

- **Tablas de 4 niveles**: en x86_64 una dirección virtual de 48 bits se divide
  en cuatro índices de 9 bits (niveles 4, 3, 2, 1) más un offset de 12 bits. Cada
  tabla ocupa un frame y tiene 512 entradas de 8 bytes. El registro `CR3` guarda
  la dirección física de la tabla de nivel 4.
- **Flags de cada entrada**: `PRESENT`, `WRITABLE`, `USER_ACCESSIBLE`,
  `NO_EXECUTE`, `HUGE_PAGE`, `GLOBAL`, entre otros. Los permisos efectivos son la
  intersección de los cuatro niveles.
- **Direcciones canónicas**: los bits 48 a 63 deben copiar el bit 47. Por eso el
  espacio queda partido en una mitad baja (usuario) y una mitad alta (kernel).
- **TLB**: caché de traducciones del CPU. Al cambiar un mapeo existente hay que
  invalidar la entrada con `invlpg` (o recargar `CR3`).
- **El problema del huevo y la gallina**: las tablas contienen direcciones
  físicas, pero el código solo puede usar direcciones virtuales. Soluciones:
  mapear toda la memoria física en un offset fijo, o paginación recursiva. La
  primera es más simple y es la que usa Linux.
- **Páginas grandes**: una entrada de nivel 2 puede mapear 2 MiB directamente, y
  una de nivel 3, 1 GiB. Menos niveles que recorrer y menos fallos de TLB.

## Pasos

1. **Activar el mapeo de memoria física** en el bootloader:

   ```toml
   bootloader = { version = "0.9.23", features = ["map_physical_memory"] }
   ```

   Con eso `boot_info.physical_memory_offset` indica dónde quedó mapeada toda la
   RAM. Una dirección física `p` se accede en `offset + p`.

2. **Recorrer las tablas a mano** una vez, para entender: leer `CR3`, convertir
   a virtual con el offset, e imprimir las entradas no vacías del nivel 4. Después
   escribir una función que traduzca una dirección virtual a física caminando los
   cuatro niveles (teniendo en cuenta las páginas grandes).

3. **Usar `OffsetPageTable`** del crate `x86_64`, que implementa `Mapper` y
   `Translate`. Envolverlo en un `Mutex` global junto con el asignador de frames.

4. **API propia de mapeo** en `src/memory/`: funciones como `map_page(virt,
   phys, flags)`, `unmap_page(virt)`, `map_range(...)` y `translate(virt)`. El
   resto del kernel no debería tocar el crate `x86_64` directamente.

5. **Definir el mapa de memoria virtual del kernel** y documentarlo en una tabla
   de constantes: dónde va el heap, dónde las pilas de tareas, dónde los mapeos
   de dispositivos (MMIO), dónde el mapeo de memoria física. Ejemplo de reparto:

   | Rango (inicio) | Uso |
   |---|---|
   | `0x0000_0000_0000_0000` | Reservado para usuario (mitad baja) |
   | el que entregue el bootloader | Mapeo de toda la memoria física |
   | `0xFFFF_9000_0000_0000` | Heap del kernel |
   | `0xFFFF_A000_0000_0000` | Pilas de tareas |
   | `0xFFFF_B000_0000_0000` | MMIO de dispositivos |

6. **Page fault útil**: que el handler imprima la dirección (`CR2`), el código de
   error decodificado (presente o no, lectura o escritura, usuario o kernel) y el
   puntero de instrucción.

7. **Páginas de guarda**: dejar una página sin mapear debajo de cada pila. Un
   desbordamiento produce un page fault claro en vez de corromper memoria en
   silencio. Aplicarlo también a la pila de double fault de
   [gdt.rs](../src/processor/gdt.rs), que hoy es un arreglo estático sin guarda.

8. **Más adelante** (no ahora): mapeo con páginas de 2 MiB, protección `NX` y solo
   lectura para el código del kernel, y creación de nuevas tablas de nivel 4 para
   procesos (etapa 11).

## Cómo probarlo

- Mapear una página virtual cualquiera al frame `0xb8000` (el buffer VGA),
  escribir por esa dirección y ver los caracteres en pantalla.
- `translate` devuelve `0xb8000` para la dirección del buffer VGA y `None` para
  una dirección sin mapear.
- Escribir en una dirección sin mapear produce un page fault con la dirección
  correcta en `CR2`.
- Test de desbordamiento de pila contra la página de guarda.

## Errores típicos

- Olvidar el `flush()` del TLB después de cambiar un mapeo: el cambio parece no
  aplicarse, o se aplica "a veces".
- Mapear dos veces la misma página: `map_to` devuelve `PageAlreadyMapped`.
  Manejar el error en lugar de usar `unwrap`.
- Crear dos referencias `&mut` a la misma tabla de páginas. Mantener una única
  instancia del mapper detrás de un lock.
- `NO_EXECUTE` requiere el bit `NXE` del registro `EFER`. El bootloader 0.9 lo
  activa; si cambiás de bootloader, verificarlo.

## Listo cuando

- [ ] Hay una API de mapeo y traducción con tests.
- [ ] El mapa de memoria virtual del kernel está escrito como constantes.
- [ ] El page fault informa dirección y causa.
